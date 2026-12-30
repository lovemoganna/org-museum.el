"""Preview the same normalized and validated payload that the publisher uses."""
import html
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import preview_table as preview


class PreviewLabs(unittest.TestCase):
    def setUp(self):
        self.lesson = dict(v=2, kind="decision", unit="delivery", question="Delivered?",
                           data=dict(facts=["No receipt"], options=["Wait", "Done"], answer=0,
                                     evidence="No confirmation", condition="File transfer"))

    def parse(self, anchor="delivery"):
        return preview.declared_lab(json.dumps(dict(anchor=anchor, value=json.dumps(self.lesson))))

    def test_compact_and_inert(self):
        self.lesson["question"] = "A & B?"
        lab = self.parse()
        self.assertEqual(lab["expected"], "Wait")
        doc = preview.render("", "sample", lab=lab).decode()
        self.assertIn('id="lab-delivery"', doc)
        self.assertIn(html.escape(lab["question"]), doc)
        self.assertNotIn("/labs/ui.js", doc)

    def test_rejects_wrong_section_or_malformed_lesson(self):
        for anchor in ("other", "", "delivery\n:END:", "delivery\u2028:END:"):
            with self.assertRaises(preview.Invalid):
                self.parse(anchor)
        for change in (dict(kind="custom"), dict(expected="Done"), dict(v=9)):
            original = self.lesson
            self.lesson = dict(original, **change)
            with self.assertRaises(preview.Invalid):
                self.parse()
            self.lesson = original
