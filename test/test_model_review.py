"""Regression checks for the model index. Set MUSEUM_ONTOLOGY_ORG to run with real data."""
from pathlib import Path
import os
import re
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import lab_author
import museum_pipeline as pipeline


class ModelReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.getenv('MUSEUM_ONTOLOGY_ORG'):
            raise unittest.SkipTest('set MUSEUM_ONTOLOGY_ORG to the reviewed model index')
        cls.path = Path(os.environ['MUSEUM_ONTOLOGY_ORG'])
        cls.text = cls.path.read_text(encoding='utf8')

    def pending(self, text):
        return [r['model'] for r in pipeline.model_reviews(text, pipeline.metadata(text))]

    def test_scope(self):
        self.assertEqual(self.pending(self.text), [])
        self.assertEqual(self.pending(self.text.replace('\n', '\r\n')), [])
        self.assertEqual(self.pending(self.text.replace('\n\n', '\n\n\n')), [])
        self.assertEqual(self.pending(self.text + '\n普通笔记链接说明。\n'), [])
        self.assertEqual(self.pending('#+TITLE: 示例\n* M01 对象属性\n- 状态：已验证。'), [])

    def test_all_status_lines(self):
        for key in pipeline.MODEL_IDS:
            before, body = self.text.split('* ' + key + ' ', 1)
            changed = before + '* ' + key + ' ' + body.replace('要回答：', '要回答：新版', 1)
            with self.subTest(model=key):
                self.assertEqual(self.pending(changed), [key])
                with self.assertRaisesRegex(pipeline.Invalid, key):
                    lab_author.run({'source':changed})

    def mutate(self, source, key, field="拿这组数据测试"):
        prefix, tail = source.split("* " + key + " ", 1)
        body, rest = tail.split("\n* ", 1)
        def increment(match):
            return match[1] + str(int(match[2]) + 1)
        updated, n = re.subn(rf"(?m)^(- {field}：.*?)([0-9]+)(?=[^0-9\n]*$)",
                             increment, body)
        self.assertEqual(n, 1)
        return prefix + "* " + key + " " + updated + "\n* " + rest

    def test_examples_and_expected_values(self):
        changed = self.text
        for key in ("M01", "M10", "M11", "M13"):
            changed = self.mutate(changed, key)
        self.assertEqual(self.pending(changed), ['M01', 'M10', 'M11', 'M13'])
        self.assertEqual(self.pending(self.mutate(self.text, "M12", "应得到")), ['M12'])
        report = lab_author.run({'changes':[{'review':changed}]})['issues'][0]
        self.assertEqual(len(report), 4)
        for row in report:
            self.assertTrue(changed.splitlines()[row['line']-1].startswith('- 状态：'))

    def test_rule_dependency(self):
        meta = pipeline.metadata(self.text)
        rule = next(r for _,r in meta['_rules'] if r['key']=='m10')
        rule['root']['children'][1]['target'] += 1
        self.assertEqual([r['model'] for r in pipeline.model_reviews(self.text,meta)], ['M10'])

    def test_missing_duplicate_and_moved(self):
        for text in (self.text.replace('* M01 ', '* M02 '),
                     self.text.replace(':CUSTOM_ID: m01', ':CUSTOM_ID: m05'),
                     self.text.replace('- 状态：','- 已移除：',1),
                     self.text.replace('- 状态：','- 状态：已验证。\n- 状态：',1),
                     self.text.replace('* M02 ', '** 例外\n- 应得到：错误。\n* M02 '),
                     self.text.replace('* M01 ', '#+begin_example\n* M01 ').replace(
                         '* M02 ', '#+end_example\n* M02 '),
                     re.sub(r"(?m)^- 应得到：.*$", lambda m: "#+begin_example\n" +
                            m[0] + "\n#+end_example", self.text, count=1)):
            with self.assertRaises(pipeline.Invalid):
                self.pending(text)
        self.assertEqual(self.pending(re.sub('^:MUSEUM_REVIEW: .*\n','', self.text,
                                             count=1, flags=re.M)), ['M01'])

    def test_saved_file_and_publisher(self):
        root = self.path.parents[3]
        original = Path.read_text
        def stale(path, *args, **kwargs):
            if path == self.path:
                return self.mutate(self.text, 'M13')
            return original(path, *args, **kwargs)
        with patch.object(Path, 'read_text', stale):
            with self.assertRaisesRegex(pipeline.Invalid, 'M13 待复核'):
                pipeline.validate(root, local_files=[self.path.relative_to(root).as_posix()])
