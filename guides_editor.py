"""Render and publish editable sections of the wiki's guides."""

import argparse
import hashlib
import json
import re
import subprocess
from html import escape
from pathlib import Path
from uuid import uuid4

import nh3
from bs4 import BeautifulSoup, Tag


GUIDES_INDEX = "guides-572cd72feb9a"
GUIDE_ID = re.compile(r"[a-z0-9][a-z0-9-]*-[a-f0-9]{12}")
ARTICLE = re.compile(r'(<article class="wiki-content">)(.*?)(</article>)', re.S)
EDIT_BUTTON = '<button type="button" class="button secondary" id="guides-edit" hidden>Edit</button>'
EDITOR = """    <section class="guides-editor" data-guides-page="{guide}" data-guides-state="{state}" data-guides-revision="{revision}" aria-label="Guide editor" hidden>
      <div id="guides-editor-controls">
        <div class="guides-editor-row" id="guides-format" role="group" aria-label="Text formatting">
          <button type="button" data-command="bold">Bold</button>
          <button type="button" data-command="italic">Italic</button>
          <button type="button" data-command="insertUnorderedList">Bullets</button>
          <button type="button" data-command="insertOrderedList">Numbered list</button>
          <button type="button" data-command="createLink">Link</button>
        </div>
        <div class="guides-editor-row">
          <button type="button" id="guides-preview">Preview</button>
          <button type="button" id="guides-resume" hidden>Keep editing</button>
          <button type="button" id="guides-history" aria-controls="guides-history-panel" aria-expanded="false">Version history</button>
          <button type="button" id="guides-discard">Discard draft</button>
        </div>
        <div id="guides-history-panel" hidden>
          <label for="guides-revisions">Restore revision</label>
          <select id="guides-revisions"></select>
          <button type="button" id="guides-restore">Prepare rollback</button>
        </div>
        <div id="guides-publish" hidden>
          <p>Copy the request, then open GitHub. Choose <strong>Run workflow</strong> on <strong>main</strong>, paste into <strong>Publish request</strong>, and run it. GitHub requires write access to publish.</p>
          <div class="guides-editor-row">
            <button type="button" id="guides-copy">Copy request</button>
            <a href="https://github.com/Geevies/aurora-wiki/actions/workflows/wiki-pages.yml" target="_blank" rel="noopener">Open GitHub to publish</a>
          </div>
          <label id="guides-request-label" hidden>Publish request <textarea id="guides-request" readonly rows="3"></textarea></label>
        </div>
        <p id="guides-message" role="status"></p>
      </div>
    </section>
"""
EDITOR_BLOCK = re.compile(r'    <section class="guides-editor".*?</section>\n', re.S)
EDITOR_ASSETS = re.compile(r'  (?:<link rel="stylesheet" href="../assets/guides-editor.css[^"]*">|'
                           r'<script type="module" src="../assets/guides-editor.js[^"]*"></script>)\n')
ALLOWED_TAGS = {
    "a", "b", "blockquote", "br", "code", "div", "em", "i", "img", "li",
    "ol", "p", "s", "span", "strong", "sub", "sup", "u", "ul",
}


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def clean_section(html):
    if not isinstance(html, str) or len(html) > 24000:
        raise ValueError("A section must contain at most 24,000 characters.")
    return nh3.clean(
        html,
        tags=ALLOWED_TAGS,
        clean_content_tags={"script", "style", "iframe", "object", "template"},
        attributes={"a": {"href", "title", "class"}, "img": {"src", "alt", "height", "width", "loading"}},
        url_schemes={"https", "http", "mailto"},
        link_rel="noopener noreferrer",
    ).strip()


def page_path(guide):
    return Path("pages") / f"{guide}.html"


def import_path(guide):
    if guide == GUIDES_INDEX:
        return Path("assets/guides-import.json")
    return Path("assets/guide-imports") / f"{guide}.json"


def edits_path(guide):
    return Path("edits") / ("guides.json" if guide == GUIDES_INDEX else f"{guide}.json")


def article_sections(imported):
    # A heading opens a section of simple blocks. Leave imported tables and
    # navigation markup exactly where the source puts them.
    parsed = BeautifulSoup(imported, "html.parser")
    parts = []
    for node in parsed.contents:
        if isinstance(node, Tag) and "mw-parser-output" in node.get("class", ()):
            parts.append((None, None, str(node).partition(">")[0] + ">"))
            parts.extend(section_blocks(node.contents))
            parts.append((None, None, f"</{node.name}>"))
        else:
            parts.append((None, None, str(node)))
    return parts


