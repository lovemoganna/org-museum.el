import json
from pathlib import Path
import tempfile
import unittest

from test_museum_pipeline import m

ENGINE = Path(__file__).resolve().parents[1]


class SqlSamples(unittest.TestCase):
    def test_inference(self):
        for table, group in m.TABLE_GROUP.items():
            self.assertEqual(m.sql_dataset(f"SELECT * FROM main.{table}"), group)
        self.assertEqual(m.sql_dataset("CREATE TEMP TABLE demo_t AS SELECT * FROM demo_employees; SELECT * FROM demo_t"), "employees")
        self.assertEqual(m.sql_dataset("SELECT 'x;y'; SELECT * FROM main.users"), "fiat")
        self.assertIsNone(m.sql_dataset("SELECT * FROM users; SELECT * FROM account"))
        for query in (
            "WITH account(id) AS (VALUES(1)) SELECT * FROM account",
            "SELECT 'from users' -- FROM demo_events",
            "SELECT * FROM private.users",
            "SELECT * FROM users JOIN demo_events USING(id)",
            "SELECT * FROM customers; DELETE FROM customers",
            "SELECT * FROM read_csv('customers')",
        ):
            self.assertIsNone(m.sql_dataset(query), query)

    def test_catalog_and_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "pages").mkdir()
            page = site / "pages/test.html"
            page.write_text('<article class="article-container">' + ''.join(
                f'<pre class="src src-sql"{attr}><code class="language-sql">SELECT * FROM account;</code></pre>'
                for attr in ('', ' data-museum-run="no"', ' data-museum-dataset="employees"')
            ) + '</article>')
            m.format_article_sql(site, ENGINE)
            m.format_article_sql(site, ENGINE)
            m.write_sql_catalog(site)
            self.assertEqual(json.loads((site / "sql-tutorials.json").read_text())[0]["count"], 2)
            self.assertEqual(page.read_text().count('data-museum-dataset='), 2)
            self.assertEqual(page.read_text().count('data-museum-dataset="accounts"'), 1)

    def test_archived_sql_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            archive = site / "pages/sql"
            archive.mkdir(parents=True)
            def block(q, options=""):
                return f'<pre class="src src-sql"{options}><code class="language-sql">{q}</code></pre>'
            content = block('CAST(u.uid AS VARCHAR) = CAST(f.uid AS VARCHAR)') + block("SELECT 'ATTACH'") + block("SET threads=1", ' data-museum-run="no"')
            (archive / "old.html").write_text(content)
            (site / "pages/new.html").write_text(content)
            for _ in range(2):
                m.format_article_sql(site, ENGINE)
            for page, count in [(archive / "old.html", 2), (site / "pages/new.html", 1)]:
                text = page.read_text("utf8")
                self.assertEqual(text.count('data-museum-run="no"'), count)
                self.assertEqual(text.count('data-museum-context='), count)

    def test_samples_follow_lessons(self):
        data = json.loads(m.sample_database(ENGINE))
        self.assertEqual(set(data), set(m.DATASETS))
        self.assertEqual(len(data["customers"]["customers"][1]), 5)
        self.assertEqual(len([row for row in data["fiat"]["fiat_transactions"][1]
                              if row[1] == "784231905"]), 4)
        self.assertEqual(data["employees"]["demo_dirty"][1][0][1], " Alice ")

    def test_invalid_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "resources/labs/datasets.org"
            path.parent.mkdir(parents=True)
            valid = (ENGINE / "resources/labs/datasets.org").read_text("utf8")
            for bad in (valid.replace("5000", "false"), valid.replace("demo_dirty", "unknown")):
                path.write_text(bad, "utf8")
                with self.assertRaises(m.Invalid):
                    m.sample_database(Path(tmp))
