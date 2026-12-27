import json
import unittest
from test_labs import m

class GeneralContract(unittest.TestCase):
    def check(self, kind, data, expected):
        lab = dict(v=2, kind=kind, question="预测结果", unit="lesson-1",
                   data=data, expected=expected)
        self.assertEqual(m.parse_lab(json.dumps(lab)), lab)
        for patch in [dict(expected=None), dict(unit="../bad"), dict(question="<img>"),
                      dict(data={**data, "code":"evil"}), dict(v=True)]:
            with self.assertRaises(m.Invalid):
                m.parse_lab(json.dumps({**lab, **patch}))

    def test_equality(self):
        self.check("variable", dict(terms=[["A",10,3],["B",20,7]], threshold=17), [170,10,True])

    def test_duplicate(self):
        self.check("relation",dict(nodes=[["A","甲","1"],["B","乙","2"]],
                   edges=[["A","交易","B"],["A","交易","B"]], unique=True), [1,1])

    def test_first_gate(self):
        self.check("process",dict(steps=[["开始",False],["结束",True]]),[0,False])

    def test_decision(self):
        self.check("decision",dict(facts=["缺证"],options=["否","是"],answer=0,
                   evidence="缺少来源",condition="待核"),"否")

    def test_paired_decision(self):
        base = dict(v=2, kind="decision", unit="case", question="是否足够",
                    data=dict(facts=["无来源","待核"], options=["否","是"], answer=0,
                              evidence="缺少来源", condition="待核"), expected="否")
        counter = dict(facts=["已补充来源"], answer=1, evidence="来源可核验",
                       condition="已核", expected="是")
        def parse(**changes):
            return m.parse_lab(json.dumps(dict(base, counter={**counter, **changes})))
        self.assertEqual(parse()["counter"], counter)
        for patch in [dict(expected="否"),dict(facts=["待核","无来源"]),dict(answer=0,expected="否"),
                      dict(facts=["无来源","待核","待核"]),
                      dict(answer=True),dict(code="alert"),dict(evidence="<script>")]:
            with self.assertRaises(m.Invalid):
                parse(**patch)

    def test_bad_inputs(self):
        for kind, data, expected in [
            ("relation",dict(nodes=[["A","甲","1"],["B","乙","2"]],
                    edges=[["A","交易","X"]], unique=True),[1,0]),
            ("process",dict(steps=[["A",1],["B",True]]),[2,True]),
            ("variable",dict(terms=[["A",20,0],["B",30,1]],threshold=30),[30,1,True]),
            ("decision",dict(facts=["缺证"],options=["否","是"],answer=2,
                    evidence="缺少来源",condition="待核"),"是")]:
            with self.assertRaises(m.Invalid):
                m.parse_lab(json.dumps(dict(v=2,unit="demo",kind=kind,question="判断",
                                            data=data,expected=expected)))
