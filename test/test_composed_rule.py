"""New titles, unchanged registered atoms. Real examples from model M08/M10/M11."""
from pathlib import Path
import os
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
import museum_pipeline as pipeline
import rule_lab as lab
import rule_preview

EXAMPLES = [
    "(充值后半小时提现 (AND (= 存在前序充值 true) (<= 最近充值间隔 30)))",
    "(同币种百元事件 (AND (= 币种一致 true) (>= 事件金额 100)))",
    "(七日未结超时 (AND (= 案件未结 true) (> 已过天数 7)))",
    "(七日内仍未结 (AND (= 案件未结 true) (NOT (> 已过天数 7))))",
    "(异常登录模式 (AND (= 新设备登录 true) (OR (= 新IP登录 true) (= 提币地址首次使用 true))))",
    "(窗口金额或笔数 (OR (>= 窗口流入总额 50) (>= 窗口流入笔数 2)))",
]


def block(expr):
    return "#+begin_src lisp :museum interactive :eval never\n" + expr + "\n#+end_src"


class Compositions(unittest.TestCase):
    def test_examples(self):
        for expr in EXAMPLES:
            rule = pipeline.metadata(block(expr))["_rules"][0][1]
            self.assertEqual(lab.inline_rule(lab.views(rule)[0]),rule)
            self.assertTrue(rule["key"].startswith("custom_"))
        self.assertEqual(lab.inline_rule(EXAMPLES[1])["key"], lab.inline_rule(EXAMPLES[1].replace("100","90"))["key"])

    def test_count_before_amount(self):
        rule = lab.inline_rule("(先笔数 (OR (>= 窗口流入笔数 2) (>= 窗口流入总额 100)))")
        self.assertEqual(rule["maximum"],500)
        self.assertEqual([n["target"] for n in rule["root"]["children"]],[2,100])

    def test_fail_closed(self):
        for expr in ["(跨时间 (AND (= 新设备登录 true) (>= 窗口流入总额 80)))",
                     "(折算 (OR (= 币种一致 true) (>= 事件金额 100)))",
                     "(缺少前置 (NOT (> 已过天数 3)))",
                     "(同名 (AND (= 新设备登录 true) (= 新设备登录 false)))",
                     "(非法 (NOT (= 新设备登录 1)))",
                     "(错单位 (AND (= 案件未结 true) (> 已过天数 7小时)))",
                     "(越界 (AND (= 案件未结 true) (> 已过天数 31)))",
                     "(非法 (AND (= 新设备登录 true) (eval x)))",
                     "(未登记 (NOT (= 错误字段 true)))",
                     "(非法 (NOT (= 新设备登录 true))) trailing",
                     "(非法 (NOT (NOT (NOT (NOT (NOT (NOT (= 新设备登录 true))))))))",
                     "(非法 (NOT (= 新设备登录 true)))\n!include file"]:
            with self.subTest(expr=expr), self.assertRaises(pipeline.Invalid):
                pipeline.metadata(block(expr))
        with self.assertRaises(pipeline.Invalid):
            pipeline.metadata(block(EXAMPLES[1])+"\n\n"+block(EXAMPLES[1].replace("100","50")))

    @unittest.skipUnless(os.getenv("MUSEUM_PLANTUML_JAR"), "requires verified PlantUML")
    def test_live_views(self):
        for expr in EXAMPLES:
            with self.subTest(expr=expr):
                rule = lab.inline_rule(expr)
                output = rule_preview.preview(rule)
                self.assertIn("→ 未知",output)
                self.assertIn("→ 命中",output)
                self.assertIn("→ 未命中",output)
                self.assertIn("DuckDB 一致",output)
