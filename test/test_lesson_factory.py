import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
import lesson_factory as f


HEADER = "* Example\n:PROPERTIES:\n:CUSTOM_ID: demo\n:END:\n\n"
STEPS = """| 步骤 | 操作 | 产出 |
|------+-------+------|
| 1. Setup | 导入 | 输入 |
| 2. Check | 核对 | 依据 |
| 3. End | 确认 | 结果 |
"""
BRANCH = "判断分支：全部通过时，提交；有缺项时，补充；已过期时，重测。\n"


class Factory(unittest.TestCase):
    def test_review_requires_exact_version_and_all_units(self):
        version, units = {'source':'fixture','patch':'demo'}, ['a','b']
        verdict = dict(identity=version, units=units, approved=True, reason='fixture test')
        self.assertEqual(f.review_status(version,units,None)['status'],'REVIEW_REQUIRED')
        self.assertEqual(f.review_status(version,units,verdict)['status'],'READY_FOR_PR')
        for changes in [dict(identity={'source':'old'}),dict(units=['b']),dict(approved=1),
                        dict(reason=' '),dict(approved=False)]:
            with self.assertRaises(ValueError):
                f.review_status(version, units, {**verdict,**changes})

    def plan(self, content):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'unit.org').write_text(content, encoding='utf8')
            row = dict(path='unit.org', href='unit.html', wiki='demo')
            with patch.object(f.lessons, 'scan', return_value=[row]):
                return f.plan(root)

    def test_sources_and_counter(self):
        for content, expected, alternate in [(STEPS, [1,False], [3,True]), (BRANCH, '提交','补充')]:
            text = HEADER + content
            job, = self.plan(text)['jobs']
            self.assertEqual(job['lab']['expected'], expected)
            self.assertEqual(job['other']['expected'], alternate)
            before = b'\xef\xbb\xbf' + text.replace('\n','\r\n').encode()
            after = f.render(before,[job])
            self.assertTrue(after.startswith(before))
            self.assertNotIn(b'\n', after.replace(b'\r\n',b''))
            self.assertFalse(self.plan(after.decode('utf-8-sig'))['jobs'])

    def test_skip_not_guess(self):
        for text in [HEADER+STEPS.replace('2.', '4.'), HEADER+BRANCH+BRANCH,
                     HEADER+STEPS+'\n | 4. D | 必须复核 | 4 |\n',
                     HEADER+'以下是旧规定，已废止，不能继续使用。\n'+BRANCH,
                     HEADER+'这些任务可以并行执行。\n'+STEPS,
                     HEADER.replace('demo','非法')+BRANCH, HEADER+BRANCH.replace('补充','提交'),
                     HEADER+BRANCH.replace('重测','<script>'),
                     HEADER+STEPS.replace('核对','导入'), HEADER+STEPS+BRANCH,
                     HEADER+'#+begin_example\n'+STEPS+'#+end_example\n',
                     HEADER.replace('Example','COMMENT Example')+BRANCH,
                     HEADER+'* Other\n'+BRANCH, HEADER+'** Other\n'+BRANCH,
                     HEADER+'遇到问题时，要根据经验判断。\n']:
            with self.subTest(text=text):
                self.assertFalse(self.plan(text)['jobs'])

    def test_indented_continuation_is_not_dropped(self):
        job, = self.plan(HEADER+STEPS+'  | 4. D | 必须复核 | 4 |\n')['jobs']
        self.assertEqual(job['other']['expected'], [4, True])

    def test_legal_lower_ranked_anchor(self):
        text = ('* no anchor\n案例 表达证据不足，不能判断事实。\n' +
                HEADER + '示例 核对事实，仍需补证。\n')
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'note.org').write_text(text,encoding='utf8')
            row = dict(path='note.org',href='index.html',id='id',title='Test',status='published')
            with patch.object(f.pipeline, 'validate', return_value=[row]):
                record, = f.lessons.scan(root, f.pipeline)
                self.assertEqual(record['options'][0]['anchor'], 'demo')

    def test_failed_recheck_invalidates_status(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            f.write(out/'status.json', {'status':'READY_FOR_PR'})
            f.write(out/'plan.json', {})
            with patch.object(sys, 'argv', ['factory','check',str(out/'source'),str(out)]), \
                 patch.object(f,'gate',side_effect=ValueError('damaged')):
                with self.assertRaises(ValueError):
                    f.main()
            self.assertEqual(json.loads((out/'status.json').read_text())['status'],'BLOCKED')

    def test_missing_plan_invalidates_prior_approval(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            f.write(out/'status.json', {'status':'READY_FOR_PR'})
            with patch.object(sys, 'argv', ['factory','check',str(out/'source'),str(out)]):
                with self.assertRaisesRegex(ValueError, 'plan.json'):
                    f.main()
            self.assertEqual(json.loads((out/'status.json').read_text())['status'],'BLOCKED')
