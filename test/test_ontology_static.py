"""Execute the static Org examples against an isolated DuckDB database.

Set MUSEUM_ONTOLOGY_ORG to the article path outside the paired checkout.
The examples use integer amounts, one snapshot day and a single budget year.
"""
from decimal import Decimal
import os
from pathlib import Path
import re
import unittest

try:
    import duckdb
except ImportError:
    duckdb = None


@unittest.skipIf(duckdb is None, 'DuckDB is needed for the Org sample checks')
class StaticModels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if 'MUSEUM_ONTOLOGY_ORG' in os.environ:
            article = Path(os.environ['MUSEUM_ONTOLOGY_ORG'])
        else:
            notes = Path(__file__).resolve().parents[2] / 'museum-rule-notes'
            if not notes.exists():
                raise unittest.SkipTest('Set MUSEUM_ONTOLOGY_ORG to the model index')
            article, = (notes / 'notes/knowledge/local-ontology-model-index').glob('*.org')
        cls.text = article.read_text(encoding='utf8')

    def example(self, model):
        section, = re.findall(rf'^\* {model} [^\n]*\n(.*?)(?=^\* |\Z)',
                              self.text, flags=re.M | re.S)
        sample, = re.findall(r'^- 拿这组数据测试：(.+?)。$', section, re.M)
        answer, = re.findall(r'^- 应得到：(.+?)。$', section, re.M)
        return sample, answer

    def setUp(self):
        self.db = duckdb.connect(':memory:')
        self.addCleanup(self.db.close)

    def accounts(self, sample):
        self.db.execute('CREATE TABLE account(id VARCHAR PRIMARY KEY, currency VARCHAR, balance INTEGER)')
        self.db.executemany('INSERT INTO account VALUES (?, ?, ?)',
                            [row.split('/') for row in sample.split('; ')])

    def test_m01_snapshot_unique_account(self):
        sample, answer = self.example('M01')
        self.accounts(sample)
        row, = self.db.execute('SELECT id, currency, balance FROM account').fetchall()
        self.assertEqual(','.join(map(str, row)), answer)
        with self.assertRaises(duckdb.ConstraintException):
            self.db.execute('INSERT INTO account VALUES (?, ?, ?)', [row[0], row[1], row[2]+1])

    def test_m02_currency_totals(self):
        sample, answer = self.example('M02')
        self.accounts(sample)
        expected = sorted((currency, int(amount)) for currency, amount in
                          (pair.split('=') for pair in answer.split('; ')))
        totals = """SELECT currency, SUM(balance) FROM account WHERE currency IS NOT NULL
                    GROUP BY currency ORDER BY currency"""
        self.assertEqual(self.db.execute(totals).fetchall(), expected)
        self.db.execute("INSERT INTO account VALUES ('missing', NULL, 999)")
        self.assertEqual(self.db.execute(totals).fetchall(), expected)
        self.assertEqual(self.db.execute('SELECT id FROM account WHERE currency IS NULL').fetchall(),
                         [('missing',)])

    def test_m05_budget_period_and_missing_limit(self):
        sample, answer = self.example('M05')
        key, entries = sample.split('; ')
        category, currency, month, cap = key.split('/')
        self.db.execute("""CREATE TABLE budget(category VARCHAR, currency VARCHAR, period VARCHAR,
                         cap INTEGER, PRIMARY KEY(category, currency, period))""")
        self.db.execute('INSERT INTO budget VALUES (?, ?, ?, ?)', [category, currency, month, cap])
        self.db.execute("""CREATE TABLE tx(category VARCHAR, currency VARCHAR, period VARCHAR,
                         kind VARCHAR, amount INTEGER)""")
        # A bare amount carries forward the preceding transaction kind.
        kind = None
        for entry in entries.split('、'):
            parsed = re.fullmatch(r'(消费|退款)?(\d+)', entry)
            self.assertIsNotNone(parsed)
            kind = parsed[1] or kind
            self.assertIsNotNone(kind)
            self.db.execute('INSERT INTO tx VALUES (?, ?, ?, ?, ?)',
                            [category, currency, month, kind, parsed[2]])
        query = """
            WITH sums AS (
                SELECT category, currency, period,
                       SUM(amount) FILTER (WHERE kind='消费') AS spend
                FROM tx GROUP BY category, currency, period
            )
            SELECT spend, CASE WHEN cap IS NOT NULL THEN greatest(spend-cap, 0) END, spend / nullif(cap, 0)
            FROM sums LEFT JOIN budget USING(category, currency, period)
            WHERE category=? AND currency=? AND period=?
        """
        def result():
            row, = self.db.execute(query, [category, currency, month]).fetchall()
            return row

        spent, excess, ratio = result()
        self.assertEqual(f'支出{spent}; 超额{excess}', answer)
        self.assertAlmostEqual(ratio, spent/int(cap))
        for outlier in [('其他', currency, month), (category, 'OTHER', month),
                        (category, currency, '上月')]:
            self.db.execute("INSERT INTO tx VALUES (?, ?, ?, '消费', 999)", outlier)
        self.assertEqual(result(), (spent, excess, ratio))
        with self.assertRaises(duckdb.ConstraintException):
            self.db.execute('INSERT INTO budget SELECT * FROM budget')
        self.db.execute('UPDATE budget SET cap=0')
        self.assertEqual(result(), (spent, spent, None))
        self.db.execute('DELETE FROM budget')
        self.assertEqual(result(), (spent, None, None))

    def test_m06_snapshot_deltas(self):
        sample, answer = self.example('M06')
        account, currency, series = sample.split('/', 2)
        readings = [point.split('/') for point in series.split('; ')]
        expected = [None if item == 'NULL' else int(item)
                    for item in answer.removeprefix('变化 ').split(',')]
        self.db.execute("""CREATE TABLE snapshot(id VARCHAR, currency VARCHAR, at_time TIME,
                         balance INTEGER, PRIMARY KEY(id, currency, at_time))""")
        insert = 'INSERT INTO snapshot VALUES (?, ?, ?, ?)'
        self.db.executemany(insert, [[account, currency, t, b] for t, b in reversed(readings)])
        query = """
            SELECT balance - lag(balance) OVER (
                PARTITION BY id, currency ORDER BY at_time
            ) FROM snapshot
            QUALIFY id=? AND currency=? ORDER BY at_time
        """
        def deltas():
            return [row[0] for row in self.db.execute(query, [account, currency]).fetchall()]

        self.assertEqual(deltas(), expected)
        self.db.execute(insert, ['other', currency, '09:30', 500])
        self.db.execute(insert, [account, 'OTHER', '10:30', 800])
        self.assertEqual(deltas(), expected)
        t, b = readings[0]
        with self.assertRaises(duckdb.ConstraintException):
            self.db.execute(insert, [account, currency, t, int(b)+1])

    def test_m12_reconciliation(self):
        sample, answer = self.example('M12')
        parts = re.fullmatch(r'期初(\d+); (.+);期末(\d+)', sample)
        self.assertIsNotNone(parts)
        opening, entries, closing = parts.groups()
        # The article supplies one account, currency and period. Synthetic IDs
        # distinguish duplicate records from two valid equal amounts.
        self.db.execute("""CREATE TABLE ledger(id INTEGER PRIMARY KEY, account VARCHAR,
                         currency VARCHAR, period INTEGER, booked BOOLEAN, amount DECIMAL(20, 8))""")
        fees = []
        for i, token in enumerate(entries.split(',')):
            entry = re.fullmatch(r'([+-]\d+)(费用)?', token)
            self.assertIsNotNone(entry)
            if entry[2]:
                fees.append(i)
            self.db.execute("INSERT INTO ledger VALUES (?, 'A', 'USDT', 1, true, ?)", [i, entry[1]])

        def balance():
            return self.db.execute("""
                SELECT ?::DECIMAL(20,8) + coalesce(sum(amount), 0) AS projected,
                       projected - ?::DECIMAL(20,8)
                FROM ledger WHERE account='A' AND currency='USDT' AND period=1 AND booked
            """, [opening, closing]).fetchone()

        self.assertEqual(balance(), (Decimal(closing), Decimal(answer.removeprefix('差额'))))
        fee, = fees
        self.db.execute("UPDATE ledger SET booked=false WHERE id=?", [fee])
        self.assertEqual(balance(), (130, 2))
        self.db.execute("UPDATE ledger SET booked=true")
        with self.assertRaises(duckdb.ConstraintException):
            self.db.execute("INSERT INTO ledger SELECT * FROM ledger")
        self.db.execute("""INSERT INTO ledger VALUES (10,'B','USDT',1,true,50),
                         (11,'A','USDC',1,true,50), (12,'A','USDT',2,true,50),
                         (13,'A','USDT',1,true,0.00000001)""")
        self.assertEqual(balance()[1], Decimal('0.00000001'))
        self.db.execute("INSERT INTO ledger VALUES (14,'A','USDT',1,true,0.00000001)")
        self.assertEqual(balance()[1], Decimal('0.00000002'))

    def test_m13_contributions(self):
        sample, answer = self.example('M13')
        self.db.execute("""CREATE TABLE metric(period INTEGER, category VARCHAR, n INTEGER NOT NULL,
                         PRIMARY KEY(period, category))""")
        self.db.execute("CREATE TABLE aliases(raw VARCHAR PRIMARY KEY, canonical VARCHAR)")
        categories = []
        for row in sample.split('; '):
            category, counts = row.split()
            categories.append(category)
            old, new = counts.split('→')
            self.db.execute("INSERT INTO metric VALUES (1,?,?), (2,?,?)", [category, old, category, new])

        def changes():
            # A missing period leaves the total and all shares unknown.
            rows = self.db.execute("""
                WITH mapped AS (
                  SELECT period, coalesce(canonical,category) AS label, sum(n) AS n
                  FROM metric LEFT JOIN aliases ON category=raw GROUP BY 1,2
                ), delta AS (
                  SELECT label, b.n-a.n AS contribution
                  FROM (SELECT * FROM mapped WHERE period=1) a
                  FULL JOIN (SELECT * FROM mapped WHERE period=2) b USING(label)
                ), totals AS (
                  SELECT *, CASE WHEN count(contribution) OVER ()=count(*) OVER ()
                                 THEN sum(contribution) OVER () END AS total FROM delta
                )
                SELECT label, contribution, total, contribution/nullif(total,0) FROM totals
            """).fetchall()
            return {key: (delta, total, share) for key, delta, total, share in rows}

        baseline = changes()
        for delta, total, share in baseline.values():
            if total:
                self.assertAlmostEqual(share, delta / total)
            else:
                self.assertIsNone(share)
        signed = ','.join(f'{baseline[c][0]:+d}' for c in categories)
        self.assertEqual(f'贡献{signed};总变化{baseline[categories[0]][1]:+d}', answer)
        self.db.execute("UPDATE metric SET category='renamed' WHERE period=2 AND category=?", [categories[0]])
        incomplete = changes()
        self.assertIsNone(incomplete[categories[0]][0])
        self.assertIsNone(incomplete['renamed'][0])
        self.assertTrue(all(total is None and share is None for _, total, share in incomplete.values()))
        self.db.execute("INSERT INTO aliases VALUES ('renamed', ?)", [categories[0]])
        self.assertEqual(changes(), baseline)
        total = baseline[categories[0]][1]
        self.db.execute("INSERT INTO metric VALUES (1,'extra',?),(2,'extra',?)",
                        [max(total, 0), max(-total, 0)])
        self.assertEqual(changes()['extra'], (-total, 0, None))
        self.assertTrue(all(share is None for _, _, share in changes().values()))

    def test_m14_distinct_evidence_and_provenance(self):
        sample, answer = self.example('M14')
        sample = re.fullmatch(r'(F\d+)关联(E\d+(?:,E\d+)*); (F\d+)无证据', sample)
        self.assertIsNotNone(sample)
        linked, ids, empty = sample.groups()
        self.db.execute('CREATE TABLE finding(id VARCHAR PRIMARY KEY, version VARCHAR)')
        self.db.execute('CREATE TABLE evidence(id VARCHAR PRIMARY KEY, source VARCHAR, observed DATE)')
        self.db.execute('CREATE TABLE links(finding_id VARCHAR, evidence_id VARCHAR)')
        # No source, version or timestamp was supplied by the original example.
        self.db.execute('INSERT INTO finding VALUES (?, NULL), (?, NULL)', [linked, empty])
        for eid in ids.split(','):
            self.db.execute('INSERT INTO evidence VALUES (?, NULL, NULL)', [eid])
            self.db.execute('INSERT INTO links VALUES (?, ?)', [linked, eid])

        def trace():
            return self.db.execute("""
                SELECT f.id, f.version, count(DISTINCT e.id), count(DISTINCT e.source),
                       count(DISTINCT e.id) FILTER (WHERE e.source IS NOT NULL
                           AND e.observed IS NOT NULL AND f.version IS NOT NULL)
                FROM finding f LEFT JOIN links l ON f.id=l.finding_id
                LEFT JOIN evidence e ON e.id=l.evidence_id
                GROUP BY f.id,f.version ORDER BY f.id
            """).fetchall()

        counts = {row[0]: row[2] for row in trace()}
        expected = re.fullmatch(r'(F\d+)(两|[0-9]+)条证据; (F\d+)待核验', answer)
        self.assertIsNotNone(expected)
        n = 2 if expected[2] == '两' else int(expected[2])
        self.assertEqual(counts, {expected[1]: n, expected[3]: 0})
        self.db.execute('INSERT INTO links SELECT * FROM links')
        self.db.execute("INSERT INTO links VALUES (?, 'dangling')", [empty])
        self.assertEqual(trace(), [(linked, None, 2, 0, 0), (empty, None, 0, 0, 0)])
        # A second finding can reuse evidence. Complete metadata does not make
        # two reports derived from the same source independent.
        self.db.execute("UPDATE finding SET version='v1' WHERE id=?", [linked])
        self.db.execute("UPDATE evidence SET source='record-1', observed=DATE '2026-12-01'")
        self.db.execute("INSERT INTO links VALUES (?, ?)", [empty, ids.split(',')[0]])
        self.assertEqual(trace(), [(linked, 'v1', 2, 1, 2), (empty, None, 1, 1, 0)])


if __name__ == '__main__':
    unittest.main()
