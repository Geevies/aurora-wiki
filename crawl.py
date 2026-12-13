"""Collect public rendered MediaWiki pages for the static mirror."""

import argparse
import hashlib
import json
import subprocess
import time
from collections import deque
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlencode, urljoin, urlsplit

from bs4 import BeautifulSoup


ORIGIN = "https://wiki.aurorastation.org"
HOST = urlsplit(ORIGIN).hostname
HOME = "Main_Page"
SEEDS = (
    HOME, "Getting_Started", "Background_summary", "Guides", "Jobs",
    "New_Player_Lore_Guide", "The_Orion_Spur", "SCCV_Horizon", "Guide_to_Editing",
)
NON_ARTICLE_NAMESPACES = {
    "special", "media", "file", "image", "user", "template", "module", "mediawiki",
    "talk", "user_talk", "file_talk", "image_talk", "template_talk", "module_talk",
    "project_talk", "aurora_information_uplink_talk", "mediawiki_talk", "help_talk", "category_talk",
}
AGENT = "AuroraWikiMirror/1.0 (+https://github.com/Geevies/aurora-wiki)"
RECENT_CHANGES = f"{ORIGIN}/index.php/Special:RecentChanges"


def source_url(title):
    return f"{ORIGIN}/index.php/{quote(title, safe='/,:()')}"


def linked_title(href, base):
    url = urlsplit(urljoin(base, href))
    if url.hostname != HOST or url.scheme not in {"https", "http"}:
        return None
    query = parse_qs(url.query)
    if url.path.startswith("/index.php/") and not query:
        title = unquote(url.path.removeprefix("/index.php/"))
    elif url.path == "/index.php" and query.keys() <= {"title"}:
        title = query.get("title", [""])[0]
    else:
        return None
    title = "_".join(title.split())
    namespace, colon, _ = title.partition(":")
    if not title or (colon and namespace.casefold() in NON_ARTICLE_NAMESPACES):
        return None
    return title[0].upper() + title[1:]


def article_parts(soup):
    return soup.select("#mw-content-text .mw-parser-output, #mw-pages, #mw-subcategories")


class Fetcher:
    def __init__(self, delay):
        self.delay = delay
        self.next_request = 0

    def get(self, url, mime="text/html"):
        time.sleep(max(0, self.next_request - time.monotonic()))
        self.next_request = time.monotonic() + self.delay
        result = subprocess.run(
            ["curl", "--silent", "--location", "--max-redirs", "4", "--max-time", "18",
             "--compressed", "--proto", "=https", "--user-agent", AGENT,
             "--write-out", "%{stderr}%{http_code}\n%{content_type}\n%{url_effective}", url],
            capture_output=True,
        )
        if result.returncode:
            return None, f"curl exit {result.returncode}"
        status, content_type, resolved = result.stderr.decode().splitlines()
        if status in {"429", "503"}:
            raise SystemExit(f"Wiki returned {status}. Crawl paused. Resume later.")
        if status != "200":
            return None, f"HTTP {status}"
        if urlsplit(resolved).hostname != HOST:
            return None, "off-site redirect"
        if content_type.split(";", 1)[0] != mime:
            return None, "unexpected content type"
        return result.stdout, resolved

    def article(self, title, preferred):
        pretty = source_url(title)
        query = f"{ORIGIN}/index.php?{urlencode({'title': title})}"
        for url in dict.fromkeys((preferred, pretty, query)):
            data, result = self.get(url)
            if data is not None:
                return data, result
        return None, result

    def article_directory(self):
        for namespace in (0, 4, 12, 14):
            query = dict(action="query", list="allpages", aplimit="max", format="json", apnamespace=namespace)
            while True:
                raw, status = self.get(f"{ORIGIN}/api.php?{urlencode(query)}", mime="application/json")
                if raw is None:
                    print(f"Wiki article directory unavailable ({status}); following public links.", flush=True)
                    return
                payload = json.loads(raw)
                for entry in payload.get("query", {}).get("allpages", []):
                    yield source_url(entry["title"].replace(" ", "_"))
                continuation = payload.get("continue")
                if not continuation:
                    break
                query.update(continuation)


def crawl(cache, limit, delay, retry, discover):
    cache.mkdir(parents=True, exist_ok=True)
    manifest = cache / "manifest.json"
    records = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
    queue = deque((title, source_url(title)) for title in SEEDS)
    seen = set(SEEDS)
    fetcher = Fetcher(delay)
    completed = 0
    unavailable = 0

    def enqueue(href, base):
        title = linked_title(href, base)
        if title is not None and title not in seen:
            seen.add(title)
            parsed = urlsplit(urljoin(base, href))
            clean = parsed._replace(scheme="https", netloc=HOST, fragment="").geturl()
            queue.append((title, clean))

    for title in records:
        if title not in seen:
            queue.append((title, source_url(title)))
            seen.add(title)

    if discover:
        recent, resolved = fetcher.get(RECENT_CHANGES)
        if recent is not None:
            soup = BeautifulSoup(recent, "html.parser")
            for link in soup.select(".mw-changeslist-title[href]"):
                enqueue(link["href"], resolved)
        for url in fetcher.article_directory():
            enqueue(url, ORIGIN)

    while queue and (limit is None or completed + unavailable < limit):
        title, preferred = queue.popleft()
        name = hashlib.sha256(title.encode()).hexdigest() + ".html"
        cached = cache / name
        record = records.get(title, {})
        if cached.is_file() and record.get("file") == name:
            data, result = cached.read_bytes(), record["source"]
        elif record.get("error") and not retry:
            unavailable += 1
            continue
        else:
            data, result = fetcher.article(title, preferred)
        if data is not None:
            soup = BeautifulSoup(data, "html.parser")
            parts = article_parts(soup)
            heading = soup.select_one("#firstHeading")
            license_link = soup.select_one(
                '#footer-info a[href*="creativecommons.org/licenses/by-sa/4.0"], '
                '#footer-copyrightico a[href*="creativecommons.org/licenses/by-sa/4.0"]'
            )
            if heading and parts and license_link:
                completed += 1
                if not cached.is_file():
                    cached.write_bytes(data)
                records[title] = {"file": name, "source": result}
                for part in parts:
                    for link in part.select("a[href]:not(.new)"):
                        enqueue(link["href"], result)
                if title == HOME:
                    for link in soup.select("#mw-panel a[href]"):
                        enqueue(link["href"], result)
            else:
                data = None
                result = "article or license notice missing"
        if data is None:
            records[title] = {"error": result}
            unavailable += 1
        temporary = manifest.with_suffix(".tmp")
        temporary.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(manifest)
        if (completed + unavailable) % 25 == 0:
            print(f"{completed} captured, {unavailable} unavailable, {len(queue)} queued", flush=True)
    print(f"{completed} captured, {unavailable} unavailable, {len(queue)} queued", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path(".cache"))
    parser.add_argument("--limit", type=int, help="stop after this many titles when testing")
    parser.add_argument("--delay", type=float, default=0.5)
    parser.add_argument("--retry", action="store_true", help="retry pages with earlier errors")
    parser.add_argument("--links-only", action="store_true", help="skip the API and recent changes index")
    options = parser.parse_args()
    crawl(options.cache, options.limit, max(0.5, options.delay), options.retry, not options.links_only)
