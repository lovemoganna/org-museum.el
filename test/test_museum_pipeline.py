import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import subprocess
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

SPEC = importlib.util.spec_from_file_location("pipeline", Path(__file__).parents[1] / "tools/museum_pipeline.py")
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)

def note(note_id="note-12345678", extra=""):
    return (f"#+TITLE: 中文笔记\n#+WIKI_ID: {note_id}\n#+CATEGORY: SQL\n"
            f"#+DATE: 2026-10-04\n#+FILETAGS: :sql:\n#+SOURCE: 用户提供\n"
            f"#+INGEST_ID: ingest-12345678\n\n* 问题\n{extra}\n")

class GitDiagnostics(unittest.TestCase):
    def test_hash_digits_are_not_http_status_codes(self):
        from unittest.mock import patch
        for message, expected in [(b"cannot lock ref: expected a403b401c", "retry"),
                                  (b"unable to access: requested URL returned error: 403", "authentication")]:
            with patch.object(m.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, stderr=message)):
                with self.assertRaisesRegex(m.Invalid, expected):
                    m.git(Path("."), "push")


class Validation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.path = self.root / "notes/programming/sql/note-12345678.org"
        self.path.parent.mkdir(parents=True)
        self.path.write_text(note(), encoding="utf-8")
    def tearDown(self):
        self.tmp.cleanup()
    def test_valid_and_stable_url(self):
        record = m.validate(self.root)[0]
        self.assertEqual(record["href"], "pages/collected/programming/sql/note-12345678.html")
    def test_private_placeholders_are_not_catalogued(self):
        (self.root / "resources").mkdir()
        (self.root / "pages").mkdir()
        records = [{"id": key, "href": "pages/" + key + ".html"}
                   for key in ("hidden", "public")]
        (self.root / "resources/org-museum-related-data.js").write_text(
            "window.ORG_MUSEUM_RELATED_DATA=" + json.dumps({"pages": records}))
        (self.root / "pages/hidden.html").write_text(
            '<meta name="org-museum-privacy-placeholder" content="blocked">')
        (self.root / "pages/public.html").write_text("<article>Visible</article>")
        self.assertEqual([p["id"] for p in m.legacy_records(self.root)], ["public"])
        self.assertTrue((self.root / "pages/hidden.html").exists())

    def test_legacy_shell_retains_article_links_and_placeholder(self):
        (self.root / "pages").mkdir()
        note = self.root / "pages/example.html"
        private = self.root / "pages/private.html"
        private.write_text('<meta name="org-museum-privacy-placeholder" content="blocked">')
        original = private.read_bytes()
        article = '<article><a href="private.html">reference</a></article>'
        note.write_text(
            '<div id="content" class="museum-article-layout" style="--museum-article-max-width: 1320px">'
            + article + '</div><aside id="org-museum-sidebar">\n'
            '<li><a href="private.html">hidden</a></li>\n'
            '<a class="sidebar-starter-pill" href="private.html">hidden</a>\n'
            '<li><a href="example.html">visible</a></li>\n</aside>')
        files = ["pages/example.html", "pages/private.html"]
        m.refresh_legacy_shells(self.root, files)
        result = note.read_text()
        self.assertIn(article, result)
        self.assertIn("980px", result)
        self.assertIn("visible", result)
        self.assertNotIn("hidden", result)
        self.assertEqual(private.read_bytes(), original)
        m.refresh_legacy_shells(self.root, files)
        self.assertEqual(note.read_text(), result)

    def test_missing_header(self):
        self.path.write_text(note().replace("#+SOURCE: 用户提供\n", ""), encoding="utf-8")
        with self.assertRaises(m.Invalid): m.validate(self.root)
    def test_secret_not_disclosed(self):
        secret = "ghp_" + "a" * 36
        with self.assertRaises(m.Invalid) as caught: m.privacy(secret, "note")
        self.assertNotIn(secret, str(caught.exception))
    def test_code_not_interpreted_as_metadata(self):
        self.path.write_text(note(extra="#+begin_src python\nprint('ok')\n#+TITLE: inside code\n#+end_src"), encoding="utf-8")
        self.assertEqual(m.validate(self.root)[0]["title"], "中文笔记")
    def test_unterminated_block(self):
        self.path.write_text(note(extra="#+begin_src python\nprint('ok')"), encoding="utf-8")
        with self.assertRaises(m.Invalid): m.validate(self.root)
    def test_active_export_blocked(self):
        self.path.write_text(note(extra="#+INCLUDE: /private/file"), encoding="utf-8")
        with self.assertRaises(m.Invalid): m.validate(self.root)
    def test_table_cell_line_breaks_allowed(self):
        for br in ("<br>", "<br/>", "<br />"):
            with self.subTest(br=br):
                self.path.write_text(note(extra=(
                    "| 项目 | 说明 |\n|------+------|\n"
                    f"| *步骤* | 第一行@@html:{br}@@第二行@@html:{br}@@第三行 |")), encoding="utf-8")
                self.assertEqual(len(m.validate(self.root)), 1)

    def test_table_break_does_not_allow_other_raw_html(self):
        for snippet in ("<br onclick='alert(1)'>", "<br style='color:red'>",
                        "<br data-x='1'/>", "<script>alert(1)</script>",
                        "<img src=x onerror=alert(1)>", "<div>text</div>",
                        "<br>@@ @@html:<iframe src=x></iframe>"):
            with self.subTest(snippet=snippet):
                self.path.write_text(note(extra=f"| A | B@@html:{snippet}@@C |"), encoding="utf-8")
                with self.assertRaises(m.Invalid):
                    m.validate(self.root)

    def test_break_exception_is_table_only(self):
        for body in ("正文@@html:<br>@@第二行", "#+TITLE: A@@html:<br>@@B",
                     "#+begin_export html\n<br>\n#+end_export"):
            with self.subTest(body=body):
                self.path.write_text(note(extra=body), encoding="utf-8")
                with self.assertRaises(m.Invalid):
                    m.validate(self.root)

    def test_outside_link_blocked(self):
        self.path.write_text(note(extra="[[file:../../../../outside.txt]]"), encoding="utf-8")
        with self.assertRaises(m.Invalid): m.validate(self.root)
    def test_attachments(self):
        asset = self.root / "note-assets/sample.csv"
        asset.parent.mkdir()
        asset.write_text("a,b\n1,2\n", encoding="utf-8")
        self.path.write_text(note(extra="[[file:../../../note-assets/sample.csv]]"), encoding="utf-8")
        self.assertEqual(len(m.validate(self.root)), 1)
    def test_common_media_assets_allowed_by_validation(self):
        directory = self.root / "note-assets"
        directory.mkdir()
        for extension in ("mp3", "wav", "ogg", "m4a", "mp4", "webm"):
            with self.subTest(extension=extension):
                asset = directory / ("sample." + extension)
                asset.write_bytes(b"format validation fixture")
                self.path.write_text(note(extra=f"[[file:../../../note-assets/{asset.name}][媒体]]"), encoding="utf-8")
                self.assertEqual(len(m.validate(self.root)), 1)
    def test_mp3_asset_allowed_by_validation(self):
        asset = self.root / "note-assets/sample.mp3"
        asset.parent.mkdir(exist_ok=True)
        asset.write_bytes(b"ID3" + b"\x00" * 128)
        self.path.write_text(note(extra="[[file:../../../note-assets/sample.mp3][音频]]"), encoding="utf-8")
        self.assertEqual(len(m.validate(self.root)), 1)
    def test_mp3_asset_still_enforces_size_limit(self):
        asset = self.root / "note-assets/oversize.mp3"
        asset.parent.mkdir(exist_ok=True)
        with asset.open("wb") as handle:
            handle.truncate(20 * 1024 * 1024 + 1)
        with self.assertRaises(m.Invalid): m.validate(self.root)
    def test_other_unsupported_binary_still_rejected(self):
        asset = self.root / "note-assets/sample.exe"
        asset.parent.mkdir(exist_ok=True)
        asset.write_bytes(b"MZ")
        with self.assertRaises(m.Invalid): m.validate(self.root)
    def test_failed_build_no_output(self):
        output = self.root / "output"
        with self.assertRaises(OSError): m.build(self.root, self.root, output, "nonexistent-emacs-123")
        self.assertFalse(output.exists())
    def test_publish_status_normalized(self):
        self.path.write_text(note().replace("#+TITLE: 中文笔记\n", "#+TITLE: 中文笔记\n#+WIKI_STATUS: publish\n"), encoding="utf-8")
        records = m.validate(self.root)
        self.assertEqual(records[0]["status"], "published")
    def test_invalid_status_rejected(self):
        self.path.write_text(note().replace("#+TITLE: 中文笔记\n", "#+TITLE: 中文笔记\n#+WIKI_STATUS: drfat\n"), encoding="utf-8")
        with self.assertRaises(m.Invalid): m.validate(self.root)

