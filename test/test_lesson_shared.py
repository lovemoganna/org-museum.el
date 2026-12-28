from itertools import product
from pathlib import Path
import sqlite3
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import lesson_shared as shared


SOURCE = """- 要回答：哪些账户共享设备。
- 用哪些对象和字段：Account(id); Link(account_id,device_id,observed_at)。
- 按什么规则计算：账户与设备 N:M；去重；共享不等于同人。
- 每行代表：无序账户对。
- 拿这组数据测试：A/D1; B/D1; C/D2; A/D1重复。
- 应得到：A-B。
- 别漏掉：排除自关联；公共设备降低证据强度。"""


def parse(text):
    return shared.extract(dict(title='共享设备', body=text.splitlines()))


class Shared(unittest.TestCase):
    def test_extract_and_change_one_device(self):
        draft, evidence = parse(SOURCE)
        self.assertEqual(draft['kind'], 'shared')
        self.assertEqual(evidence, SOURCE.splitlines())
        data = draft['data']
        self.assertEqual(shared.expected(data), [['A','B']])
        other = shared.counter(data)
        self.assertEqual(data['links'], [['A','D1'],['B','D1'],['C','D2'],['A','D1']])
        self.assertEqual(other['links'], [['A','D1'],['B','D1'],['C','D1'],['A','D1']])
        self.assertEqual(shared.expected(other), [['A','B'],['A','C'],['B','C']])

    def test_other_labels_and_repeated_devices(self):
        src = SOURCE.replace('A/D1; B/D1; C/D2; A/D1重复',
                             'X3/H2; X1/H2; X1/H7; X3/H7; Y/H7').replace('A-B','X3-X1、X1-Y、X3-Y')
        self.assertEqual(shared.expected(parse(src)[0]['data']), [['X1','X3'],['X1','Y'],['X3','Y']])
        empty = SOURCE.replace('B/D1','B/D3').replace('A-B','无')
        self.assertEqual(shared.expected(parse(empty)[0]['data']), [])

    def test_no_false_positive(self):
        self.assertIsNone(parse('账户共享设备，只是一种线索。'))
        for old, new in [('去重','不去重'),('无序','有序'),('排除自关联','包含自关联'),
                         ('N:M','1:N'), ('A/D1重复','A/D2重复'), ('A-B','A-A'),
                         ('A-B','A-B;B-A'), ('A-B','A-C'),('C/D2','<x>/D1'),
                         ('device_id','merchant_id'),('A-B。','A-B。\n- 应得到：A-B。'),
                         ('A-B。','A-B。\n仅限同日使用的设备。')]:
            with self.subTest(new=new), self.assertRaises(ValueError):
                parse(SOURCE.replace(old,new))

    def test_invalid_and_no_counter(self):
        for links in [[], [['A','D']], [['A','D'],['B','x']], [['A','D'],['B',None]],
                      [['A','D']]*17, [['A','D'],['A','D','1']]]:
            with self.assertRaises(ValueError):
                shared.expected(dict(links=links))
        with self.assertRaises(ValueError):
            shared.counter(dict(links=[['A','D'],['B','D']]))

    def test_against_independent_sql(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('create table links (account text, device text)')
        for sample in product(list(product('ABC',('D1','D2'))), repeat=4):
            db.execute('delete from links')
            db.executemany('insert into links values (?,?)', sample)
            rows = db.execute('''select distinct a.account, b.account from links a
                               join links b on a.device=b.device and a.account<b.account
                               order by 1,2''')
            self.assertEqual(shared.expected(dict(links=list(map(list,sample)))),list(map(list,rows)))
