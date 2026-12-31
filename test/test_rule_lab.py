import html
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import museum_pipeline as pipeline
import rule_lab as lab

source = lab.SOURCE.read_text("utf-8")


class Rules(unittest.TestCase):
    def test_round_trip(self):
        rule = lab.load('withdrawal')
        result = lab.render(rule)
        expr, diagram = map(html.unescape, re.findall(r"<pre>(.*?)</pre>", result, re.S))
        again = re.sub(r"\(异常提币模式.*?(?=\n#\+end_src)", lambda _: expr, source, flags=re.S)
        self.assertEqual(lab.compile_rule(again), rule)
        self.assertEqual(result.count("data-node="), 6)
        self.assertEqual(diagram.splitlines()[1:-1], [
            "* AND", "** 新设备登录 = true", "** 最近24小时提币金额 >= 20000",
            "** OR", "*** 新IP登录 = true", "*** 提币地址首次使用 = true"])

    def test_bad_rules(self):
        for old, new in [
                ("(= 新IP登录", "(= 未登记"), ("USDT", "USD"), ("过去24小时", "过去48小时"),
                ("(AND", "(OR"), ("新IP登录 true", "新IP登录 false"), ("(= 新IP登录", "(>= 新IP登录"),
                ("| 账户 |", "| 设备 |"), ("| 本次提币 |", "| 本月 |"), ("| 申请时点 |", "| 明天 |"),
                ("模拟登录会话", "另一账户"), ("20000)", "20000"), ("(OR", "(NOT"),
                ("(OR", "(eval"), ("20000", "true"), ("20000", "-1"), ("38000", "50001"),
                ("新IP登录 true", "新设备登录 false"), ("true))))", "true)))) (print 1)")]:
            with self.subTest(old=old, new=new), self.assertRaises(ValueError):
                lab.compile_rule(source.replace(old, new, 1))

    def test_not(self):
        rule = lab.compile_rule(source.replace("(= 新IP登录 true)", "(NOT (= 新IP登录 false))"))
        self.assertIn("*** NOT", lab.render(rule))

    def test_opt_in(self):
        tag = "#+MUSEUM_RULE: withdrawal"
        self.assertNotIn("_rule", pipeline.metadata("#+begin_src org\n"+tag+"\n#+end_src"))
        self.assertIn("_rule", pipeline.metadata(tag))
        for bad in [tag+"\n"+tag, tag+"../", tag+" extra"]:
            with self.assertRaises(pipeline.Invalid):
                pipeline.metadata(bad)
