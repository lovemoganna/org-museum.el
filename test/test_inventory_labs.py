"""Inventory checks use the selected release, not a historical number of lessons."""
import html
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import verify_labs


class TestInventory(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.kinds = ["rank", "join", "mean", "variable", "relation", "decision", "process"]
        self.records = [
            dict(path="plain.org", status="published", title="Plain", href="plain.html"),
            dict(path="demo.org", status="published", title="Demo", href="demo.html"),
            dict(path="hidden.org", status="draft", title="Draft", href="draft.html"),
        ]
        (self.root / "plain.org").write_text("{}", encoding="utf8")
        self.launcher = '<script type="module" src="resources/practice.js"></script>'

    def stage(self, kinds):
        # Parsing and validation have their own tests. Only exercise the bindings here.
        labs = [dict(v=1 if kind in verify_labs.pipeline.LABS else 2,
                     kind=kind, unit=f"sample-{index}", enabled=True)
                for index, kind in enumerate(kinds)]
        (self.root / "demo.org").write_text(json.dumps({"_labs": labs}), encoding="utf8")
        catalog = [dict(lab=lab, title="Demo", href="demo.html#lab-" + lab["unit"])
                   for lab in labs]
        blocks = "".join(
            f'<section id="lab-{lab["unit"]}" data-museum-lab="{html.escape(json.dumps(lab))}"></section>'
            for lab in labs)
        return {
            "resources/labs/catalog.json": json.dumps(catalog),
            "plain.html": self.launcher,
            "demo.html": self.launcher + '<link href="resources/labs/labs.css">'
                         '<link href="resources/labs/general.css">'
                         '<script src="resources/labs/ui.js"></script>'
                         '<script src="resources/labs/mount.js"></script>'
                         '<body class="museum-labs-page article">' + blocks,
        }

    def verify(self, pages):
        with patch.object(verify_labs.pipeline, "validate", return_value=self.records), \
             patch.object(verify_labs.pipeline, "metadata", side_effect=json.loads):
            return verify_labs.verify_inventory(self.root, lambda key: pages[key].encode())

    def test_approved_reduction_preserves_capabilities(self):
        for kinds in (self.kinds + ["decision"], self.kinds):
            self.assertEqual(len(self.verify(self.stage(kinds))), len(kinds))

    def test_lost_capability_fails_even_if_counts_match(self):
        with self.assertRaisesRegex(ValueError, "process"):
            self.verify(self.stage(self.kinds[:-1] + ["decision"]))

    def test_catalog_mismatch(self):
        pages = self.stage(self.kinds)
        key = "resources/labs/catalog.json"
        items = json.loads(pages[key])
        for changed in (items[1:], items + items[:1], [items[1]] + items[1:]):
            pages[key] = json.dumps(changed)
            with self.assertRaisesRegex(ValueError, "catalog"):
                self.verify(pages)

    def test_changed_inline_data(self):
        pages = self.stage(self.kinds)
        pages["demo.html"] = pages["demo.html"].replace("true", "1", 1)
        with self.assertRaisesRegex(ValueError, "data mismatch"):
            self.verify(pages)

    def test_missing_or_duplicate_entry_on_plain_page(self):
        pages = self.stage(self.kinds)
        for count in (0, 2):
            pages["plain.html"] = self.launcher * count
            with self.assertRaisesRegex(ValueError, "launcher"):
                self.verify(pages)