class SourceSync(unittest.TestCase):
    def test_review_limits_scope_even_with_broken_unselected_draft(self):
        self.write(self.root, "note-12345678", "selected")
        self.write(self.root, "note-87654321", "#+MUSEUM_LAB: broken")
        rel = self.path.relative_to(self.root).as_posix()
        m.validate(self.root, local_files=[rel])
        with self.assertRaises(m.Invalid):
            m.validate(self.root)
        plan = m.review(self.root)
        plan["files"] = [f for f in plan["files"] if f["path"] == rel]
        result = m.sync(self.root, plan)
        self.assertEqual(result["status"], "submitted")
        self.assertEqual(self.run_git(self.root, "diff", "--name-only", plan["base"], "HEAD"), rel)
        self.assertIn("note-87654321", self.run_git(self.root, "status", "--porcelain"))

    def test_review_stale_and_empty_never_push(self):
        self.write(self.root, "note-12345678", "selected")
        plan = m.review(self.root)
        for bad in ({}, dict(plan, files=[]), dict(plan, files=plan["files"]*2)):
            with self.assertRaises(m.Invalid):
                m.sync(self.root, bad)
        self.path.unlink()
        with self.assertRaisesRegex(m.Invalid, "review"):
            m.sync(self.root, plan)
        self.assertEqual(self.run_git(self.remote, "rev-parse", "main"), plan["base"])

    def test_emacs_save_review_and_selected_push(self):
        import os, sys, shutil
        emacs = os.environ.get("MUSEUM_EMACS") or shutil.which("emacs")
        if not emacs:
            self.skipTest("Set MUSEUM_EMACS for batch integration")
        engine = Path(__file__).resolve().parents[1]
        second = self.root / "notes/programming/sql/note-87654321.org"
        second.unlink()
        extra = self.write(self.root, "note-22222222", "unselected")
        before = self.run_git(self.remote, "rev-parse", "main")
        env = dict(os.environ, MUSEUM_TEST_ROOT=str(self.root), MUSEUM_TEST_PYTHON=sys.executable,
                   GIT_ALLOW_PROTOCOL="file")
        run = subprocess.run([emacs, "-Q", "--batch", "-L", str(engine),
                              "-l", str(engine/"test/source-review.el")],
                             env=env, capture_output=True, timeout=70)
        self.assertEqual(run.returncode, 0, run.stderr.decode("utf8", "replace")[-1800:])
        self.assertEqual(self.run_git(self.remote, "diff", "--name-only", before, "main"),
                         self.path.relative_to(self.root).as_posix())
        self.assertIn("reviewed edit", self.run_git(self.remote, "show", "main:notes/programming/sql/note-12345678.org"))
        self.assertFalse(second.exists())
        self.assertTrue(extra.exists())

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.parent = Path(self.tmp.name)
        self.remote = self.parent / "remote.git"
        self.root = self.parent / "local"
        self.other = self.parent / "other"
        self.run_git(self.parent, "init", "--bare", str(self.remote))
        self.run_git(self.parent, "init", "-b", "main", str(self.root))
        self.configure(self.root)
        (self.root / "museum.json").write_text(json.dumps({"publishMode": "actions", "repository": "lovemoganna/org-notes"}))
        self.path = self.write(self.root, "note-12345678", "original")
        self.write(self.root, "note-87654321", "second")
        self.commit(self.root)
        self.run_git(self.root, "remote", "add", "origin", "https://github.com/lovemoganna/org-notes.git")
        self.run_git(self.root, "config", f"url.{self.remote.as_posix()}.insteadOf", "https://github.com/lovemoganna/org-notes.git")
        self.run_git(self.root, "push", "-u", "origin", "main")
        self.run_git(self.parent, "clone", "-b", "main", str(self.remote), str(self.other))
        self.configure(self.other)
    def tearDown(self): self.tmp.cleanup()
    def run_git(self, root, *args):
        p = subprocess.run(["git", "-C", str(root), *args], capture_output=True)
        if p.returncode: self.fail(p.stderr.decode("utf-8", "replace"))
        return p.stdout.decode("utf-8").strip()
    def configure(self, root):
        self.run_git(root, "config", "user.name", "Pipeline test")
        self.run_git(root, "config", "user.email", "pipeline@example.invalid")
    def write(self, root, note_id, body):
        path = root / f"notes/programming/sql/{note_id}.org"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(note(note_id, body), encoding="utf-8")
        return path
    def commit(self, root):
        self.run_git(root, "add", ".")
        self.run_git(root, "commit", "-m", "test source change")
    def publish_other(self):
        self.commit(self.other)
        self.run_git(self.other, "push", "origin", "main")
    def test_disjoint_remote_changes_merge_and_repeat_is_idempotent(self):
        self.write(self.root, "note-12345678", "local saved")
        self.write(self.other, "note-87654321", "remote edit")
        self.publish_other()
        result = m.sync(self.root)
        self.assertEqual(result["status"], "submitted")
        self.assertIn("remote edit", (self.root / "notes/programming/sql/note-87654321.org").read_text(encoding="utf-8"))
        self.assertIn("local saved", self.path.read_text(encoding="utf-8"))
        self.assertEqual(self.run_git(self.root, "status", "--porcelain"), "")
        self.assertEqual(m.sync(self.root)["commit"], result["commit"])
    def test_same_file_conflict_preserves_local_bytes_and_head(self):
        self.write(self.root, "note-12345678", "local saved")
        local_bytes = self.path.read_bytes()
        base = self.run_git(self.root, "rev-parse", "HEAD")
        self.write(self.other, "note-12345678", "remote edit")
        self.publish_other()
        with self.assertRaisesRegex(m.Invalid, "conflict"):
            m.sync(self.root)
        self.assertEqual(self.path.read_bytes(), local_bytes)
        self.assertEqual(self.run_git(self.root, "rev-parse", "HEAD"), base)
    def test_remote_only_updates_local_checkout(self):
        self.write(self.other, "note-12345678", "remote edit")
        self.publish_other()
        result = m.sync(self.root)
        self.assertEqual(result["status"], "unchanged")
        self.assertIn("remote edit", self.path.read_text(encoding="utf-8"))
        self.assertEqual(self.run_git(self.root, "status", "--porcelain"), "")
    def test_offline_preserves_pending_then_recovers(self):
        self.write(self.root, "note-12345678", "saved offline")
        self.run_git(self.root, "config", "--unset-all", f"url.{self.remote.as_posix()}.insteadOf")
        # Git transport substitution is the only failure injected; no Git output is mocked.
        self.run_git(self.root, "config", f"url.{(self.parent / 'missing.git').as_posix()}.insteadOf", "https://github.com/lovemoganna/org-notes.git")
        with self.assertRaises(m.Invalid): m.sync(self.root)
        self.assertIn("saved offline", self.path.read_text(encoding="utf-8"))
        self.run_git(self.root, "config", "--unset-all", f"url.{(self.parent / 'missing.git').as_posix()}.insteadOf")
        self.run_git(self.root, "config", f"url.{self.remote.as_posix()}.insteadOf", "https://github.com/lovemoganna/org-notes.git")
        self.assertEqual(m.sync(self.root)["status"], "submitted")
    def test_staged_changes_are_never_consumed(self):
        self.write(self.root, "note-12345678", "staged")
        self.run_git(self.root, "add", ".")
        before = self.run_git(self.root, "diff", "--cached")
        with self.assertRaises(m.Invalid): m.sync(self.root)
        self.assertEqual(self.run_git(self.root, "diff", "--cached"), before)
    def test_push_race_preserves_changes_then_merges_on_retry(self):
        self.write(self.root, "note-12345678", "local saved during race")
        self.write(self.other, "note-87654321", "concurrent remote save")
        self.commit(self.other)
        remote_sha = self.run_git(self.other, "rev-parse", "HEAD")
        base_sha = self.run_git(self.root, "rev-parse", "HEAD")
        # Transfer the real competing commit without advancing main yet.
        self.run_git(self.other, "push", "origin", "HEAD:refs/heads/racing-save")
        hook = self.root / ".git/hooks/pre-push"
        self.run_git(self.root, "config", "core.hooksPath", str(hook.parent))
        hook.write_text("#!/bin/sh\n" +
                        "unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE\n" +
                        f"git --git-dir='{self.remote.as_posix()}' update-ref refs/heads/main {remote_sha} {base_sha}\n",
                        encoding="utf-8", newline="\n")
        try:
            with self.assertRaisesRegex(m.Invalid, "retry"):
                m.sync(self.root)
        finally:
            hook.unlink()
        self.assertEqual(self.run_git(self.root, "rev-parse", "HEAD"), base_sha)
        self.assertIn("local saved during race", self.path.read_text(encoding="utf-8"))
        self.assertEqual(m.sync(self.root)["status"], "submitted")
        self.assertIn("concurrent remote save", (self.root / "notes/programming/sql/note-87654321.org").read_text(encoding="utf-8"))

