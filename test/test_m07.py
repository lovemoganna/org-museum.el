from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import museum_pipeline as publisher
import rule_lab as lab


class WindowRule(unittest.TestCase):
    sample = """* 流入
- 拿这组数据测试：09:59/+10;10:00/+20;10:59/+30;11:00/+40；窗口10至11点。
- 应得到：50。

#+MUSEUM_RULE: m07
"""

    def test_sample(self):
        def read(text):
            return publisher.metadata(text)['_rules'][0][1]['window']
        data = read(self.sample)
        self.assertEqual(data, dict(start=600,end=660,rows=[[599,10],[600,20],[659,30],[660,40]]))
        self.assertEqual(read(self.sample.replace('10:59/+30','10:00/+30'))['rows'][2],[600,30])
        self.assertEqual(read(self.sample.replace('10:59/+30','10:59/-30').replace('：50。','：20。'))['rows'][2],[659,-30])
        for old,new in [('09:59','09:99'), ('+10','+50001'), ('+30','+33'), ('10至11','11至10'),
                        ('10至11','10至25'), ('+30','(eval)'), ('#+MUSEUM_RULE','* 另一标题\n\n#+MUSEUM_RULE')]:
            with self.subTest(change=new), self.assertRaises(publisher.Invalid):
                read(self.sample.replace(old,new))

    def test_ignore_code_examples(self):
        with self.assertRaises(publisher.Invalid):
            publisher.metadata("#+begin_src org\n"+self.sample.replace("#+MUSEUM_RULE:", "#+end_src\n\n#+MUSEUM_RULE:"))

    def test_combination(self):
        source = lab.SOURCE.with_name('m07.org').read_text('utf8')
        for a,b in [('AND','OR'),('笔数 2','笔数 17'),('笔数 2','笔数 0'),('总额 50','总额 501'),
                    ('N-1 | false','N-1 | true'), ('窗口流入笔数','币种一致')]:
            with self.subTest(change=b), self.assertRaises(ValueError):
                lab.compile_rule(source.replace(a,b),'m07')
        html = lab.render(lab.compile_rule(source.replace('笔数 2','笔数 3'),'m07'))
        self.assertEqual(html.count('data-count-target="">3</text>'),2)
