"""Cross-check grounded drafts against the exporter and independent arithmetic."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
import lesson_factory as factory
import lesson_semantics as model


BALANCE = """- 要回答：期末余额是否可对账。
- 按什么规则计算：期初+期间已入账净变动=期末；费用计入账本。
- 每行代表：账户×币种×期间。
- 拿这组数据测试：期初20; +40,-10,-3费用;期末47。
- 应得到：差额0。"""


class Semantics(unittest.TestCase):
    def section(self, body):
        return next(factory.lessons.leaves('* Example\n:PROPERTIES:\n:CUSTOM_ID: trial\n:END:\n'+body))

    def generate(self, body):
        s = self.section(body)
        description, extracted = model.analyze(s)
        return factory.make_job(dict(wiki='id',path='a',href='b'),s,extracted)

    def test_posting(self):
        job = self.generate(BALANCE)
        self.assertEqual(job['lab']['expected'],[47,0])
        self.assertEqual(job['other']['expected'],[50,3])
        for bad in ['期末45','期末0','期末47美元']:
            with self.assertRaises(ValueError):
                self.generate(BALANCE.replace('期末47',bad))

    def test_visible_hypotheses(self):
        source = '1. 数据完整则核对，材料缺失则补充。'
        job = self.generate(source)
        self.assertEqual(job['lab']['expected'],'核对')
        self.assertEqual(job['other']['expected'],'补充')
        for prefix in ['反面教材','已废止','旧版','错误做法']:
            self.assertEqual(model.analyze(self.section(prefix+'\n'+source)),(None,None))
        with self.assertRaises(ValueError):
            self.generate('姓名相同则核对，姓名相同则补充。')

    def test_code_boundaries(self):
        sql = '#+begin_src sql\nSELECT AVG(x) FROM (VALUES (2),(4),(NULL)) t(x);\n#+end_src\n- 应得到：3。'
        job = self.generate(sql)
        self.assertEqual(job['lab']['expected'],[6,2])
        self.assertEqual(job['other']['expected'],[6,3])
        for code in [sql.replace('src sql','src python'),sql.replace('src sql','src sql :eval yes'),
                     sql.replace('SELECT','DELETE; SELECT'), sql.replace('#+end_src','')]:
            self.assertIsNone(model.analyze(self.section(code))[1])

    def test_publisher_rejects_malformed_and_wrong_results(self):
        for kind, data, expected in [('average',{'values':[2,None]},[2,1]),
                ('shared',{'links':[['X','D1'],['Y','D1']]},[['X','Y']]),
                ('balance',{'opening':5,'entries':[['费用',-1,True]],'closing':4},[4,0])]:
            lab = dict(v=2,kind=kind,question='Example',unit='test',data=data,expected=expected)
            factory.pipeline.parse_lab(json.dumps(lab))
            for bad in [dict(expected=[]),dict(data=dict(data,code='x'))]:
                with self.assertRaises(ValueError):
                    factory.pipeline.parse_lab(json.dumps({**lab,**bad}))