class LiveVerification(unittest.TestCase):
    "Exercise the HTTP boundary, including stale deployment and wrong page bytes."
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.commit = "a" * 40
        self.digest = "b" * 64
        self.href = "pages/collected/knowledge/workflow/note-12345678.html"
        self.receipt = {"sourceCommit": self.commit, "notes": [{
            "id": "note-12345678", "status": "published", "href": self.href,
            "sha256": self.digest}]}
        class QuietHandler(SimpleHTTPRequestHandler):
            def log_message(self, *args): pass
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(self.root)))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.site = f"http://127.0.0.1:{self.server.server_port}/"
        self.write_receipt()
        self.page = self.root / self.href
        self.page.parent.mkdir(parents=True)
        self.page.write_text(f'<meta name="museum-source-commit" content="{self.commit}">'
                             f'<meta name="museum-note-sha256" content="{self.digest}">', encoding="utf-8")
    def write_receipt(self):
        (self.root / "museum-release.json").write_text(json.dumps(self.receipt), encoding="utf-8")
    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.tmp.cleanup()
    def test_current_page_returns_verified_receipt(self):
        receipt = m.verify_live(self.site, self.commit, attempts=1, interval=0)
        self.assertEqual(receipt["status"], "published")
        self.assertEqual(receipt["siteUrl"], self.site)
    def test_stale_release_times_out_without_success(self):
        self.receipt["sourceCommit"] = "c" * 40
        self.write_receipt()
        with self.assertRaisesRegex(m.Invalid, "could not be confirmed"):
            m.verify_live(self.site, self.commit, attempts=1, interval=0)
    def test_wrong_content_hash_is_not_published(self):
        self.page.write_text(f'<meta name="museum-source-commit" content="{self.commit}">'
                             f'<meta name="museum-note-sha256" content="{"c" * 64}">', encoding="utf-8")
        with self.assertRaisesRegex(m.Invalid, "could not be confirmed"):
            m.verify_live(self.site, self.commit, attempts=1, interval=0)
    def test_missing_page_is_not_published(self):
        self.page.unlink()
        with self.assertRaisesRegex(m.Invalid, "could not be confirmed"):
            m.verify_live(self.site, self.commit, attempts=1, interval=0)

if __name__ == "__main__": unittest.main()
