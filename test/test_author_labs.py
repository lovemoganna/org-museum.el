"""Regression tests for the Emacs authoring bridge."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from lab_author import LABS, SAMPLES, Invalid, build, form, parse_lab, run


class AuthorTests(unittest.TestCase):
    def test_templates_and_reopen(self):
        for kind in [*LABS, *SAMPLES]:
            with self.subTest(kind=kind):
                template = run(dict(kind=kind))
                anchor = template["anchor"] or "sample"
                value = build(kind, anchor, template["form"])
                normalized = parse_lab(value)
                reopened = run(dict(value=value))
                self.assertEqual(parse_lab(build(kind, anchor, reopened["form"])), normalized)
                source = f"* Demo\n:PROPERTIES:\n:CUSTOM_ID: {anchor}\n:END:\n#+MUSEUM_LAB: {value}"
                self.assertEqual(run(dict(source=source, value=value)), {"count": 1})

    def test_decision_answer_and_counter(self):
        text = form("decision") + "反例事实：已签收\n反例答案序号：1\n反例证据缺口：已核对\n"
        text = text.replace("包裹已发出", '"A|B"')
        value = build("decision", "sample", text)
        lab = parse_lab(value)
        self.assertEqual(lab["data"]["facts"], ["A|B"])
        self.assertEqual(lab["expected"], "暂缓")
        self.assertEqual(lab["counter"]["expected"], "确认")
        self.assertEqual(parse_lab(build("decision", "sample", form("decision", lab))), lab)
        with self.assertRaises(Invalid):
            build("decision", "sample", text.replace("反例答案序号：1", "反例答案序号：2"))

    def test_invalid_form_and_mismatched_id(self):
        with self.assertRaises(Invalid):
            build("rank", "other", form("rank"))
        with self.assertRaises(Invalid):
            build("variable", "abc", form("variable") + "阈值：3\n")
        with self.assertRaises(Invalid):
            build("variable", "abc", form("variable").replace("17", "101"))
        with self.assertRaises(Invalid):
            build("average", "abc", form("average").replace("：10", "：<script>"))

    def test_stale_expectation_is_rejected(self):
        value = build("average", "abc", form("average"))
        with self.assertRaisesRegex(Invalid, "第 5 行"):
            run(dict(source="* X\n:PROPERTIES:\n:CUSTOM_ID: abc\n:END:\n#+MUSEUM_LAB: "
                     + value.replace("[30,2]", "[999,2]")))

    def test_changed_batch_reports_only_invalid_rows(self):
        value = build("average", "abc", form("average"))
        items = [dict(anchor="abc", value=value), dict(anchor="abc", value=value, duplicate=True),
                 dict(anchor="other", value=value), dict(anchor="abc", value="{"),
                 dict(table="#+MUSEUM_INTERACTIVE: average\n| 数值 |\n| 1 |\n| 2 |\n"),
                 dict(table="#+MUSEUM_INTERACTIVE: average\n| 数值 |\n| x |\n| 2 |\n")]
        issues = run(dict(changes=items))["issues"]
        self.assertEqual([bool(issue) for issue in issues], [False, True, True, True, False, True])
        self.assertIn("重复", issues[1])
        self.assertIn("CUSTOM_ID", issues[2])