def section_blocks(nodes):
    parts = []
    heading_id = "intro"
    label = "Introduction"
    counts = {}
    blocks = []

    def flush():
        if not blocks:
            return
        html = "".join(map(str, blocks))
        if any(isinstance(block, Tag) for block in blocks):
            number = counts.get(heading_id, 0) + 1
            counts[heading_id] = number
            key = heading_id if number == 1 else f"{heading_id}--{number}"
            title = label if number == 1 else f"{label} ({number})"
            parts.append((key, title, html))
        else:
            parts.append((None, None, html))
        blocks.clear()

    for node in nodes:
        if not isinstance(node, Tag) or (
            node.name in {"p", "ul", "ol", "blockquote"} and
            not node.select_one("table, pre, details, .mw-collapsible")
        ):
            blocks.append(node)
            continue
        flush()
        parts.append((None, None, str(node)))
        heading = node if node.name in {"h2", "h3", "h4", "h5", "h6"} else None
        if "mw-heading" in node.get("class", ()):
            heading = node.find(["h2", "h3", "h4", "h5", "h6"], recursive=False)
        if heading:
            label = heading.get_text(" ", strip=True)
            anchor = heading if heading.get("id") else heading.find(id=True)
            heading_id = anchor["id"] if anchor else label
    flush()
    return parts


def render(docs, guide, state, imported):
    edits = state.get("sections", state)
    parts = article_sections(imported)
    sections = {section_id: html for section_id, _, html in parts if section_id}
    if not sections:
        raise ValueError("No editable sections were found in this guide.")
    for section_id, edit in edits.items():
        if section_id not in sections or edit["import"] != digest(sections[section_id]):
            raise ValueError(f"The imported {section_id} section changed. Reconcile its saved edit before publishing.")
        if edit["html"] != clean_section(edit["html"]):
            raise ValueError(f"Saved section {section_id} does not contain approved HTML.")
    article = "".join(
        f'<div data-guides-section="{escape(section_id)}" data-section-label="{escape(label)}">'
        f'{edits.get(section_id, {}).get("html", html)}</div>' if section_id else html
        for section_id, label, html in parts
    )
    revision = digest(encode([imported, state]))
    page = docs / page_path(guide)
    source = page.read_text(encoding="utf-8")
    source = EDITOR_BLOCK.sub("", EDITOR_ASSETS.sub("", source)).replace(EDIT_BUTTON, "")
    source, count = ARTICLE.subn(lambda match: match[1] + article + match[3], source)
    if count != 1:
        raise ValueError("Could not replace the guide article.")
    source = source.replace('<div class="article-heading">', '<div class="article-heading">' + EDIT_BUTTON, 1)
    panel = EDITOR.format(guide=guide, state=edits_path(guide).as_posix(), revision=revision)
    source = source.replace('    <div class="article-layout">', panel + '    <div class="article-layout">', 1)
    assets = []
    for name, tag in (
        ("guides-editor.css", '<link rel="stylesheet" href="{url}">'),
        ("guides-editor.js", '<script type="module" src="{url}"></script>'),
    ):
        version = hashlib.sha256((docs / "assets" / name).read_bytes()).hexdigest()[:12]
        assets.append("  " + tag.format(url=f"../assets/{name}?v={version}") + "\n")
    page.write_text(source.replace("</head>", "".join(assets) + "</head>", 1), encoding="utf-8", newline="\n")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def rollback(ref, state_path):
    if ref == "original":
        return {}
    if not isinstance(ref, str) or not re.fullmatch(r"[0-9a-f]{40}", ref):
        raise ValueError("Select an existing revision or the original import.")
    subprocess.run(["git", "merge-base", "--is-ancestor", ref, "HEAD"], check=True)
    state = json.loads(subprocess.check_output(["git", "show", f"{ref}:{state_path.as_posix()}"], encoding="utf-8"))
    return state.get("sections", state)


