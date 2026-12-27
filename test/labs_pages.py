"""Compare the actual baseline and lab preview exports."""
from collections import Counter
from pathlib import Path
import argparse
import json
import re

parser = argparse.ArgumentParser()
parser.add_argument("baseline", type=Path)
parser.add_argument("preview", type=Path)
args = parser.parse_args()


def manifest(root):
    release = json.loads((root / "museum-release.json").read_text("utf8"))
    return {note["id"]: (note["href"], note["title"], note["ingestId"]) for note in release["notes"]}


previous = manifest(args.baseline)
assert len(previous) == 4 and previous == manifest(args.preview)
for wiki_id, (href, _, _) in previous.items():
    before, after = [(path / href).read_text("utf8") for path in (args.baseline, args.preview)]
    labs = {"8d31c2a7": 3, "9c6e12b4": 3, "a35c610d": 1}.get(wiki_id[:8], 0)
    assert after.count("data-museum-lab=") == labs
    assert after.count("resources/labs/") == (4 if labs == 3 else 3 if labs else 0)
    checks = {}
    for key, pattern in (("headings", r'<h\d id="([^"]+)'), ("links", r'<a [^>]*?href="([^"]+)'),
                         ("ids", r' id="([^"]+)'), ("source_blocks", r'<pre class="src [^"]+".*?</pre>')):
        a, b = [Counter(re.findall(pattern, doc, re.S)) for doc in (before, after)]
        if key == "ids":
            # ox-html regenerates these unlinked outline body IDs each export.
            for doc, counter in ((before, a), (after, b)):
                for name in list(counter):
                    if re.fullmatch(r"text-org[0-9a-f]{7}", name) and doc.count(name) == 1:
                        del counter[name]
        assert not (a - b), (wiki_id, key)
        assert sum((b - a).values()) == (labs if key == "ids" else 0)
        checks[key] = sum(a.values())
    print(json.dumps(dict(wiki_id=wiki_id, labs=labs, preserved=checks)))

old = list((args.baseline / "pages").rglob("*.html"))
legacy = [p for p in old if "collected" not in p.parts]
for page in legacy:
    assert page.read_bytes() == (args.preview / page.relative_to(args.baseline)).read_bytes()
print("Legacy HTML identical:", len(legacy))
