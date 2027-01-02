"""Independent raw-feature assertions in the production DuckDB-Wasm worker."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from audit_sql import execute_samples

NODE = r"""
import fs from 'node:fs';
const src = fs.readFileSync('resources/labs/feature-sql.js').toString('base64');
const {featureQuery} = await import('data:text/javascript;base64,' + src);
const samples = JSON.parse(fs.readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(samples.map(([key,data])=>{
  try { return featureQuery(key,data) } catch { return null }
})));
"""


def event(time, account='A', currency='USDT'):
    return dict(time=time, account=account, currency=currency)


def main():
    samples = []

    def window(rows, start=600, end=660):
        return dict(rows=rows, start=start, end=end)

    def sequence(deposits, withdrawals):
        return dict(deposits=deposits, withdrawals=[event(t) for t in withdrawals])

    def history(day, policy):
        return dict(day=day, policy=policy,
                    cases=dict(A=[[1, '开启']], B=[[1, '开启'], [2, '结案'], [9, '假设重开']]))

    samples.extend([
        ('m07', window([[599, None], [600, 20], [659, 30], [660, None]]), [[50, 2]]),
        ('m07', window([[600, -1], [600, 0], [600, 4], [600, 5]]), [[9, 2]]),
        ('m07', window([[601, None], [650, 10]]), [[None, None]]),
        ('m07', window([]), [[0, 0]]),
        ('m07', window([[0,None]], 0, 1440), [[None, None]]),
        ('m07', window([[0,1],[1439,3]], 0, 1440), [[4, 2]]),
        ('m07', window([[599, 5], [660, 4]]), [[0, 0]]),
        ('m07', window([[600, 50000]] * 16), [[800000, 16]]),
        ('m08', sequence([event(600), event(600), event(611,'B'), event(612,'A','USDC')],
                         [600, 630, 631, None]), [[False,None], [True,30], [True,31], [None,None]]),
        ('m08', sequence([event(600), event(None)], [600,601]), [[None,None], [True,None]]),
        ('m08', sequence([event(600), event(610)], [610,611]), [[True,10], [True,1]]),
        ('m08', sequence([event(None, None), event(None,'A',None)], [600]), [[False,None]]),
        ('m08', sequence([], [600]), [[False,None]]),
        ('m08', sequence([event(None)], [None]), [[None,None]]),
        ('m11', history(10,'原始记录'), [[True,9], [False,None]]),
        ('m11', history(10,'起点未定'), [[True,9], [True,None]]),
        ('m11', history(10,'从重开算'), [[True,9], [True,1]]),
        ('m11', history(10,'从首次开启算'), [[True,9], [True,9]]),
        ('m11', history(8,'从重开算'), [[True,7], [False,None]]),
        ('m11', history(1,'从重开算'), [[True,0], [True,0]]),
    ])
    invalid = [
        ('m07', window([[600, "1); SELECT 1"]])),
        ('m07', window([[600, 5]], 600, 600)),
        ('m07', window([[600, 5, 1]])),
        ('m07', window([[600, 5]] * 17)),
        ('m08', sequence([event(1, "A' OR TRUE")], [3])),
        ('m08', sequence([event(-1)], [60])),
        ('m11', history(1, "未登记")),
        ('m11', dict(day=1, policy="原始记录", cases=dict(A=[[1,'开启'],[1,'结案']]))),
    ]
    payload = [(k, d) for k,d,_ in samples]+invalid
    sql = json.loads(subprocess.check_output(
        ["node", "--input-type=module", "-e", NODE], cwd=ROOT, input=json.dumps(payload).encode()))
    assert sql[len(samples):] == [None]*len(invalid)
    queries = sql[:len(samples)]
    assert all(q and len(q) < 3000 for q in queries)
    results = execute_samples([dict(sql=q) for q in queries], ROOT / "resources/labs", capture=True)
    for (key,data,expected), row in zip(samples,results,strict=True):
        actual = row.get("tables", [{}])[0].get("rows")
        assert json.dumps(actual) == json.dumps(expected), (key,data,expected,row)
    print(f'PASS {len(samples)} browser DuckDB feature queries and {len(invalid)} rejected inputs')


if __name__ == '__main__':
    main()
