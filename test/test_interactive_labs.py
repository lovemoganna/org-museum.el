"""Explicit author-controlled average tables."""
import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import museum_pipeline as m

class InteractiveTables(unittest.TestCase):
    tag = "#+MUSEUM_INTERACTIVE: average"
    table = "\n| 余额 |\n|------|\n| 100 |\n| 200 |\n| NULL |\n"

    def test_no_implicit_labs(self):
        for text in [self.table, "#+begin_src org\n"+self.tag+self.table+"#+end_src"]:
            self.assertNotIn("_labs",m.metadata(text))

    def test_same_heading_multiple_tables(self):
        labs=m.metadata("* A\n"+self.tag+self.table+self.tag+" 数量\n|姓名|数量|\n|甲|-1|\n|乙|0|")["_labs"]
        self.assertEqual([x["expected"] for x in labs],[[300,2],[-1,2]])
        self.assertNotEqual(labs[0]["unit"],labs[1]["unit"])
        self.assertEqual(m.metadata(self.tag+"\n|值|\n|NULL|\n|null|")["_labs"][0]["expected"],[0,0])

    def test_reject_ambiguity_invalid_values_and_unknown_kinds(self):
        for data in ["\n正文", "\n|值|\n|1|", "\n|值|\n|2.5|\n|3|", "\n|1|\n|2|\n|3|",
                     "\n|甲|乙|\n|1|2|\n|3|4|"," 甲\n|甲|甲|\n|1|2|\n|3|4|",
                     "\n|值|\n|1000001|\n|3|", "\n|值|\n|1|\n|(+ 1 2)|"]:
            with self.subTest(data=data), self.assertRaises(m.Invalid):
                m.metadata(self.tag+data)
        with self.assertRaises(m.Invalid):
            m.metadata("#+MUSEUM_INTERACTIVE: javascript"+self.table)
