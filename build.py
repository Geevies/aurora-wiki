"""Build the themed site and search index from cached Aurora wiki pages."""

import argparse
import hashlib
import json
import re
import shutil
from html import escape
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlencode, urljoin, urlsplit

import nh3
from bs4 import BeautifulSoup

from crawl import HOME, ORIGIN, article_parts, linked_title, source_url


ROOT = Path(__file__).resolve().parent
LICENSE = "https://creativecommons.org/licenses/by-sa/4.0/"
SECTIONS = (
    ("Getting_Started", "Start playing", "Get set up and prepare for your first shift.", "start"),
    ("Guides", "Gameplay guides", "Learn the systems and procedures used aboard the ship.", "guide"),
    ("Jobs", "Crew roles", "Find your department and see what your job involves.", "crew"),
    ("The_Orion_Spur", "Setting & lore", "Explore the Orion Spur, its worlds and its factions.", "lore"),
    ("SCCV_Horizon", "SCCV Horizon", "Get to know the vessel and its mission.", "ship"),
    ("Background_summary", "Lore primer", "Catch up on the setting before creating a character.", "primer"),
)
ICONS = {
    "start": '<path d="M4 12h15m-6-6 6 6-6 6"/>',
    "guide": '<path d="M4 5h6a2 2 0 0 1 2 2v13a3 3 0 0 0-3-3H4zm16 0h-6a2 2 0 0 0-2 2v13a3 3 0 0 1 3-3h5z"/>',
    "crew": '<circle cx="12" cy="8" r="3"/><path d="M5 20v-2a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v2"/>',
    "lore": '<circle cx="12" cy="12" r="6"/><ellipse cx="12" cy="12" rx="11" ry="3.5" transform="rotate(-32 12 12)"/>',
    "ship": '<path d="m12 3 7 16-7-4-7 4zM12 15v6"/>',
    "primer": '<path d="M6 3h9l3 3v15H6zm8 0v5h4M9 12h6m-6 4h6"/>',
}
CLEANER = dict(
    tags=set(nh3.ALLOWED_TAGS) | {
        "center", "details", "summary", "figure", "figcaption", "kbd", "samp", "wbr", "hr", "mark"
    },
    clean_content_tags={"script", "style", "iframe", "form", "object", "template"},
    attributes={
        "*": {"id", "class", "title", "lang", "dir"},
        "a": {"href"},
        "img": {"src", "alt", "width", "height", "loading"},
        "ol": {"start", "type"},
        "td": {"colspan", "rowspan", "headers"},
        "th": {"colspan", "rowspan", "scope", "headers"},
    },
    url_schemes={"http", "https", "mailto", "byond"},
    link_rel="noopener noreferrer",
)


def route(title):
    if title == HOME:
        return "index.html"
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:72] or "article"
    suffix = hashlib.sha256(title.encode()).hexdigest()[:12]
    return f"pages/{slug}-{suffix}.html"


def destination(title, records, prefix=""):
    return prefix + route(records[title]["canonical"]) if title in records else source_url(title)


def starter(records, prefix=""):
    title = "Getting_Started" if "Getting_Started" in records else "Guides/Character_Creation"
    return destination(title, records, prefix)


def convert(soup, source, records, prefix, title, anchors):
    parts = article_parts(soup)
    outline = []
    for part in parts:
        for node in part.select(".mw-editsection, .toc, .mw-jump-link"):
            node.decompose()
        for node in part.select("h2[id], h3[id], h2 .mw-headline[id], h3 .mw-headline[id]"):
            heading = html_text(node)
            if heading:
                outline.append((node["id"], heading))
        for link in part.select("a[href]"):
            href = link["href"]
            fragment = urlsplit(href).fragment
            if href.startswith("#"):
                if fragment and unquote(fragment) not in anchors[title]:
                    link["href"] = urljoin(source, href)
                continue
            full = urljoin(source, href)
            target = linked_title(full, source)
            if target in records and (not fragment or unquote(fragment) in anchors[records[target]["canonical"]]):
                full = destination(target, records, prefix) + (f"#{fragment}" if fragment else "")
            link["href"] = full
        for image in part.select("img[src]"):
            image["src"] = urljoin(source, image["src"])
            image["loading"] = "lazy"
            image.attrs.setdefault("alt", "")
        for table in part.select("table"):
            if table.find_parent("table") is None:
                wrapper = soup.new_tag("div", attrs={"class": "table-scroll"})
                table.wrap(wrapper)
    text = " ".join(html_text(part) for part in parts)
    return nh3.clean("".join(map(str, parts)), **CLEANER), outline, text


def html_text(node):
    return " ".join(node.stripped_strings)


