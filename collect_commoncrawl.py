"""Recover licensed Aurora wiki articles from public Common Crawl captures."""

import argparse
import gzip
import hashlib
import json
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event, Lock
from urllib.parse import urlencode

from bs4 import BeautifulSoup

from crawl import AGENT, HOST, ORIGIN, article_parts, linked_title


INDEX = "https://index.commoncrawl.org"
DATA = "https://data.commoncrawl.org"


def request(url, byte_range=None):
    args = ["curl", "--silent", "--max-time", "25", "--user-agent", AGENT,
            "--write-out", "%{stderr}%{http_code}", url]
    if byte_range:
        args.extend(["--range", byte_range])
    result = subprocess.run(args, capture_output=True)
    status = result.stderr.decode().strip()
    if status == "429":
        raise SystemExit("Common Crawl returned HTTP 429. Resume later.")
    return result.stdout if not result.returncode and status in {"200", "206"} else None


def newest_captures(cache):
    catalog = request(f"{INDEX}/collinfo.json")
    if catalog is None:
        raise SystemExit("The Common Crawl catalog could not be retrieved.")
    found = {}
    for collection in json.loads(catalog):
        name = collection["id"]
        if not re.fullmatch(r"CC-MAIN-20\d\d-\d\d", name) or name < "CC-MAIN-2025-43":
            continue
        index_file = cache / f"{name}.jsonl"
        if index_file.is_file():
            rows = index_file.read_bytes()
        else:
            query = urlencode({"url": HOST, "matchType": "host", "output": "json",
                               "filter": ["status:200", "mime:text/html"]}, doseq=True)
            rows = request(f"{INDEX}/{name}-index?{query}")
            if rows is None:
                time.sleep(1)
                query = urlencode({"url": f"{HOST}/index.php", "matchType": "prefix", "output": "json",
                                   "filter": ["status:200", "mime:text/html"]}, doseq=True)
                rows = request(f"{INDEX}/{name}-index?{query}")
                if rows is None:
                    print(f"{name}: index unavailable", flush=True)
                    continue
            index_file.write_bytes(rows)
            time.sleep(1)
        before = len(found)
        for line in rows.splitlines():
            record = json.loads(line)
            title = linked_title(record.get("url", ""), ORIGIN)
            if title and (title not in found or record["timestamp"] > found[title]["timestamp"]):
                found[title] = record
        print(f"{name}: {len(found) - before} additional article URLs", flush=True)
    return found


def retrieve(record):
    name = record["filename"]
    if not re.fullmatch(r"crawl-data/[\w./-]+\.warc\.gz", name) or ".." in name:
        return None
    offset, length = int(record["offset"]), int(record["length"])
    if not 0 < length <= 5_000_000:
        return None
    data = request(f"{DATA}/{name}", f"{offset}-{offset + length - 1}")
    if data is None or len(data) != length:
        return None
    try:
        payload = gzip.decompress(data)
    except (OSError, EOFError):
        return None
    warc, _, response = payload.partition(b"\r\n\r\n")
    if f"WARC-Target-URI: {record['url']}".encode() not in warc:
        return None
    _, _, html = response.partition(b"\r\n\r\n")
    return html


def missing_captures(captures, live, manifest):
    for title, record in captures.items():
        timestamp = record["timestamp"]
        date = f"{timestamp[:4]}-{timestamp[4:6]}-{timestamp[6:8]}"
        if "file" not in live.get(title, {}) and manifest.get(title, {}).get("archived_on", "") < date:
            yield title, record, date


def collect(cache, live):
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    live = json.loads(live.read_text(encoding="utf-8"))
    captures = newest_captures(cache)
    print(f"Found {len(captures)} distinct article URLs in Common Crawl.", flush=True)
    pending = list(missing_captures(captures, live, manifest))
    lock = Lock()
    stopped = Event()
    next_request = 0

    def fetch(item):
        nonlocal next_request
        with lock:
            time.sleep(max(0, next_request - time.monotonic()))
            if stopped.is_set():
                return None
            next_request = time.monotonic() + 0.5
        try:
            return retrieve(item[1])
        except SystemExit:
            stopped.set()
            raise

    with ThreadPoolExecutor(max_workers=4) as executor:
        for (title, record, date), data in zip(pending, executor.map(fetch, pending)):
            if not data:
                continue
            soup = BeautifulSoup(data, "html.parser")
            if not soup.select_one("#firstHeading") or not article_parts(soup) or not soup.select_one(
                '#footer-copyrightico a[href*="creativecommons.org/licenses/by-sa/4.0"]'
            ):
                continue
            name = hashlib.sha256(title.encode()).hexdigest() + ".html"
            (cache / name).write_bytes(data)
            manifest[title] = {"file": name, "source": record["url"], "archived_on": date, "archive": "Common Crawl"}
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(path)
            if len(manifest) % 25 == 0:
                print(f"{len(manifest)} archived pages collected", flush=True)
    print(f"{len(manifest)} archived pages collected", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--live", type=Path, default=Path(".cache/manifest.json"))
    options = parser.parse_args()
    collect(options.cache, options.live)
