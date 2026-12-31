"""The window explainer may only accompany the matching two runnable queries."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import museum_pipeline as m
import preview_table

ROWS = """SELECT event_id,event_at,change_amount,
sum(change_amount) OVER (ORDER BY event_at,event_id ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)
AS last_three_sum FROM demo_events WHERE id=1 ORDER BY event_at,event_id"""
HOUR = ROWS.replace("event_at,event_id ROWS BETWEEN 2", "event_at RANGE BETWEEN INTERVAL '1 hour'").replace(
    "last_three_sum", "last_hour_sum")


class WindowLesson(unittest.TestCase):
    def setUp(self):
        self.events = json.loads(m.sample_database(ROOT))["employees"]["demo_events"][1]

    def test_preview_render_and_disable(self):
        for flag in ("yes","no"):
            doc = preview_table.render_sql(json.dumps(dict(sql=HOUR, previous=ROWS, run=flag,
                language="sql")), "nonce", "/test").decode()
            self.assertEqual('data-window-pair=' in doc, flag == "yes")
            self.assertEqual('/test/labs/window.js' in doc, flag == "yes")

    def test_reject_drift(self):
        for sql in (HOUR.replace("1 hour","2 hours"), HOUR.replace("last_hour_sum", "custom"),
                    HOUR.replace("id=1","id=2"), HOUR+"; SELECT 1", ROWS):
            with self.assertRaises(m.Invalid):
                m.window_panel([ROWS, sql], self.events)
        for rows in [self.events + [self.events[0]], [[101,1,None,100]]+self.events[1:]]:
            with self.assertRaises(m.Invalid):
                m.window_panel([ROWS,HOUR],rows)

    def test_pair_is_opt_in_and_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            site = Path(d)
            folder=site/"pages"
            folder.mkdir()
            pre='<div><pre class="src src-sql"{}><code class="language-sql">{}</code></pre></div>'
            for name, attr in [("ordinary",""),("enabled",' data-museum-window="compare"')]:
                (folder/(name+".html")).write_text("<head></head>"+pre.format("",ROWS)+pre.format(attr,HOUR))
            for _ in range(2):
                m.format_article_sql(site,ROOT)
            self.assertNotIn("window.js",(folder/"ordinary.html").read_text())
            self.assertEqual((folder/"enabled.html").read_text().count("data-window-pair="),1)

    def test_no_silent_drift_from_shared_org(self):
        with tempfile.TemporaryDirectory() as d:
            note = Path(d)/"notes/programming/duckdb-practice-data/events.org"
            note.parent.mkdir(parents=True)
            note.write_text("CREATE OR REPLACE TEMP VIEW demo_events AS\nSELECT * FROM (VALUES\n"
                            "(101, 1, TIMESTAMP '2026-10-01 08:00:00', 99)\n"
                            ") t(event_id, id, event_at, change_amount);")
            with self.assertRaises(m.Invalid):
                m.verify_window_events(Path(d), self.events)
