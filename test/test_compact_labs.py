"""Compact Org declarations must render the same full V2 decision payloads."""
import importlib.util
import json
from pathlib import Path
import unittest


spec = importlib.util.spec_from_file_location("pipeline", Path(__file__).parents[1] / "tools/museum_pipeline.py")
pipeline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pipeline)
DATA = dict(facts=["No receipt"], options=["Wait", "Done"], answer=0,
            evidence="Delivery unconfirmed", condition="File transfer")
COUNTER = dict(facts=["Signed receipt"], answer=1, evidence="Delivery confirmed")
SHORT = dict(v=2, kind="decision", unit="delivery", question="Delivered?", data=DATA)
FULL = dict(SHORT, expected="Wait")


class CompactDecisions(unittest.TestCase):
    def test_compact_writer(self):
        for condition in (DATA["condition"], "Different"):
            full = dict(FULL, counter=dict(COUNTER, condition=condition, expected="Done"))
            short = pipeline.compact_decision(full)
            self.assertNotIn("expected", short)
            self.assertNotIn("expected", short["counter"])
            self.assertEqual("condition" in short["counter"], condition != DATA["condition"])
            self.assertEqual(self.parse(short), full)
        with self.assertRaises(pipeline.Invalid):
            pipeline.compact_decision(dict(FULL, expected="Done"))

    def parse(self, lab):
        return pipeline.parse_lab(json.dumps(lab))

    def test_plain_and_paired_roundtrip(self):
        self.assertEqual(self.parse(SHORT), FULL)
        for condition in (DATA["condition"], "Manual handover"):
            alt = dict(COUNTER, condition=condition, expected="Done")
            for source in (SHORT, FULL):
                for counter in (alt, dict(COUNTER, condition=condition)):
                    self.assertEqual(self.parse(dict(source, counter=counter)), dict(FULL, counter=alt))
        compact = dict(SHORT, counter=COUNTER)
        header = "* Delivery\n:PROPERTIES:\n:CUSTOM_ID: delivery\n:END:\n#+MUSEUM_LAB: "
        expanded = pipeline.metadata(header + json.dumps(compact))["_labs"][0]
        self.assertEqual(expanded, dict(FULL, counter=dict(COUNTER, condition="File transfer", expected="Done")))
        self.assertEqual(self.parse(expanded), expanded)

    def test_invalid_or_missing_answer_never_inferred(self):
        for answer in (-1, 2, 1.0, True, None, "0"):
            for lab in (dict(SHORT, data=dict(DATA, answer=answer)),
                        dict(SHORT, counter=dict(COUNTER, answer=answer))):
                with self.subTest(lab=lab), self.assertRaises(pipeline.Invalid):
                    self.parse(lab)
        for key in ("answer", "facts", "evidence"):
            alt = {k:v for k,v in COUNTER.items() if k != key}
            with self.assertRaises(pipeline.Invalid):
                self.parse(dict(SHORT, counter=alt))

    def test_explicit_conflicts_and_non_decisions(self):
        for lab in (dict(SHORT, expected="Done"), dict(SHORT, expected=None),
                    dict(SHORT, counter=dict(COUNTER, expected="Wait")),
                    dict(SHORT, counter=dict(COUNTER, expected=None)),
                    dict(SHORT, counter=dict(COUNTER, condition=None)),
                    dict(SHORT, counter=dict(COUNTER, condition="<script>")),
                    dict(SHORT, counter=dict(COUNTER, answer=0)),
                    dict(SHORT, counter=dict(COUNTER, options=["No", "Yes"])),
                    dict(SHORT, data={k:v for k,v in DATA.items() if k != "answer"}),
                    dict(SHORT, kind="average", data=dict(values=[0, 1]))):
            with self.subTest(lab=lab), self.assertRaises(pipeline.Invalid):
                self.parse(lab)
