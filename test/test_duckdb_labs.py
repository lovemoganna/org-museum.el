"""The build exception is confined to the exact reviewed Emscripten date regexes."""
from collections import Counter
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import museum_pipeline as pipeline


class DuckDBBundle(unittest.TestCase):
    def test_vendor_regex_scope(self):
        path = 'resources/labs/duckdb.js'
        text = (ROOT / path).read_text(encoding='utf-8')
        baseline = pipeline.audited_duckdb_patterns(path, text)
        self.assertTrue(baseline)
        for pattern in pipeline.SECRETS:
            self.assertEqual(Counter(pattern.findall(text)), Counter(pattern.findall(baseline)))
        self.assertFalse(pipeline.audited_duckdb_patterns('resources/post.js', text))
        self.assertFalse(pipeline.audited_duckdb_patterns(path, text + 'file:///private'))

    def test_no_sqlite_asset(self):
        self.assertIn('duckdb-mvp.wasm', pipeline.SQL_RUNTIME)
        self.assertNotIn('sql-wasm-inline.js', pipeline.SQL_RUNTIME)
        for name in pipeline.SQL_RUNTIME:
            self.assertTrue((ROOT / 'resources/labs' / name).is_file())
