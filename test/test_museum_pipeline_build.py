"""Run with MUSEUM_TEST_LEGACY pointing to a real legacy org-notes checkout."""
import hashlib
import html
import re
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from urllib.parse import unquote
from unittest.mock import patch

ENGINE = Path(__file__).parents[1]
SPEC = importlib.util.spec_from_file_location("pipeline", ENGINE / "tools/museum_pipeline.py")
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)

class DefaultSQL(unittest.TestCase):
    def test_batch_preserves_source_and_markup(self):
        with tempfile.TemporaryDirectory() as directory:
            site = Path(directory)
            (site / 'pages').mkdir()
            page = site / 'pages/article.html'
            header = '<pre class="src src-duckdb" id="stable"><code class="language-sql">'
            end = '</code></pre>'
            raw = "SELECT sign(-5),sign(0),sign(5);\n"
            literal = "SELECT 'x  y &amp; &lt;/code&gt;', 2 &lt; 4; -- 保留注释\n"
            untouched = (header + 'SELECT $$two  words$$;' + end +
                         header + '<span>SELECT</span> 1;' + end +
                         '<pre class="src src-python"><code>SELECT 42;</code></pre>')
            page.write_text(header + raw + end + header.replace('stable','other') +
                            literal + end + untouched, encoding='utf8')
            m.format_article_sql(site, ENGINE)
            result = page.read_text('utf8')
            self.assertIn('id="stable" data-museum-short="1"', result)
            self.assertIn('SELECT\n  sign(-5),\n  sign(0),\n  sign(5);', result)
            self.assertIn("'x  y &amp; &lt;/code&gt;'", result)
            self.assertIn('-- 保留注释', result)
            self.assertTrue(result.endswith(untouched))
            m.format_article_sql(site, ENGINE)
            self.assertEqual(result, page.read_text('utf8'))

    def test_no_formatter_on_plain_pages(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(m.subprocess, 'run', side_effect=AssertionError):
                m.format_article_sql(Path(directory), ENGINE)



class TutorialCatalog(unittest.TestCase):
    def test_rendered_sql_only(self):
        with tempfile.TemporaryDirectory() as directory:
            site = Path(directory)
            (site / 'pages').mkdir()
            page = site / 'pages/one.html'
            page.write_text('<article class="article-container" data-page-title="A &amp; B">'
                            '<pre class="src src-sql"></pre><pre class="src src-duckdb"></pre>'
                            '</article><pre class="src-sql"></pre>')
            (site / 'pages/two.html').write_text('&lt;pre class="src-sql"&gt;')
            m.write_sql_catalog(site)
            self.assertEqual(json.loads((site / 'sql-tutorials.json').read_text()),
                             [dict(path="pages/one.html", title="A & B", count=2)])


class LegacyAssets(unittest.TestCase):
    def test_export_cleanup_cannot_remove_preserved_page_assets(self):
        with tempfile.TemporaryDirectory(prefix="museum-legacy-assets-") as temporary:
            root = Path(temporary) / "repo"
            (root / "assets").mkdir(parents=True)
            (root / "assets/legacy.png").write_bytes(b"published legacy image")
            (root / "museum.json").write_text(json.dumps({"repository": "owner/site"}))
            output = Path(temporary) / "site"

            def export(_args, **kwargs):
                candidate = Path(kwargs["env"]["MUSEUM_OUTPUT"])
                # The source-only export registry does not know legacy images.
                (candidate / "assets/legacy.png").unlink()
                return subprocess.CompletedProcess(_args, 0, b"", b"")

            with patch.object(m, "validate", return_value=[]), \
                 patch.object(m, "legacy_records", return_value=[]), \
                 patch.object(m, "check_site"), \
                 patch.object(m, "git", return_value="a" * 40), \
                 patch.object(m.subprocess, "run", side_effect=export):
                m.build(root, ENGINE, output, "test-emacs")
            self.assertEqual((output / "assets/legacy.png").read_bytes(),
                             (root / "assets/legacy.png").read_bytes())

def verify_sql_page(test, shell, exported, page):
    """Compare the final page with the checked shell after the SQL pass."""
    if shell == exported:
        return
    src = shell.decode().replace("\r\n", "\n")
    out = exported.decode()
    before = list(m.SQL_BLOCK.finditer(src))
    after = list(m.SQL_BLOCK.finditer(out))
    test.assertTrue(before, str(page))
    test.assertEqual(len(before), len(after), str(page))
    test.assertEqual(m.SQL_BLOCK.sub("", src), m.SQL_BLOCK.sub("", out), str(page))
    queries = [html.unescape(block[3]) for block in before]
    formatted = m.format_sql_batch(queries, ENGINE)
    for old, new, query in zip(before, after, queries):
        test.assertEqual(old[2], new[2])
        test.assertEqual(old[4], new[4])
        test.assertTrue(new[1].startswith(old[1][:-1]))
        extra = new[1][len(old[1]) - 1:-1]
        test.assertRegex(extra, r'^(?: data-museum-(?:run|dataset|context|short)="[^"<>]*")*$')
        expected = old[3] if query == formatted[query] else html.escape(formatted[query], quote=False)
        test.assertEqual(expected, new[3], str(page))


@unittest.skipUnless(os.getenv("MUSEUM_TEST_LEGACY"), "real legacy checkout required")
class BatchBuild(unittest.TestCase):
    def test_real_merge_attachments_chinese_and_no_babel(self):
        with tempfile.TemporaryDirectory(prefix="museum-e2e-") as temporary:
            root = Path(temporary) / "repo"
            subprocess.run(["git", "clone", "--shared", os.environ["MUSEUM_TEST_LEGACY"], str(root)], check=True, capture_output=True)
            note = root / "notes/programming/python/note-e2e12345.org"
            note.parent.mkdir(parents=True, exist_ok=True)
            marker = Path(temporary) / "EXECUTED"
            os.environ["MUSEUM_PROBE"] = str(marker)
            try:
                note.write_text('''#+TITLE: 中文标题：导出不能执行代码
#+WIKI_ID: note-e2e12345
#+CATEGORY: Python
#+FILETAGS: :python:org:
#+DATE: 2026-10-04
#+SOURCE: 自动化回归测试
#+INGEST_ID: ingest-e2e12345

* 未验证的程序
#+name: never-run
#+begin_src emacs-lisp :eval yes
(write-region "bad" nil (getenv "MUSEUM_PROBE"))
#+end_src
#+CALL: never-run()

[[file:../../../note-assets/sample.csv][必要附件]]
''', encoding="utf-8")
                asset = root / "note-assets/sample.csv"
                asset.parent.mkdir(exist_ok=True)
                asset.write_text("id,value\n1,2\n", encoding="utf-8")
                output = Path(temporary) / "site"
                refresh = m.refresh_legacy_shells
                shells = {}

                def verify_before_refresh(site, preserved):
                    # The publisher must preserve all archived bytes before the
                    # separate local reading-shell migration runs.
                    for old in (root / "pages").rglob("*.html"):
                        self.assertEqual(old.read_bytes(), (site / old.relative_to(root)).read_bytes())
                    refresh(site, preserved)
                    shells.update({rel: (site / rel).read_bytes() for rel in preserved})

                with patch.object(m, "refresh_legacy_shells", side_effect=verify_before_refresh) as migrate:
                    receipt = m.build(root, ENGINE, output, os.getenv("MUSEUM_TEST_EMACS", "emacs"))
                    migrate.assert_called_once()
                self.assertFalse(marker.exists(), "Babel must never execute")
                record = next(r for r in receipt["notes"] if r["id"] == "note-e2e12345")
                page = output / record["href"]
                self.assertTrue(page.is_file())
                self.assertIn('type="text/org"', page.read_text(encoding="utf-8"))
                self.assertIn(record["sourceUrl"], page.read_text(encoding="utf-8"))
                self.assertIn("note-e2e12345", (output / "resources/org-museum-related-data.js").read_text(encoding="utf-8"))
                self.assertGreater(receipt["legacyPages"], 0)
                blocked = {path.resolve() for path in (root / "pages").rglob("*.html")
                           if b'name="org-museum-privacy-placeholder"' in path.read_bytes()[:1024]}
                for old in (root / "pages").rglob("*.html"):
                    original = old.read_bytes()
                    rel = old.relative_to(root)
                    exported = shells[rel.as_posix()]
                    verify_sql_page(self, exported, (output / rel).read_bytes(), rel)
                    if original == exported:
                        continue
                    self.assertNotIn(b'org-museum-privacy-placeholder', original[:1024])
                    layout = b'<div id="content" class="museum-article-layout"'
                    sidebar = b'<aside id="org-museum-sidebar"'
                    head, marker, rest = original.partition(layout)
                    self.assertTrue(marker)
                    body, aside, tail = rest.partition(sidebar)
                    # Only whole navigation entries targeting actual privacy
                    # placeholders may disappear. Keep all other bytes intact.
                    if aside:
                        nav, close, scripts = tail.partition(b"</aside>")
                        entries = nav.split(b"\n")
                        for i, entry in enumerate(entries):
                            link = re.fullmatch(
                                rb'(?:<li>)?<a (?:class="sidebar-starter-pill" )?href="([^"]+)">(?:<span>[^<>]*</span>)?[^<>]*</a>(?:</li>)?',
                                entry.strip())
                            if link and (old.parent / unquote(link[1].decode())).resolve() in blocked:
                                entries[i] = b""
                        tail = b"\n".join(entries) + close + scripts
                    for old_text, new_text in (
                        ('segment-btn is-active" data-reading-width="1320" aria-pressed="true"',
                         'segment-btn" data-reading-width="1320" aria-pressed="false"'),
                        ('segment-btn" data-reading-width="980" aria-pressed="false"',
                         'segment-btn is-active" data-reading-width="980" aria-pressed="true"'),
                        ('title="紧凑阅读 980px"', 'title="标准阅读 980px"'),
                        ('title="标准阅读 1024px"', 'title="阅读栏宽 1024px"'),
                    ):
                        head = head.replace(old_text.encode(), new_text.encode())
                    for name in ("org-museum-theme.js", "org-museum-article.js", "org-museum.css"):
                        asset = output / "resources" / name
                        prefix = b"resources/" + name.encode() + b"?v="
                        if prefix in head or prefix in tail:
                            digest = hashlib.sha256(asset.read_bytes()).hexdigest()[:12].encode()
                            pattern = re.escape(prefix) + b"[a-f0-9]+"
                            head = re.sub(pattern, prefix + digest, head)
                            tail = re.sub(pattern, prefix + digest, tail)
                    for width in (b"1024", b"1180", b"1320"):
                        old_width = b' style="--museum-article-max-width: ' + width + b'px"'
                        if body.startswith(old_width):
                            body = old_width.replace(width, b"980") + body[len(old_width):]
                    self.assertEqual(head + marker + body + aside + tail, exported, str(old))
                self.assertFalse((output / "notes").exists())
            finally:
                os.environ.pop("MUSEUM_PROBE", None)

if __name__ == "__main__": unittest.main()