def credits(soup, source, title):
    original = source
    permanent = soup.select_one("#t-permalink a[href]")
    if permanent:
        source = urljoin(source, permanent["href"])
    history = f"{ORIGIN}/index.php?{urlencode({'title': title, 'action': 'history'})}"
    revision = parse_qs(urlsplit(source).query).get("oldid", [None])[0]
    label = f"Source revision {escape(revision)}" if revision and revision.isdigit() else "Source page"
    return (
        f'<p>Article by <a href="{escape(history)}">Aurora wiki contributors</a>. '
        f'<a href="{escape(source)}">{label}</a> · '
        f'<a href="{escape(original)}">Current article</a> · '
        f'<a href="{LICENSE}" rel="license">CC BY-SA 4.0</a> where indicated.</p>'
        "<p>Formatting, navigation and presentation adapted for this mirror. "
        "Images load from their original sources. Individual media may carry separate terms.</p>"
    )


def shell(title, body, prefix, records, source, attribution, home=False):
    nav = "".join(
        f'<a href="{escape(url)}">{label}</a>'
        for label, url in (
            ("Start here", starter(records, prefix)),
            ("Guides", destination("Guides", records, prefix) if "Guides" in records else prefix + "articles.html"),
            ("Jobs", destination("Jobs", records, prefix)),
            ("Lore", destination("The_Orion_Spur", records, prefix)),
        )
    )
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#0c1219">
  <link rel="icon" href="{prefix}assets/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="{prefix}assets/site.css">
  <script defer src="{prefix}assets/site.js" data-root="{prefix}./"></script>
  <title>{escape(title)}</title>
</head>
<body>
  <a class="skip-link" href="#main">Skip to content</a>
  <header id="top" class="masthead">
    <div class="frame masthead-inner">
      <a class="brand" href="{prefix}index.html"><span class="brand-mark" aria-hidden="true"></span>
        <span>Aurora<span class="brand-sub">Information Uplink</span></span></a>
      <nav aria-label="Primary">{nav}</nav>
      <button class="search-open" type="button" hidden>Search <kbd aria-hidden="true">/</kbd></button>
    </div>
  </header>
  <dialog class="search-dialog" aria-labelledby="search-title">
    <div class="search-heading"><h2 id="search-title">Search the wiki</h2>
      <form method="dialog"><button aria-label="Close search">×</button></form></div>
    <input id="query" type="search" placeholder="Search articles" aria-label="Search articles" autocomplete="off">
    <p class="search-status" role="status"></p>
    <ul class="search-results"></ul>
  </dialog>
  <main id="main" class="{'home' if home else 'frame article-page'}" tabindex="-1">{body}</main>
  <footer><div class="frame footer-inner"><div><strong>Aurora Information Uplink</strong>
    <p>Community wiki mirror · <a href="{escape(source)}">Original wiki</a> · <a href="{prefix}articles.html">All articles</a></p></div>
    <div class="credits">{attribution}</div></div>
  </footer>
