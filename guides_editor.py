"""Render and publish the editable sections of the Guides snapshot."""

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


PAGE = Path("pages/guides-572cd72feb9a.html")
IMPORT = Path("assets/guides-import.json")
EDITS = Path("edits/guides.json")
ARTICLE = re.compile(r'(<article class="wiki-content">)(.*?)(</article>)', re.S)
EDITOR = """    <section class="guides-editor" data-guides-revision="{revision}" aria-label="Guides editor">
      <button class="button secondary" id="guides-edit" hidden>Edit Guides</button>
      <div id="guides-editor-controls" hidden>
        <div class="guides-editor-row">
          <label for="guides-section">Section</label>
          <select id="guides-section"></select>
          <a href="https://github.com/login?return_to=%2FGeevies%2Faurora-wiki%2Factions%2Fworkflows%2Fwiki-pages.yml" target="_blank" rel="noopener">Sign in to GitHub</a>
          <button type="button" id="guides-history">Version history</button>
        </div>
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


def import_article(docs):
    source = (docs / PAGE).read_text(encoding="utf-8")
    article = ARTICLE.search(source)
    if article is None:
        raise ValueError("Could not find the Guides article.")
    (docs / IMPORT).write_text(encode(article[2]), encoding="utf-8", newline="\n")


def article_sections(imported):
    # A heading opens a section of simple blocks. Leave imported tables and
    # navigation markup exactly where the source puts them.
    parsed = BeautifulSoup(imported, "html.parser")
    parts = []
    for node in parsed.contents:
        if isinstance(node, Tag) and "mw-parser-output" in node.get("class", ()):
            parts.append((None, str(node).partition(">")[0] + ">"))
            parts.extend(section_blocks(node.contents))
            parts.append((None, f"</{node.name}>"))
        else:
            parts.append((None, str(node)))
    return parts


def section_blocks(nodes):
    parts = []
    section_id = None
    blocks = []
    for node in nodes:
        if section_id and (not isinstance(node, Tag) or node.name in {"p", "ul", "ol", "blockquote"}):
            blocks.append(str(node))
            continue
        if section_id:
            if "".join(blocks).strip():
                parts.append((section_id, "".join(blocks)))
            else:
                parts.extend((None, block) for block in blocks)
        section_id = None
        blocks = []
        parts.append((None, str(node)))
        if isinstance(node, Tag) and node.name in {"h2", "h3"}:
            heading = node if node.get("id") else node.find(id=True)
            section_id = heading["id"] if heading else None
    if section_id and blocks:
        parts.append((section_id, "".join(blocks)))
    return parts


def render(docs, state, imported):
    edits = state.get("sections", state)
    parts = article_sections(imported)
    sections = {section_id: html for section_id, html in parts if section_id}
    if not sections:
        raise ValueError("No editable Guides sections were found.")
    for section_id, edit in edits.items():
        if section_id not in sections or edit["import"] != digest(sections[section_id]):
            raise ValueError(f"The imported {section_id} section changed. Reconcile its saved edit before publishing.")
        if edit["html"] != clean_section(edit["html"]):
            raise ValueError(f"Saved section {section_id} does not contain approved HTML.")
    article = "".join(
        f'<div data-guides-section="{escape(section_id)}">{edits.get(section_id, {}).get("html", html)}</div>' if section_id else html
        for section_id, html in parts
    )
    revision = digest(encode([imported, state]))
    page = docs / PAGE
    source = page.read_text(encoding="utf-8")
    source = EDITOR_BLOCK.sub("", EDITOR_ASSETS.sub("", source))
    source, count = ARTICLE.subn(lambda match: match[1] + article + match[3], source)
    if count != 1:
        raise ValueError("Could not replace the Guides article.")
    source = source.replace('    <div class="article-layout">', EDITOR.format(revision=revision) + '    <div class="article-layout">', 1)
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


def rollback(ref):
    if ref == "original":
        return {}
    if not isinstance(ref, str) or not re.fullmatch(r"[0-9a-f]{40}", ref):
        raise ValueError("Select an existing revision or the original import.")
    subprocess.run(["git", "merge-base", "--is-ancestor", ref, "HEAD"], check=True)
    state = json.loads(subprocess.check_output(["git", "show", f"{ref}:{EDITS.as_posix()}"], encoding="utf-8"))
    return state.get("sections", state)


def publish(docs, request):
    imported = read_json(docs / IMPORT)
    state = read_json(EDITS)
    if not isinstance(request, dict) or request.get("base") != digest(encode([imported, state])):
        raise ValueError("Guides changed since you opened the editor. Reload before publishing.")
    if set(request) == {"base", "restore"}:
        edits = rollback(request["restore"])
    elif set(request) == {"base", "section", "html"}:
        edits = state.get("sections", state)
        sections = {section_id: html for section_id, html in article_sections(imported) if section_id}
        section_id = request["section"]
        if not isinstance(section_id, str) or section_id not in sections:
            raise ValueError("Select an editable Guides section.")
        edits[section_id] = {"import": digest(sections[section_id]), "html": clean_section(request["html"])}
    else:
        raise ValueError("Paste the publish request copied from the Guides editor.")
    # Restoring content still creates a new revision. A draft prepared before
    # a publish and rollback must be reviewed again before it can overwrite it.
    state = {"revision": uuid4().hex, "sections": edits}
    render(docs, state, imported)
    EDITS.write_text(encode(state), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("initialize", "publish"))
    parser.add_argument("--docs", type=Path, default=Path("docs"))
    parser.add_argument("--request", type=Path)
    args = parser.parse_args()
    if args.operation == "initialize":
        if not (args.docs / IMPORT).exists():
            import_article(args.docs)
        render(args.docs, read_json(EDITS), read_json(args.docs / IMPORT))
    elif args.request:
        publish(args.docs, read_json(args.request))
    else:
        parser.error("--request is required for publishing")
