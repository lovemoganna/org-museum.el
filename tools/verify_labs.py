"""Compare a staged or live V1 deployment against trusted sources and runtime."""
import argparse
import html
import json
import posixpath
import re
import time
from pathlib import Path
from urllib.request import urlopen

import museum_pipeline as pipeline


def verify(root, read):
    units = set()
    catalog = []
    for record in pipeline.validate(root):
        if record["status"] != "published":
            continue
        org = (root / record["path"]).read_text("utf-8-sig")
        labs = pipeline.metadata(org).get("_labs", [])
        if not labs:
            continue
        href = record["href"]
        page = read(href).decode("utf8")
        prefix = posixpath.relpath("resources/labs", posixpath.dirname(href))
        versions = {lab["v"] for lab in labs}
        if ((1 in versions and f'src="{prefix}/ui.js"' not in page)
                or (2 in versions and (f'src="{prefix}/mount.js"' not in page or f'href="{prefix}/general.css"' not in page))
                or f'href="{prefix}/labs.css"' not in page
                or 'class="museum-labs-page ' not in page):
            raise ValueError(f"Missing lab resources on {href}")
        blocks = re.findall(r'<section id="lab-([^"]+)" data-museum-lab="([^"]+)">', page)
        expected = [(pipeline.lab_anchor(lab), lab) for lab in labs]
        if [(key, json.loads(html.unescape(data))) for key, data in blocks] != expected:
            raise ValueError(f"Lab data mismatch on {href}")
        for lab in labs:
            units.add(lab["kind"])
            catalog.append(dict(href=href + "#lab-" + pipeline.lab_anchor(lab), title=record["title"], lab=lab))
    if json.loads(read("resources/labs/catalog.json")) != catalog:
        raise ValueError("Experiment catalog does not match published Org sources")
    for rel in ("resources/practice.js", "resources/labs/library.js", "resources/labs/library.css"):
        if read(rel) != (Path(__file__).resolve().parents[1] / rel).read_bytes():
            raise ValueError(f"Version mismatch for {rel}")
    required = set(pipeline.LABS) | {"variable","relation","decision","process"}
    if not required <= units <= required | {"average","balance","shared"}:
        raise ValueError("Required lesson missing")
    for name in ("ui.js", "runtime.js", "labs.css", "sql.js", "worker.js", "sql-wasm-inline.js", "mount.js", "general.js", "general.css"):
        rel = "resources/labs/" + name
        if read(rel) != (Path(__file__).resolve().parents[1] / rel).read_bytes():
            raise ValueError(f"Version mismatch for {name}")
    print("Verified lesson declarations, entry points and nine runtime assets:", sorted(units))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--site", type=Path)
    group.add_argument("--live", metavar="COMMIT")
    args = parser.parse_args()
    if args.site:
        verify(args.root, lambda path: (args.site / path).read_bytes())
    else:
        if not re.fullmatch("[0-9a-f]{40}", args.live):
            parser.error("Expected full Git commit")

        def fetch(path):
            url = "https://lovemoganna.github.io/org-notes/" + path + "?commit=" + args.live
            with urlopen(url, timeout=20) as response:
                return response.read()

        for attempt in range(4):
            try:
                verify(args.root, fetch)
                break
            except (OSError, ValueError):
                if attempt == 3:
                    raise
                time.sleep(10)
