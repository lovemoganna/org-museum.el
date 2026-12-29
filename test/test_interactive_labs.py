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

    def test_summary_and_null_handling(self):
        def result(rows):
            return m.metadata("#+MUSEUM_INTERACTIVE: summary\n|金额|\n"+rows)["_labs"][0]["expected"]
        self.assertEqual(result("|NULL|\n|NULL|"),[0,None,None,None])
        self.assertEqual(result("|-50|\n|0|\n|NULL|\n|200|"),[3,150,-50,200])

    def test_rank_ignores_null_and_keeps_tie_order(self):
        text = "#+MUSEUM_INTERACTIVE: rank 成绩\n|姓名|成绩|\n|甲|80|\n|乙|90|\n|丙|NULL|\n|丁|90|\n|戊|80|"
        labs = m.metadata(text+"\n"+self.tag+self.table)["_labs"]
        self.assertEqual(labs[0]["expected"],[[3,3,2],[1,1,1],None,[2,1,1],[4,3,2]])
        self.assertEqual(labs[1]["unit"], "table-average-1")

    def test_group_nulls_and_zero(self):
        lab=m.metadata("#+MUSEUM_INTERACTIVE: group\n|类|值|\n|A|NULL|\n|NULL|0|\n|null|-5|")["_labs"][0]
        self.assertEqual(lab["expected"],[["A",0,None],[None,2,-5]])

    def test_left_join_duplicate_and_missing(self):
        src="#+MUSEUM_INTERACTIVE: join\n|键|值|\n|A|80|\n|B|40|\n|NULL|20|"
        right="|键|名|\n|A|甲|\n|A|乙|\n|NULL|丙|"
        result=m.metadata(src+"\n\n"+right)["_labs"][0]
        self.assertEqual(result["expected"],[[1,1,80],[1,2,80],[2,None,40],[3,None,20]])
        for bad in [src,src+"\n"+right,src+"\n\n文字\n"+right,src+"\n\n|键|键|\n|A|甲|"]:
            with self.assertRaises(m.Invalid):
                m.metadata(bad)

    def test_threshold_equal_zero_unknown(self):
        src="#+MUSEUM_INTERACTIVE: condition 0 分数\n|姓名|分数|\n|甲|-1|\n|乙|0|\n|丙|NULL|"
        self.assertEqual(m.metadata(src)["_labs"][0]["expected"],[False,True,None])
        for bad in ["", "1.5", "1000001","(+ 1 2)"]:
            with self.assertRaises(m.Invalid):
                m.metadata(src.replace("0 分数", bad+" 分数"))
