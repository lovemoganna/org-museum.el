"""Regression tests for unnumbered and changed-only authoring."""
import sys
from pathlib import Path
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import sql_review as r
import lab_author as a

BLOCK = "#+begin_src sql\nSELECT 42;\n#+end_src\n"
CHUNK = "** SQL-NUM\n:PROPERTIES:\n:CUSTOM_ID: sql-num-001\n:END:\n" + BLOCK + "- 应得到：42。\n- 注意：其他内容。\n"


class Batch(unittest.TestCase):
    def test_adjacent_and_identical(self):
        text = BLOCK * 2 + CHUNK
        entries = r.inventory(text)
        self.assertEqual([c["source"] for c in entries], [1,4,11])
        self.assertEqual(len({c["digest"] for c in entries}), 3)
        self.assertEqual(entries[-1]["expected"], "预期结果：42。")
        seen = [c["digest"] for c in entries]
        self.assertFalse(r.selected(text, dict(batch=True, seen=seen)))
        edit = text.replace("42。", "43。")
        self.assertEqual([c["source"] for c in r.selected(edit, dict(batch=True, seen=seen))], [11])
        self.assertEqual(a.changed_issue(dict(review=edit, sql=True, seen=seen))[0]["line"], 11)
        self.assertFalse(a.changed_issue(dict(review=edit, sql=True, seen=seen[:2])))

    def test_file_fixture(self):
        self.assertEqual(r.m.sql_dependencies("SELECT * FROM read_csv('fixtures/users.csv')", None), ["fiat"])
        self.assertEqual(r.m.sql_dependencies("COPY (SELECT * FROM demo_salary_history) TO 'out.parquet'", None), ["employees"])
        text = BLOCK.replace("42", "* FROM demo_employees")
        first = r.inventory(text)[0]
        with patch.object(r.m, "sample_database", return_value=b'{"employees":{"demo_employees":[]}}'):
            self.assertNotEqual(first["digest"], r.inventory(text)[0]["digest"])

    def test_batch_cannot_confirm_mismatch_or_skipped(self):
        text = CHUNK + CHUNK.replace("001","002").replace("42。","43。") + BLOCK.replace("sql","sql :run no")
        entries = r.inventory(text)
        def execute(samples, assets, **kw):
            self.assertEqual(kw, dict(isolated=True, capture=True))
            return [dict(s, tables=[dict(columns=["n"], rows=[[42]], count=1)]) for s in samples]
        blocks = [dict(sourceLine=c["source"],sql=c["sql"]) for c in entries[:2]]
        with patch.object(a,"changed_sql",return_value=blocks), patch.object(a,"format_sql_batch",return_value={"SELECT 42;":"SELECT 42;"}), patch("audit_sql.execute_samples",side_effect=execute):
            result = a.run(dict(reviewSql=True, batch=True, source=text, emacs="emacs"))
        self.assertEqual([c["key"] for c in result["items"]], ["sql-num-001"])
        self.assertIn("预期 43，实际 42", result["report"])
        self.assertIn("未执行 1", result["report"])

    def test_suggest_number_only_after_successful_replay(self):
        def execute(samples, assets, **kw):
            return [dict(samples[0], tables=[dict(columns=["n"], rows=[[43]], count=1)])]
        with patch.object(a, "changed_sql", return_value=[dict(sourceLine=5,sql="SELECT 43;")]), \
             patch.object(a, "format_sql_batch",return_value={"SELECT 43;":"SELECT 43;"}), \
             patch("audit_sql.execute_samples",side_effect=execute):
            result = a.run(dict(reviewSql=True, source=CHUNK, line=5, emacs="emacs"))
        self.assertEqual(result["update"]["after"], "- 应得到：43。")
        self.assertFalse(result["items"])
