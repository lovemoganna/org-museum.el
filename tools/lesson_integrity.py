"""Check an additive lesson export against the same article exported before insertion."""
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
import re


VOID = set("area base br col embed hr img input link meta param source track wbr".split())


class _Article(HTMLParser):
    """Keep ordered markup and text, grouping insertable units into single tokens."""

    def __init__(self, path):
        super().__init__()
        doc = path.read_text(encoding="utf-8-sig")
        # A fragment link may be outside the main article (e.g. a sidebar).
        self.references = Counter(re.findall(r"\btext-org[0-9a-f]{7}\b", doc))
        self.stack = []
        self.tokens = []
        self.labs = set()
        self.ids = Counter()
        self.counts = dict(headings=0, links=0, source_blocks=0, paragraphs=0)
        self.found = False
        self.skip = None
        self.meta = None
        self.feed(doc)
        self.close()
        if self.stack or not self.found or not any(t[0] == "text" or t[0] == "p" for t in self.tokens):
            raise ValueError("Missing, empty or incomplete article")

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        classes = (attr.get("class") or "").split()
        if not self.stack:
            if tag != "article" or "article-container" not in classes:
                return
            if self.found:
                raise ValueError("Multiple articles")
            self.found = True
        if len(attrs) != len(attr):
            raise ValueError("Duplicate article attribute")
        start = len(self.tokens)
        key = attr.get("id")
        lab = "data-museum-lab" in attr
        if tag not in VOID:
            self.stack.append((tag, start, key if lab else None))
        if self.skip is not None:
            return
        if lab:
            if tag != "section" or not key or key in self.labs:
                raise ValueError("Invalid or duplicate lesson container")
            self.labs.add(key)
        if key:
            # Only ox-html's unreferenced, randomly named outline body wrappers
            # may change. A heading, CUSTOM_ID or linked target must stay exact.
            if (tag == "div" and any(re.fullmatch(r"outline-text-\d+", c) for c in classes)
                    and self.references[key] == 1):
                attr["id"] = "text-org<generated>"
            else:
                self.ids[key] += 1
        if tag == "section" and "museum-org-view" in classes and "hidden" in attr:
            # This second, syntax-highlighted source view contains the new Org
            # declaration too. Preserve its shell and compare rendered prose below.
            attr.pop("data-source-hash", None)
            self.skip = len(self.stack)
        if tag == "aside" and "museum-article-meta" in classes:
            # Added content can change reading time and last modified date.
            self.meta = len(self.stack)
        if tag == "dd" and self.meta and not classes:
            self.skip = len(self.stack)
        self.counts["headings"] += bool(re.fullmatch("h[1-6]", tag))
        self.counts["links"] += tag == "a" and "href" in attr
        self.counts["source_blocks"] += tag == "pre" and "src" in classes
        self.counts["paragraphs"] += tag == "p"
        self.tokens.append(("start", tag, sorted(attr.items())))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if not self.stack:
            return
        opened, start, lab = self.stack.pop()
        if opened != tag:
            raise ValueError("Broken article nesting")
        if self.skip is not None:
            if len(self.stack) + 1 != self.skip:
                return
            self.skip = None
        if len(self.stack) + 1 == self.meta:
            self.meta = None
        self.tokens.append(("end", tag))
        if lab or tag == "p":
            self.tokens[start:] = [("lab" if lab else "p", lab, self.tokens[start:])]

    def handle_data(self, data):
        if not self.stack or self.skip is not None:
            return
        # Preserve whitespace in examples, but ignore export formatting between tags.
        if any(tag in ("pre", "code") for tag, _, _ in self.stack):
            self.tokens.append(("literal", data))
        elif data.strip():
            self.tokens.append(("text", " ".join(data.split())))


def compare_pages(before: Path, after: Path) -> dict:
    """Allow only new lab sections and one optional prompt immediately before each."""
    old, new = _Article(before), _Article(after)
    if (any(new.ids[key] != count for key, count in old.ids.items())
            or any(new.ids[key] != 1 for key in new.labs)):
        raise ValueError("Article anchor lost or lesson anchor ambiguous")
    added = new.labs - old.labs
    remaining = []
    for token in new.tokens:
        if token[0] == "lab" and token[1] in added:
            if remaining and remaining[-1][0] == "p":
                remaining[-1] = ("prompt", remaining[-1])
        else:
            remaining.append(token)
    index = 0
    for token in remaining:
        if token[0] == "prompt":
            if index == len(old.tokens) or token[1] != old.tokens[index]:
                continue
            token = token[1]
        if index == len(old.tokens) or old.tokens[index] != token:
            raise ValueError(f"Article changed outside lesson insertion at token {index}")
        index += 1
    if index != len(old.tokens):
        raise ValueError("Original article content lost")
    return dict(old.counts, ids=sum(old.ids.values()), labs=len(old.labs), added_labs=len(added))