</body>
</html>
"""


def home_body(content, records):
    topics = [
        (label, description, icon, destination(key, records))
        for key, label, description, icon in SECTIONS if key in records
    ]
    if "Getting_Started" not in records and "Guides/Character_Creation" in records:
        topics.insert(0, ("Character creation", "Build a character for your first shift.", "start", starter(records)))
    if "Guides" not in records:
        topics.insert(1, ("Article directory", "See every article in the mirror.", "guide", "articles.html"))
    cards = "".join(
        f'<a class="topic" href="{escape(url)}">'
        f'<span class="topic-icon"><svg viewBox="0 0 24 24" aria-hidden="true">{ICONS[icon]}</svg></span>'
        f'<strong>{label}</strong><span>{description}</span><b aria-hidden="true">↗</b></a>'
        for label, description, icon, url in topics
    )
    return f"""
    <section class="hero">
      <div class="hero-art" aria-hidden="true"></div>
      <div class="frame hero-inner">
        <p class="eyebrow"><span></span> Space Station 13 wiki mirror</p>
        <h1>Aurora<br><em>Information Uplink</em></h1>
        <p>Player guides, crew roles, and the lore of the SCCV Horizon and the Orion Spur.</p>
        <div class="hero-links"><a class="button" href="{escape(starter(records))}">{"Start playing" if "Getting_Started" in records else "Create a character"} <span aria-hidden="true">→</span></a>
          <a class="button secondary" href="articles.html">Browse articles</a></div>
      </div>
    </section>
    <section class="frame topics" aria-labelledby="explore">
      <h2 id="explore">Explore the wiki</h2>
      <div class="topic-grid">{cards}</div>
    </section>
    <section class="frame home-content">
      <h2>From the wiki homepage</h2>
      <div class="wiki-content">{content}</div>
    </section>"""


def article_body(title, content, outline, source):
    contents = "".join(f'<li><a href="#{escape(anchor)}">{escape(label)}</a></li>' for anchor, label in outline)
    sidebar = (
        f'<aside><nav aria-label="On this page"><strong>On this page</strong><ul>{contents}</ul></nav></aside>'
        if contents else ""
    )
    return f"""
    <p class="breadcrumb"><a href="../index.html">Home</a> <span aria-hidden="true">/</span>
      <a href="../articles.html">Articles</a></p>
    <div class="article-heading"><h1>{escape(title)}</h1><a href="{escape(source)}">View on original wiki ↗</a></div>
    <div class="article-layout">{sidebar}<article class="wiki-content">{content}</article></div>"""


def build(cache, out):
    manifest = json.loads((cache / "manifest.json").read_text(encoding="utf-8"))
    records = {title: data for title, data in manifest.items() if "file" in data}
    if HOME not in records:
        raise SystemExit("The cache needs a successful Main Page capture.")
    canonical_pages = {}
    aliases = {}
    for title, record in records.items():
        raw = (cache / record["file"]).read_text(encoding="utf-8", errors="replace")
        match = re.search(r'"wgPageName":("(?:[^"\\]|\\.)*")', raw)
        canonical = json.loads(match.group(1)) if match and title != HOME else title
        record["canonical"] = canonical
        aliases.setdefault(canonical, []).append(title.replace("_", " "))
        if canonical not in canonical_pages or title == canonical:
            canonical_pages[canonical] = record
    anchors = {}
    for title, record in canonical_pages.items():
        soup = BeautifulSoup((cache / record["file"]).read_bytes(), "html.parser")
        ids = {node["id"] for part in article_parts(soup) for node in part.select("[id]")}
        anchors[title] = ids | {"top"}
    destinations = canonical_pages | records
    out.mkdir(parents=True, exist_ok=True)
    (out / "pages").mkdir(exist_ok=True)
    shutil.copytree(ROOT / "assets", out / "assets", dirs_exist_ok=True)
    (out / ".nojekyll").touch()
    search = []
    for title, record in canonical_pages.items():
        source = record["source"]
        soup = BeautifulSoup((cache / record["file"]).read_bytes(), "html.parser")
        name = html_text(soup.select_one("#firstHeading"))
        home = title == HOME
        prefix = "" if home else "../"
        content, outline, excerpt = convert(soup, source, destinations, prefix, title, anchors)
        heading = "Aurora Information Uplink" if home else f"{name} · Aurora Information Uplink"
        body = home_body(content, destinations) if home else article_body(name, content, outline, source)
        attribution = credits(soup, source, title)
        if home:
            attribution += f'<p>Homepage art · <a href="{source_url("SCCV_Horizon")}">Horizon undocking</a>.</p>'
        html = shell(heading, body, prefix, destinations, source, attribution, home)
        relative = route(title)
        html = re.sub(r"[ \t]+(?=\n)", "", html)
        (out / relative).write_text(html, encoding="utf-8", newline="\n")
        search.append({"title": name, "url": relative, "text": " ".join(aliases[title]) + " " + excerpt[:2500]})
    search.sort(key=lambda row: row["title"].casefold())
    search_file = out / "search.json"
    if search_file.is_file():
        previous = {entry["url"] for entry in json.loads(search_file.read_text(encoding="utf-8"))}
        for stale in previous - {entry["url"] for entry in search}:
            if re.fullmatch(r"pages/[a-z0-9-]+\.html", stale):
                (out / stale).unlink(missing_ok=True)
    search_file.write_text(json.dumps(search, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    rows = "".join(f'<li><a href="{row["url"]}">{escape(row["title"])}</a></li>' for row in search)
    index = f'<h1>All articles</h1><p>{len(search):,} pages in this snapshot.</p><ul class="directory">{rows}</ul>'
    generic_credit = f'<p>Wiki content by Aurora wiki contributors · <a href="{LICENSE}">CC BY-SA 4.0</a> where indicated.</p>'
    (out / "articles.html").write_text(
        shell("All articles · Aurora Information Uplink", index, "", destinations, source_url(HOME), generic_credit),
        encoding="utf-8",
        newline="\n",
    )
    print(f"Built {len(search)} pages. {len(records) - len(search)} aliases and {len(manifest) - len(records)} unavailable URLs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT / ".cache")
    parser.add_argument("--out", type=Path, default=ROOT / "docs")
    options = parser.parse_args()
    build(options.cache, options.out)