def publish(docs, request):
    if not isinstance(request, dict):
        raise ValueError("Paste the request copied from the guide editor.")
    request = request.copy()
    guide = request.pop("page", GUIDES_INDEX)
    if not isinstance(guide, str) or not GUIDE_ID.fullmatch(guide):
        raise ValueError("Unknown guide.")
    baseline = docs / import_path(guide)
    page = docs / page_path(guide)
    if not baseline.is_file() or not page.is_file() or (
        f'data-guides-page="{guide}"' not in page.read_text(encoding="utf-8") and guide != GUIDES_INDEX
    ):
        raise ValueError("This guide is unavailable for editing.")
    state_path = edits_path(guide)
    imported = read_json(baseline)
    state = read_json(state_path) if state_path.is_file() else {}
    if request.get("base") != digest(encode([imported, state])):
        raise ValueError("This guide changed since you opened the editor. Reload before publishing.")
    if set(request) == {"base", "restore"}:
        edits = rollback(request["restore"], state_path)
    elif set(request) in ({"base", "section", "html"}, {"base", "sections"}):
        if "section" in request:
            if not isinstance(request["section"], str):
                raise ValueError("Select an editable guide section.")
            changes = {request["section"]: request["html"]}
        else:
            changes = request["sections"]
            size = len(json.dumps(request, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
            if not isinstance(changes, dict) or not changes or size > 48000:
                raise ValueError("Send a publish request with edits totaling at most 48 KB.")
        edits = state.get("sections", state).copy()
        sections = {section_id: html for section_id, _, html in article_sections(imported) if section_id}
        for section_id, html in changes.items():
            if section_id not in sections:
                raise ValueError("The request includes an unknown guide section.")
            edits[section_id] = {"import": digest(sections[section_id]), "html": clean_section(html)}
    else:
        raise ValueError("Paste the publish request copied from the guide editor.")
    # Restoring content still creates a new revision. A draft prepared before
    # a publish and rollback must be reviewed again before it can overwrite it.
    state = {"revision": uuid4().hex, "sections": edits}
    render(docs, guide, state, imported)
    state_path.parent.mkdir(exist_ok=True)
    state_path.write_text(encode(state), encoding="utf-8", newline="\n")


def initialize(docs, root=Path("."), refresh=False):
    """Enable editing on the index and the imported guides it links to."""
    manifest = docs / import_path(GUIDES_INDEX)
    index = docs / page_path(GUIDES_INDEX)
    if not index.is_file():
        return
    if refresh or not manifest.is_file():
        article = ARTICLE.search(index.read_text(encoding="utf-8"))
        if not article:
            raise ValueError("Could not find the Guides index article.")
        manifest.write_text(encode(article[2]), encoding="utf-8", newline="\n")
    index_html = read_json(manifest)
    saved_edits = {
        path.stem for path in (root / "edits").glob("*.json")
        if GUIDE_ID.fullmatch(path.stem)
    }
    scope = {GUIDES_INDEX} | saved_edits
    for page in (docs / "pages").glob("*.html"):
        name = page.stem.rsplit("-", 1)[0]
        if GUIDE_ID.fullmatch(page.stem) and (
            name.startswith(("guide-to-", "guides-")) or name.endswith(("-guide", "-guides"))
        ):
            scope.add(page.stem)
    for link in BeautifulSoup(index_html, "html.parser").select("a[href]"):
        match = re.fullmatch(r"\.\./pages/([^/#]+)\.html(?:#.*)?", link["href"])
        if match and GUIDE_ID.fullmatch(match[1]):
            scope.add(match[1])
    # Follow local snapshot redirects to the actual guide page.
    for guide in tuple(scope):
        page = docs / page_path(guide)
        if not page.is_file():
            if guide in saved_edits:
                raise ValueError(f"Guide {guide} has saved edits but is missing from the snapshot.")
            continue
        text = page.read_text(encoding="utf-8")
        redirect = re.search(r'<link rel="canonical" href="\.\./pages/([^/#]+)\.html">', text)
        if redirect and GUIDE_ID.fullmatch(redirect[1]):
            scope.add(redirect[1])
    for guide in sorted(scope):
        page = docs / page_path(guide)
        if not page.is_file():
            continue
        article = ARTICLE.search(page.read_text(encoding="utf-8"))
        if not article:
            if guide in saved_edits:
                raise ValueError(f"Guide {guide} has saved edits but is now a redirect.")
            continue
        target = docs / import_path(guide)
        state_path = root / edits_path(guide)
        state = read_json(state_path) if state_path.is_file() else {}
        imported = read_json(target) if target.is_file() and not refresh else article[2]
        if not any(key for key, _, _ in article_sections(imported)) and not state:
            continue
        render(docs, guide, state, imported)
        target.parent.mkdir(exist_ok=True)
        target.write_text(encode(imported), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("initialize", "publish"))
    parser.add_argument("--docs", type=Path, default=Path("docs"))
    parser.add_argument("--request", type=Path)
    args = parser.parse_args()
    if args.operation == "initialize":
        initialize(args.docs)
    elif args.request:
        publish(args.docs, read_json(args.request))
    else:
        parser.error("--request is required for publishing")
