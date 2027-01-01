"""Examples and counterexamples for the exact subset of Org SQL expectations."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from sql_expect import compare


def check(expected, columns, *rows, sql="SELECT 1"):
    return compare(dict(expected="预期结果：" + expected, sql=sql),
                   dict(tables=[dict(columns=columns, rows=rows, count=len(rows))]))


class Expectations(unittest.TestCase):
    def test_salary_update(self):
        expected = "Alice 加 500 后为 5500，减 500 后为 4500，奖金 500，半薪 2500；Bob 奖金 1050。"
        names = ["name", "salary", "increased", "reduced", "bonus", "half_salary"]
        a = ["Alice", 5000, 5500, 4500, 500, 2500]
        b = ["Bob", 7000, 7500, 6500, 1050, 3500]
        self.assertEqual(check(expected, names, a, b)["status"], "pass")
        a[2] += 100
        reply = check(expected, names, a, b)
        self.assertEqual(reply["status"], "fail")
        self.assertRegex(reply["message"], "Alice.*increased.*5500.*5600")
        self.assertEqual(check(expected.replace("加 500", "加 600"), names, a, b)["status"], "manual")

    def test_table_projection(self):
        expected = "\n| name | qualified（是否达标） |\n|---+---|\n| Alice | TRUE |"
        columns = ["name", "salary", "qualified"]
        match = check(expected, columns, ["Alice", 5, True])
        self.assertEqual(match["status"], "pass")
        self.assertIn("salary", match["message"])
        self.assertEqual(check(expected, ["name", "salary"], ["Alice", 5])["status"], "manual")
        self.assertEqual(check(expected + "\n| Bob | TRUE |", columns, ["Alice", 5, True])["status"], "fail")
        self.assertEqual(check(expected, columns, ["Alice", 5, 1])["status"], "fail")
        self.assertEqual(check(expected, columns)["status"], "fail")
        self.assertEqual(check(expected + "\n补充条件", columns, ["Alice", 5, True])["status"], "manual")
        self.assertEqual(check(expected, columns + ["name"])["status"], "manual")

    def test_literals(self):
        for text, value in [("42。", 42), ("12.34", 12.34), ("文本123", "123"),
                            ("日期", "日期"), ("NULL", None), ("true", True),
                            ("2026-12-01 10:00:00", "2026-12-01T10:00:00.000")]:
            with self.subTest(text=text):
                self.assertEqual(check(text, ["x"], [value])["status"], "manual" if text == "日期" else "pass")
        for text, value in [("NULL", "NULL"), ("TRUE", 1), ("007", 7), ("42", 41.99999)]:
            self.assertEqual(check(text, ["x"], [value])["status"], "fail")
        self.assertEqual(check("a=2，b=3。", ["b", "a"], [3, 2])["status"], "pass")
        self.assertEqual(check("a=2，a=3。", ["a"], [3])["status"], "manual")

    def test_sequences(self):
        self.assertEqual(check("1,2。", ["x"], [1], [2])["status"], "pass")
        self.assertEqual(check("1,2。", ["x", "y"], [1, 2])["status"], "pass")
        self.assertEqual(check("1,2；2,3。", ["x", "y"], [1, 2], [2, 3])["status"], "pass")
        self.assertEqual(check("FALSE、TRUE。", ["x", "y"], [1, False], [2, True])["status"], "manual")

    def test_aggregated_text(self):
        self.assertEqual(check("a,b。", ["x"], ["a,b"], sql="SELECT string_agg(x,',')")["status"], "manual")

    def test_ambiguous_cases(self):
        self.assertEqual(check("1", ["x"], [1], sql="SELECT random()")["status"], "manual")
        self.assertEqual(check("约 1", ["x"], [1])["status"], "manual")
        self.assertEqual(check("1", ["x"], *([[1]] * 50))["status"], "manual")
        self.assertEqual(compare(dict(expected="1"), dict(tables=[{}, {}]))["status"], "manual")

    def test_inclusive_bounds(self):
        text = "Alice、Charlie，边界 5000 和 6000 均包含。"
        cols = ["name", "salary"]
        for a,b,verdict in [(6000,5000,"pass"),(5000,5999,"fail"),(None,6000,"manual")]:
            self.assertEqual(check(text, cols, ["Alice",a], ["Charlie",b])["status"], verdict)
        self.assertEqual(check(text, cols, ["Alice",5000], ["Bob",6000])["status"], "fail")
