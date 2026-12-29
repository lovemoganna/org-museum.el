import importlib.util
import json
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("pipeline", Path(__file__).parents[1] / "tools/museum_pipeline.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
HEADER = "* M03\n:PROPERTIES:\n:CUSTOM_ID: m03\n:END:\n"
CASE = dict(name="single", rule="GT", data={"accounts": [["A", "USDC", 50]]},
            expected=[["A", "USDC", 50, 50, 0]])
LAB = dict(v=1, kind="mean", unit="M03", cases=[CASE])
LINE = "#+MUSEUM_LAB: " + json.dumps(LAB) + "\n"


class LabContract(unittest.TestCase):
    def test_declarations(self):
        self.assertEqual(m.metadata(HEADER + LINE)["_labs"], [LAB])
        for block in ("src", "example"):
            self.assertNotIn("_labs", m.metadata(f"#+begin_{block}\n{LINE}#+end_{block}"))

    def test_placement(self):
        for prefix in ("", HEADER + LINE, HEADER + "*\tOther\n", "* Other\n:CUSTOM_ID: m03\n",
                       HEADER.replace(":END:", ""), HEADER + "* Other\n:CUSTOM_ID: m03\n"):
            with self.subTest(prefix=prefix), self.assertRaises(m.Invalid):
                m.metadata(prefix + LINE)

    def test_contract(self):
        for changes in (dict(v=True), dict(v=2), dict(kind="unknown"), dict(unit="other"),
                        dict(script="alert()"), dict(cases=[]), dict(cases=[CASE, CASE])):
            with self.subTest(changes=changes), self.assertRaises(m.Invalid):
                m.parse_lab(json.dumps({**LAB, **changes}))
        for changes in (dict(name="<img>"), dict(rule=">="), dict(sql="DELETE"),
                        dict(data={"accounts":[["A","USDT",True]]}),
                        dict(data={"accounts":[["A","USDT",1],["A","USDT",2]]}),
                        dict(expected=[["A","USDC",50,50,1]]), dict(expected=[["A","USDC",50,50,False]])):
            with self.subTest(changes=changes), self.assertRaises(m.Invalid):
                m.parse_lab(json.dumps({**LAB, "cases":[{**CASE, **changes}]}))
        with self.assertRaises(m.Invalid):
            m.metadata(HEADER + LINE.replace('{"v"', '{"v":2,"v"'))
        with self.assertRaises(m.Invalid):
            m.metadata(HEADER + LINE + "#+HTML_HEAD: <script>bad</script>")
