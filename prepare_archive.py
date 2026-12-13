"""Reduce a WikiTeam XML history export to the latest public content revisions."""

import argparse
import json
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

import zstandard


RENDER_NAMESPACES = {0, 4, 12, 14}
IMPORT_NAMESPACES = RENDER_NAMESPACES | {6, 10, 828}


def prepare(source, output):
    pages = {}
    with source.open("rb") as raw, output.open("wb") as target:
        # The WikiTeam export is one Zstandard frame with a large window.
        with zstandard.ZstdDecompressor(max_window_size=2**30).stream_reader(raw) as xml:
            document = ET.iterparse(xml, events=("start", "end"))
            root = next(document)[1]
            namespace = root.tag.partition("}")[0] + "}"
            ET.register_namespace("", namespace[1:-1])
            opening = ET.tostring(ET.Element(root.tag, root.attrib), encoding="utf-8")
            target.write(opening.removesuffix(b" />") + b">\n")
            for event, element in document:
                if event != "end":
                    continue
                if element.tag == namespace + "siteinfo":
                    target.write(ET.tostring(element, encoding="utf-8"))
                    root.remove(element)
                if element.tag != namespace + "page":
                    continue
                number = int(element.findtext(namespace + "ns"))
                revisions = element.findall(namespace + "revision")
                if number in IMPORT_NAMESPACES and revisions:
                    latest = max(revisions, key=lambda revision: revision.findtext(namespace + "timestamp", ""))
                    for revision in revisions:
                        if revision is not latest:
                            element.remove(revision)
                    key = (number, element.findtext(namespace + "title"))
                    version = (
                        latest.findtext(namespace + "timestamp", ""),
                        int(latest.findtext(namespace + "id", "0")),
                    )
                    if key not in pages or version > pages[key][0]:
                        pages[key] = (version, ET.tostring(element, encoding="utf-8"))
                root.remove(element)
            for _, page in pages.values():
                target.write(page)
            target.write(b"\n</mediawiki>\n")
    counts = Counter(number for number, _ in pages)
    listing = {
        title.replace(" ", "_"): version[1]
        for (number, title), (version, _) in pages.items() if number in RENDER_NAMESPACES
    }
    output.with_suffix(".json").write_text(json.dumps(listing, ensure_ascii=False), encoding="utf-8")
    for number, count in sorted(counts.items()):
        print(f"Namespace {number}: {count} pages")
    print(f"{sum(counts[ns] for ns in RENDER_NAMESPACES)} public article, project, help and category titles before redirect resolution.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    options = parser.parse_args()
    prepare(options.source, options.output)
