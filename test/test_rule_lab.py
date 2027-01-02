import html
import re
import sys
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
import shutil
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import museum_pipeline as pipeline
import rule_lab as lab

source = lab.SOURCE.read_text("utf-8")


class Rules(unittest.TestCase):
    def test_simulation_labels(self):
        text = lab.SOURCE.with_name("m07.org").read_text("utf-8")
        compile_sample = lambda s: lab.compile_rule(s, "m07")
        self.assertEqual(compile_sample(text)["outcomes"][0], [600, False])
        self.assertNotIn("outcomes", compile_sample(text.split("#+NAME: outcomes")[0]))
        for value in ["10:00 | true", "09:59 | true", "24:00 | true", "10:01 | unknown"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                compile_sample(text.replace("10:01 | true", value))

    def test_round_trip(self):
        rule = lab.load('withdrawal')
        result = lab.render(rule)
        expr, diagram = map(html.unescape, re.findall(r"<pre><code[^>]*>(.*?)</code></pre>", result, re.S))
        again = re.sub(r"\(异常提币模式.*?(?=\n#\+end_src)", lambda _: expr, source, flags=re.S)
        self.assertEqual(lab.compile_rule(again), rule)
        self.assertEqual(result.count("data-node="), 6)
        self.assertEqual(diagram.splitlines()[2:-1], [
            "* AND", "** 新设备登录 = true", "** 最近24小时提币金额 >= 20000",
            "** OR", "*** 新IP登录 = true", "*** 提币地址首次使用 = true"])

    def test_bad_rules(self):
        for old, new in [
                ("(= 新IP登录", "(= 未登记"),
                ("(AND", "(OR"), ("新IP登录 true", "新IP登录 false"), ("(= 新IP登录", "(>= 新IP登录"),
                ("20000)", "20000"), ("(OR", "(NOT"),
                ("(OR", "(eval"), ("20000", "true"), ("20000", "-1"), ("38000", "50001"),
                ("新IP登录 true", "新设备登录 false"), ("true))))", "true)))) (print 1)")]:
            with self.subTest(old=old, new=new), self.assertRaises(ValueError):
                lab.compile_rule(source.replace(old, new, 1))

    def test_not(self):
        rule = lab.compile_rule(source.replace("(= 新IP登录 true)", "(NOT (= 新IP登录 false))"))
        self.assertIn("*** NOT", lab.views(rule)[1])
        with self.assertRaisesRegex(ValueError, "图形已过期"):
            lab.render(rule)

    def test_reuse(self):
        other = lab.SOURCE.with_name("m10.org").read_text("utf8")
        for key in ("withdrawal", "m10"):
            result = lab.render(lab.load(key))
            self.assertIn("!include style-ink-and-signal.puml", result)
            self.assertEqual(result.count("<svg "), 2)
            self.assertNotIn("<script", result)
            self.assertIn('class="language-plantuml"', result)
        self.assertIn(">111</text>", lab.render(lab.compile_rule(other.replace("金额 100", "金额 111"), "m10")))
        for a,b in [("币种一致 true", "币种一致 false"), ("AND", "OR"), ("金额 100", "金额 501")]:
            with self.assertRaises(ValueError):
                lab.compile_rule(other.replace(a,b), "m10")

    def test_registry_integrity(self):
        original = lab.ATOMS.read_text("utf8")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "atoms.org"
            shutil.copy(lab.ATOMS.with_suffix(".sha256"), path.with_suffix(".sha256"))
            with patch.object(lab, "ATOMS", path):
                for a, b in [("USDT", "USD"), ("过去24小时", "过去48小时"),
                             ("| 账户 |", "| 设备 |"), ("| 本次提币 |", "| 本月 |"),
                             ("| 申请时点 |", "| 明天 |"), ("模拟登录会话", "另一账户"),
                             ("| currency |", "| device |"), ("| ip |", "| device |"),
                             ("| m10 |", "| ../m10 |"), ("| m10 |", "| withdrawal |"),
                             ("| m10 | event", "| m10 | account")]:
                    with self.subTest(change=b), self.assertRaises(ValueError):
                        changed = original.replace(a, b, 1)
                        self.assertNotEqual(changed, original)
                        path.write_text(changed, encoding="utf8")
                        lab.load("m10")
                path.write_text(original.replace("| ", "|   "), encoding="utf8")
                self.assertEqual(lab.load("m10")["scope"][0], "事件")

    def test_org_only_reuse(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for file in ["atoms.sha256", "m10.wbs.json", lab.STYLE]:
                shutil.copy(lab.SOURCE.with_name(file), root / file)
            catalog = lab.ATOMS.read_text("utf8") + "| lesson | event | 金额边界练习 | 500 |\n"
            (root / "atoms.org").write_text(catalog, encoding="utf8")
            other = lab.SOURCE.with_name("m10.org").read_text("utf8")
            example = other.replace("事件金额阈值", "金额边界练习").replace("金额 100", "金额 200")
            (root / "lesson.org").write_text(example, encoding="utf8")
            with patch.object(lab, "ATOMS", root / "atoms.org"), patch.object(lab, "SOURCE", root / "withdrawal.org"):
                result = lab.render(lab.load("lesson"))
                self.assertIn('id="lab-lesson"', result)
                self.assertEqual(result.count(">200</text>"), 2)
                self.assertFalse((root / "lesson.wbs.json").exists())

    def test_invalid_or_missing_evidence(self):
        for old, new in [("T-1 | false", "T-1 | true"), ("unknown | unknown", "unknown | false"),
                         ("| currency | amount |", "| ip | amount |"), ("#+NAME: checks", "#+NAME: samples")]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                lab.compile_rule(lab.SOURCE.with_name("m10.org").read_text("utf8").replace(old, new), "m10")

    def test_checks_are_reproducible_at_endpoints(self):
        original = lab.SOURCE.with_name("m10.org").read_text("utf8")
        low = original.replace("金额 100", "金额 0")
        high = original.replace("金额 100", "金额 500")
        outside = original.replace("| true | T+1 | true |", "| true | 50000 | true |")
        for example in [low, high, outside]:
            with self.assertRaisesRegex(ValueError, "反例的数值超出教学范围"):
                lab.compile_rule(example, "m10")
        low = low.replace("| true | T-1 | false |", "| true | 0 | true |").replace("T-1", "T")
        lab.compile_rule(low, "m10")
        lab.compile_rule(high.replace("T+1", "T"), "m10")

    def test_history_validation(self):
        source = lab.SOURCE.with_name("m11.org").read_text("utf8")
        self.assertEqual(lab.compile_rule(source, "m11")["timeline"]["observe"], 10)
        for a, b in [("B | 2", "B | 1"), ("B | 2", "B | 32"),
                     ("B | 2", "C | 2"), ("B | 9", "B | 1"),
                     ("假设重开", "关闭"), ("OBSERVE: 10", "OBSERVE: 0"),
                     ("已过天数 7", "已过天数 31"), ("> 已过", ">= 已过"),
                     ("案件未结 true", "案件未结 false")]:
            with self.subTest(change=b), self.assertRaises(ValueError):
                lab.compile_rule(source.replace(a,b), "m11")

    def test_two_rules(self):
        text = "#+MUSEUM_RULE: m10\n\n#+MUSEUM_RULE: m11"
        refs = pipeline.metadata(text)["_rules"]
        self.assertEqual([(i,r["key"]) for i,r in refs], [(0,"m10"), (2,"m11")])
        with self.assertRaises(pipeline.Invalid):
            pipeline.metadata(text + "\n\n#+MUSEUM_RULE: m10")

    def test_sequence_binds_article(self):
        source = """* M08
- 按什么规则计算：每笔提现匹配最近严格更早同账户同币种充值；时间差≤30分钟。
- 拿这组数据测试：D1/A/USDT/10:00; W1/10:30; W2/10:31。
- 应得到：W1命中；W2不命中。

#+MUSEUM_RULE: m08
"""
        read = lambda text: pipeline.metadata(text)["_rules"][0][1]
        rule = read(source)
        self.assertEqual(rule["sequence"], dict(account="A", currency="USDT", deposit=600, withdrawals=[630,631]))
        self.assertIn("&lt;= 最近充值间隔 30", lab.render(rule))
        for a, b in [("同账户","不同账户"), ("最近严格更早","最早"), ("D1/A","D1/AA"), ("10:31","10:29"), ("10:00","24:00"),
                     ("10:30","10:00"), ("30分钟","31分钟"), ("W1命中","W1不命中"),
                     ("W2/10:31", "W2/10:60"), ("#+MUSEUM_RULE:", "* 其它标题\n\n#+MUSEUM_RULE:")]:
            with self.subTest(change=b), self.assertRaises(pipeline.Invalid):
                read(source.replace(a,b))
        self.assertEqual(read(source.replace("10:31","10:00"))["sequence"]["withdrawals"][1], 600)

    def test_opt_in(self):
        tag = "#+MUSEUM_RULE: withdrawal"
        self.assertNotIn("_rules", pipeline.metadata("#+begin_src org\n"+tag+"\n#+end_src"))
        self.assertIn("_rules", pipeline.metadata(tag))
        for bad in [tag+"\n"+tag, tag+"../", tag+" extra"]:
            with self.assertRaises(pipeline.Invalid):
                pipeline.metadata(bad)
