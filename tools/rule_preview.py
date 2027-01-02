"""Author-side preview. Input is a validated, bound rule from the Org pipeline."""
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
_NODE = r"""
import fs from 'node:fs';
const source = fs.readFileSync('resources/labs/rule.js').toString('base64');
const {evaluate, ruleQuery, ruleCases, windowFacts, nearestDeposit, snapshot} =
  await import('data:text/javascript;base64,' + source);
const {root, window:w, sequence:s, timeline:t} = JSON.parse(fs.readFileSync(0,'utf8'));
const flatten = n => [n,...(n.children || []).flatMap(flatten)];
const nodes = flatten(root);
const leaves = nodes.filter(n => !n.children);
// Match the initial selection made by the web controls.
let facts;
if (w) facts = windowFacts(w.rows,w.start,w.end);
if (s) {
  const {account,currency,deposit,withdrawals} = s;
  facts = nearestDeposit([{account,currency,time:deposit,id:'D1'}],
                         {account,currency,time:withdrawals[0]});
}
if (t) facts = snapshot(Object.values(t.cases)[0],t.observe,'原始记录');
if (facts) for (const n of leaves) n.value = facts[n.id];
const cases = ruleCases(root);
const sql = ruleQuery(root,cases.map(c => c.values));
for (const c of cases) {
  for (const n of leaves) n.value = c.values[n.id];
  const trace = new Map();
  evaluate(root,trace);
  c.trace = nodes.map(n => {
    if (![true,false,null].includes(trace.get(n.id))) throw Error('缺失节点 ' + n.id);
    return trace.get(n.id);
  });
}
process.stdout.write(JSON.stringify({cases,sql}));
"""


def explain(n):
    op = n["op"]
    if "children" not in n:
        target = n["target"]
        value = ("是" if target else "否") if isinstance(target, bool) else f'{target} {n["unit"]}'
        return n["name"] + {"=": "为", ">": "超过", ">=": "至少为", "<=": "不超过"}[op] + value
    children = [explain(c) for c in n["children"]]
    if op == "NOT":
        return "不满足（" + children[0] + "）"
    return "（" + {"AND": "，且", "OR": "，或"}[op].join(children) + "）"


def preview(rule):
    import duckdb
    import rule_lab
    lisp, plantuml, _ = rule_lab.views(rule)
    rule_lab.artwork(rule["key"], plantuml)
    result = subprocess.run(["node", "--input-type=module", "-e", _NODE], cwd=ROOT,
                            input=json.dumps(rule).encode(), capture_output=True, timeout=20)
    if result.returncode:
        raise ValueError("无法生成核验查询 " + result.stderr.decode("utf8", "replace")[:240])
    payload = json.loads(result.stdout)
    cases, sql = payload["cases"], payload["sql"]
    if len(sql) > 3000:
        raise ValueError("查询超出网页核验长度")
    with duckdb.connect(":memory:", config={"enable_external_access": False}) as con:
        rows = con.execute(sql).fetchall()
    lines = []
    for index, (case, row) in enumerate(zip(cases, rows, strict=True), 1):
        if row[0] != index or any(a is not b for a, b in zip(case["trace"], row[1:], strict=True)):
            raise ValueError(f"第 {index} 组规则树与 DuckDB 节点结果不一致")
        lines.append(f'{index}. {case["label"]} → ' + {True: "命中", False: "未命中", None: "未知"}[row[1]])
    count = sum(len(case["trace"]) for case in cases)
    return "\n".join([
        rule["title"] + " · 模拟教学", " · ".join(rule["scope"]),
        "命中条件为" + explain(rule["root"]) + "。",
        "缺失条件按未知处理，已有确定条件时按三值逻辑判断。",
        f"\n规则树与 DuckDB 一致 · {len(rows)} 组 · {count} 次节点核对",
        "首行为默认样本，其余为特征级对照。", *lines,
        "\nLisp", lisp, "\nPlantUML", plantuml, "\nDuckDB SQL", sql])
