import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from lesson_integrity import compare_pages


def section(unit):
    return (f'<section id="lab-{unit}" data-museum-lab="{{&quot;unit&quot;:&quot;{unit}&quot;}}">'
            '<details><summary>查看参考判断</summary>原有参考</details></section>')


DOC = ('<article class="article-container" data-page-id="note">'
       '<aside class="museum-article-meta"><dd>约 1 分钟</dd></aside>'
       '<section class="museum-org-view" hidden data-source-hash="123">源码</section>'
       '<h1>正文</h1><h2 id="first">标题</h2>'
       '<div class="outline-text-2" id="text-orgabc1234">'
       '<p>第一段<a href="path#x">引用</a></p><p>重复</p><p>重复</p>'
       '<pre class="src src-sql">SELECT\n  1</pre><img src="figure.png" alt="图示">'
       '<p>尾段</p></div><h2 id="second">下节</h2><p>原有实验</p>'
       + section("old") + '</article>')


class LessonIntegrity(unittest.TestCase):
    def compare(self, updated, baseline=DOC):
        with tempfile.TemporaryDirectory() as d:
            before, after = Path(d, "before.html"), Path(d, "after.html")
            before.write_text(baseline, encoding="utf8")
            after.write_text(updated, encoding="utf8")
            return compare_pages(before, after)

    def test_two_labs_preserve_existing_lab(self):
        updated = (DOC.replace("约 1", "约 2").replace("源码", "更新源码")
                   .replace("text-orgabc1234", "text-org1234567")
                   .replace("尾段</p>", "尾段</p><p>预测 <code>1</code></p>" + section("first"))
                   .replace("</article>", "<p>再修改</p>" + section("second") + "</article>"))
        metrics = self.compare(updated)
        self.assertEqual((metrics["labs"], metrics["added_labs"]), (1, 2))
        self.assertEqual((metrics["links"], metrics["source_blocks"]), (1, 1))
        json.dumps(metrics)

    def test_no_new_prompt(self):
        updated = DOC.replace("尾段</p>", "尾段</p>" + section("first"))
        self.assertEqual(self.compare(updated)["added_labs"], 1)
        with self.assertRaises(ValueError):
            self.compare(updated.replace("尾段", "篡改"))

    def test_tampering(self):
        for a, b in [
            ("第一段", "更改"), ('href="path#x"', 'href="path#y"'), ("引用", ""),
            ("<p>重复</p>", ""), ('id="first"', 'id="text-org1234567"'),
            ("标题", "新标题"), ("figure.png", "替换.png"), ("  1", " 1"),
            ("&quot;old&quot;", "&quot;changed&quot;"), ("原有参考", ""),
            (section("old"), ""), (section("old"), section("old") * 2),
            ('data-page-id="note"', 'data-page-id="another"'),
            ("<p>尾段</p>", '<p hidden>尾段</p>'), ("</article>", ""),
        ]:
            with self.subTest(a=a), self.assertRaises(ValueError):
                self.compare(DOC.replace(a, b, 1))

    def test_even_volatile_ids_must_stay_if_referenced(self):
        before = DOC + '<a href="#text-orgabc1234">目录</a>'
        with self.assertRaises(ValueError):
            self.compare(before.replace("abc1234", "1234567"), before)

    def test_prompt_may_not_shadow_existing_anchor(self):
        extra = '<p id="first">伪造锚点</p>' + section("second")
        with self.assertRaises(ValueError):
            self.compare(DOC.replace("</article>", extra + "</article>"))

    def test_never_exempt_real_heading(self):
        before = DOC.replace('id="first"', 'id="text-org1234567"')
        with self.assertRaises(ValueError):
            self.compare(before.replace("1234567", "7654321"), before)

    def test_no_empty_pair(self):
        with self.assertRaises(ValueError):
            self.compare("", "")
