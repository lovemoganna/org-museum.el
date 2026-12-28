"""Literal SQL extraction must never execute a source query."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import lesson_sql_semantics as sql

AVG = 'SELECT AVG(x) FROM (VALUES (10),(20),(NULL)) t(x);'
WEIGHTED = 'SELECT weighted_avg(x,w) FROM (VALUES (10,1),(20,3)) t(x,w);'


def section(query, answer):
    return dict(sql=[query], body=['- 应得到：' + answer + '。'])


class LiteralQueries(unittest.TestCase):
    def test_average_keeps_input_order_and_nulls(self):
        for inputs, answer, expected, values in [
            ('(10),(20),(NULL)', '15', [30,2], [10,20,None]),
            ('(10),(20),(0)', '10.0', [30,3], [10,20,0]),
            ('(NULL),(0),(NULL)', '0', [0,1], [None,0,None]),
        ]:
            case = section(' select Avg( X )\n FROM (VALUES '+inputs+') T (x) ; ', answer)
            draft, evidence = sql.extract(case)
            self.assertEqual(draft['kind'], 'average')
            self.assertEqual(draft['data'], {'values': values})
            self.assertEqual(evidence['expected'], expected)
            self.assertEqual(evidence, json.loads(json.dumps(sql.describe(case))))

    def test_weighted_keeps_weights(self):
        draft, evidence = sql.extract(section(WEIGHTED, '17.50'))
        self.assertEqual(draft['kind'], 'variable')
        self.assertEqual([row[1:] for row in draft['data']['terms']], [[10,1],[20,3]])
        self.assertEqual((evidence['numerator'], evidence['denominator']), (70,4))
        with self.assertRaises(ValueError):
            sql.extract(section(WEIGHTED,'17.5000000001'))

    def test_review_only_shapes(self):
        for projection, answer in [('SUM(x)','30'), ('COUNT(*),COUNT(x),COUNT(DISTINCT x)','3,2,2'),
                                   ('min(x),max(x)','10,20'), ('MEDIAN(x)','15')]:
            case = section(AVG.replace('AVG(x)',projection),answer)
            self.assertEqual(sql.describe(case)['dependencies'], ['X'])
            self.assertIsNone(sql.extract(case))
        for op, last in [('rank','3'),('dense_rank','2')]:
            query = f'SELECT x,{op}() OVER(ORDER BY x DESC) FROM (VALUES (100),(100),(50)) t(x) ORDER BY x DESC;'
            description = sql.describe(section(query, '100→1；100→1；50→'+last))
            self.assertEqual(description['constraints'], ['ORDER BY X DESC'])
            with self.assertRaises(ValueError):
                sql.describe(section(query, '100→1；100→2；50→3'))

    def test_unknown_queries_not_interpreted(self):
        for query in [AVG+'SELECT 1', AVG+' -- note', '-- '+AVG, '/* '+AVG+' */',
                      AVG.replace('10','1+9'), AVG.replace('AVG(x)','AVG(DISTINCT x)'),
                      AVG.replace('SELECT','SEL ECT'), AVG.replace('NULL','read_csv(1)'),
                      AVG.replace('20',"'20'"), AVG.replace('t(x)','t(w)'),
                      AVG.replace(';',' WHERE x > 0'), AVG.replace('AVG','other_avg'),
                      WEIGHTED.replace('10,1','10,0'), WEIGHTED.replace('10,1','NULL,1')]:
            with self.subTest(query=query):
                self.assertIsNone(sql.extract(section(query,'15')))
                self.assertIsNone(sql.describe(section(query,'15')))
        self.assertIsNone(sql.describe(dict(sql=[AVG, AVG],body=[])))

    def test_claim_must_be_unique_and_exact(self):
        for body in [[], ['# - 应得到：15。'], ['- 应得到：15。']*2, ['- 应得到：约15。'],
                     ['- 应得到：15。错误示例。'], ['- 应得到：10。']]:
            with self.assertRaises(ValueError):
                sql.extract(dict(sql=[AVG], body=body))
        with self.assertRaises(ValueError):
            sql.extract(section(AVG.replace('20','200'), '105'))
