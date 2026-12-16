"""Transclude shared navigation tables in wiki articles."""

import re
from html.parser import HTMLParser

import nh3
from bs4 import BeautifulSoup


def template_key(title):
    return re.sub(r"[^a-z0-9]+", "-", title.casefold()).strip("-")


def load_templates(root, cleaner):
    return {
        path.stem: nh3.clean(path.read_text(encoding="utf-8"), **cleaner).strip()
        for path in sorted((root / "navboxes").glob("*.html"))
    }


class BoxRanges(HTMLParser):
    """Find outer navigation tables and their wrappers without rewriting prose."""

    def __init__(self, source):
        super().__init__()
        self.offsets = [0, *(match.end() for match in re.finditer("\n", source))]
        self.boxes = []
        self.active = None
        self.depth = 0

    def source_position(self):
        line, column = self.getpos()
        return self.offsets[line - 1] + column

    def handle_starttag(self, tag, attributes):
        if self.active:
            if tag == self.active[0]:
                self.depth += 1
            return
        attributes = dict(attributes)
        key = attributes.get("data-wiki-navbox") if tag == "div" else None
        classes = set((attributes.get("class") or "").split())
        imported = tag == "table" and {"mw-collapsible", "wikitable"} <= classes
        if key is not None or imported:
            self.active = (tag, self.source_position(), key)
            self.depth = 1

    def handle_endtag(self, tag):
        if not self.active or tag != self.active[0]:
            return
        self.depth -= 1
        if self.depth == 0:
            _, start, key = self.active
            self.boxes.append((start, self.source_position() + len(tag) + 3, key))
            self.active = None


def shared_navboxes(html, templates, *, references=False):
    if "data-wiki-navbox" not in html and "mw-collapsible" not in html:
        return html, []
    parser = BoxRanges(html)
    parser.feed(html)
    parser.close()
    output = []
    keys = []
    cursor = 0
    for start, end, key in parser.boxes:
        if key is None:
            first_cell = BeautifulSoup(html[start:end], "html.parser").select_one("tr th, tr td")
            key = template_key(first_cell.get_text(" ", strip=True)) if first_cell else ""
            if key not in templates:
                continue
        elif key not in templates:
            raise ValueError(f"Unknown navigation template {key}.")
        keys.append(key)
        output.append(html[cursor:start])
        if references:
            output.append(f'<div data-wiki-navbox="{key}"></div>')
        else:
            output.append(f'<div class="wiki-navbox" data-wiki-navbox="{key}" contenteditable="false">{templates[key]}</div>')
        cursor = end
    output.append(html[cursor:])
    return "".join(output), keys


def render_site(docs, templates, article_pattern):
    for page in sorted((docs / "pages").glob("*.html")):
        source = page.read_text(encoding="utf-8")
        if "mw-collapsible" not in source and "data-wiki-navbox" not in source:
            continue
        result = article_pattern.sub(
            lambda match: match[1] + shared_navboxes(match[2], templates)[0] + match[3], source, count=1
        )
        if result != source:
            page.write_text(result, encoding="utf-8", newline="\n")
