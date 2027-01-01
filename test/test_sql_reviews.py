"""SQL case checks never execute article code on save or publication."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import museum_pipeline as m
import lab_author as author


class Reviews(unittest.TestCase):
    def setUp(self):
        uid, (letter, count) = next(iter(m.SQL_SERIES.items()))
        self.note = f"#+WIKI_ID: {uid}\n" + "".join(
            f"* {letter}{i:02} · 测试\n#+begin_src sql :exports code\n"
            "SELECT salary+500 FROM demo_employees;\n#+end_src\n"
            "预期结果如下。\n| Alice | 5500 |\n表后结论\n" for i in range(1, count+1))
        self.meta = m.metadata(self.note)
        lines = self.note.splitlines()
        for c in reversed(m.sql_cases(self.note, self.meta)):
            lines.insert(c["line"], c["stamp"])
        self.note = "\n".join(lines)

    def test_one_changed_case(self):
        for before, after in [("500 FROM", "600 FROM"), ("5500", "5600"), ("表后结论", "表后更正"),
                              (":exports code", ":run no"), (m.SQL_STAMP, "# removed ")]:
            text = self.note.replace(before, after, 1)
            issues, = author.run(dict(changes=[dict(review=text, sql=True)]))["issues"]
            self.assertEqual([i["line"] for i in issues], [2])
            with self.assertRaisesRegex(m.Invalid, "待复核"):
                author.run(dict(source=text))

    def test_scope_and_structure(self):
        m.check_sql_reviews(self.note.replace("\n", "\r\n"), self.meta)
        self.assertEqual(m.sql_cases(self.note, {}), [])
        for text in [self.note.replace("01 ·", "02 ·", 1), self.note.replace("预期", "", 1),
                     self.note.replace("#+end_src", "", 1), self.note.rsplit("\n* ", 1)[0],
                     "#+PROPERTY: header-args:sql :var x=1\n" + self.note]:
            with self.assertRaises(m.Invalid):
                m.sql_cases(text, self.meta)

    def test_no_babel_or_disabled_execution(self):
        with patch.object(author, "changed_sql", return_value=[]) as parse:
            for option in (":var x=(foo)", ":run no"):
                with self.assertRaises(m.Invalid):
                    author.run(dict(reviewSql=True, line=2, emacs="emacs",
                                    source=self.note.replace(":exports code", option, 1)))
            self.assertEqual(parse.call_count, 1)

    def test_fixture_drift(self):
        with patch.object(m, "sample_database", return_value=b"{}"):
            with self.assertRaisesRegex(m.Invalid, "待复核"):
                m.check_sql_reviews(self.note, self.meta)
