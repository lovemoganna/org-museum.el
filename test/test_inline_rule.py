"""Publication contract for author-selected Lisp lessons."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import museum_pipeline as pipeline
import rule_lab as lab


class InlineRule(unittest.TestCase):
    def test_registered_templates(self):
        for key in lab.registry():
            source = lab.template(key)
            self.assertIn(":eval never", source)
            rule = lab.inline_rule("\n".join(source.splitlines()[1:-1]))
            self.assertEqual(rule, lab.load(key))
            self.assertIn("<svg", lab.render(rule))

    def test_custom_threshold(self):
        for key, old, new in (("withdrawal", "20000", "21000"), ("m10", "100", "120")):
            block = lab.template(key).replace(old, new)
            meta = pipeline.metadata("正文\n\n" + block + "\n\n下文")
            start, rule = meta["_rules"][0]
            self.assertEqual(start, 2)
            self.assertEqual(meta["_inline"][start], len(block.splitlines())+1)
            self.assertEqual(rule["root"]["children"][1]["target"], int(new))
            for view in lab.views(rule):
                self.assertIn(new, view)
            self.assertIn(">"+new+"</text>", lab.render(rule))

    def test_fail_closed(self):
        src = lab.template("withdrawal")
        for invalid in [
            src.replace("20000", "50001"), src.replace("20000", "20000元"),
            src.replace("新IP登录", "币种一致"), src.replace("AND", "OR"),
            src.replace("20000", "(eval 1)"), src.replace("20000", "2.5"),
            src.replace("20000", "1)"), src.replace(">=", "<="),
            src.replace(":eval never", ":eval yes"), src.replace("true", "false"),
            src + "\n\n#+MUSEUM_RULE: withdrawal", "#+MUSEUM_RULE: withdrawal\n\n" + src,
            src + "\n\n" + src, "正文\n"+src, src+"\n正文", lab.template("m07"),
            lab.template("m08"), "#+WIKI_ID: "+pipeline.MODEL_INDEX+"\n\n"+src,
            src.replace("20000", "1\n#+HTML: <script>"),
            src.replace("#+end_src", ""), src.replace("20000", "9"*1025),
        ]:
            with self.subTest(block=invalid), self.assertRaises(pipeline.Invalid):
                pipeline.metadata(invalid)

    def test_opt_in_only(self):
        src = lab.template("withdrawal")
        for ordinary in (src.replace(":museum interactive", ""), "#+begin_example\n"+src+"\n#+end_example"):
            self.assertNotIn("_rules", pipeline.metadata(ordinary))
        self.assertEqual(pipeline.metadata(src.replace(" :eval never",""))["_rules"][0][1], lab.load("withdrawal"))
