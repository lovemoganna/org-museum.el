"""Cross-check Org fixtures and generated boundary grids against JS and DuckDB.

Run with python test/rule_sql_oracle.py. Only the trusted JS compiler generates
SQL, and the temporary DuckDB connection has external access disabled.
"""
from copy import deepcopy
from itertools import product
import json
from pathlib import Path
import subprocess
import sys

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import rule_lab

NODE = r"""
import fs from 'node:fs';
const source = fs.readFileSync('resources/labs/rule.js').toString('base64');
const {evaluate, ruleQuery} = await import('data:text/javascript;base64,' + source);
const batches = JSON.parse(fs.readFileSync(0, 'utf8'));
function flatten(n) {
  return [n, ...(n.children || []).flatMap(flatten)];
}
const answer = batches.map(({root, samples}) => {
  const traces = samples.map(s => {
    const copy = structuredClone(root);
    const nodes = flatten(copy);
    for (const n of nodes) if (!n.children) n.value = s[n.id];
    const trace = new Map();
    evaluate(copy, trace);
    return nodes.map(n => {
      if (!trace.has(n.id)) throw Error('Missing node ' + n.id);
      return trace.get(n.id);
    });
  });
  return {sql:ruleQuery(root, samples), traces};
});
process.stdout.write(JSON.stringify(answer));
"""

BOOL = {"unknown": None, "true": True, "false": False}


def walk(node):
    yield node
    for child in node.get("children", []):
        yield from walk(child)


def reference(node, facts):
    """Kleene's three values form an ordered lattice: false < unknown < true."""
    op = node["op"]
    if "children" in node:
        order = (False, None, True)
        ranks = [order.index(reference(c, facts)) for c in node["children"]]
        return order[{"AND": min(ranks), "OR": max(ranks), "NOT": 2-ranks[0]}[op]]
    if "requires" in node and facts[node["requires"]] is not True:
        return None
    x, y = facts[node["id"]], node["target"]
    if x is None:
        return None
    return {"=": x == y, ">": x > y, ">=": x >= y, "<=": x <= y}[op]


def fixtures(key, root):
    source = rule_lab.SOURCE.with_name(key + ".org").read_text(encoding="utf8")
    names = [line[8:].strip() for line in source.splitlines() if line.startswith("#+NAME: ")]
    columns, *rows = rule_lab.tables(source, names)["checks"]
    targets = {n["id"]: n["target"] for n in walk(root) if "target" in n}
    for row in rows:
        facts = {}
        for field, cell in zip(columns[:-1], row[:-1], strict=True):
            if cell in BOOL:
                facts[field] = BOOL[cell]
            elif cell.startswith(("T", "N")):
                facts[field] = targets[field] + int(cell[1:] or "0")
            else:
                facts[field] = int(cell)
        if reference(root, facts) is not BOOL[row[-1]]:
            raise AssertionError((key, facts, "unexpected Org result", row[-1]))
        yield facts


def grid(rule):
    domains = {}
    for n in walk(rule["root"]):
        if "children" in n:
            continue
        if n["kind"] == "bool":
            domains[n["id"]] = [False, None, True]
        else:
            t = n["target"]
            end = 16 if n["id"] == "count" else rule["maximum"]
            values = {x for x in (0, t-1, t, t+1, end) if 0 <= x <= end}
            domains[n["id"]] = [None, *sorted(values)]
    for row in product(*domains.values()):
        yield dict(zip(domains, row))


def main(key_filter=None):
    batches, labels = [], []
    catalog = rule_lab.registry()
    if key_filter and key_filter not in catalog:
        raise ValueError("未登记的规则")
    for key in catalog:
        if key_filter and key != key_filter:
            continue
        rule = rule_lab.load(key)
        org = list(fixtures(key, rule["root"]))
        # Include all-null batches to catch accidental reliance on type inference.
        for mode in ("source", "lower", "upper"):
            variant = deepcopy(rule)
            root = variant["root"]
            atoms = [n for n in walk(root) if "target" in n]
            if mode != "source":
                for n in atoms:
                    if n["kind"] == "int":
                        lo, hi = (1, 16) if n["id"] == "count" else (0, rule["maximum"])
                        n["target"] = lo if mode == "lower" else hi
            samples = list(grid(variant))
            if mode == "source":
                samples += org
                batches.append(dict(root=root, samples=[{n["id"]: None for n in atoms}]))
                labels.append((key, "null"))
            for pos in range(0, len(samples), 20):
                batches.append(dict(root=root, samples=samples[pos:pos+20]))
                labels.append((key, mode))
        print(f"{key}: {len(org)} Org checks")
    result = subprocess.run(["node", "--input-type=module", "-e", NODE], cwd=ROOT,
                            input=json.dumps(batches).encode(), capture_output=True, timeout=60)
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf8", "replace")[-1600:])
    facts_count = node_count = 0
    with duckdb.connect(":memory:", config={"enable_external_access": False}) as con:
        for label, batch, output in zip(labels, batches, json.loads(result.stdout), strict=True):
            sql = output["sql"]
            if len(sql) > 3000:
                raise AssertionError((label, "worker query limit", len(sql)))
            rows = con.execute(sql).fetchall()
            nodes = list(walk(batch["root"]))
            for i, (sample, trace, row) in enumerate(zip(batch["samples"], output["traces"], rows, strict=True), 1):
                if row[0] != i:
                    raise AssertionError((label, "sample order", i, row[0]))
                for n, js, db in zip(nodes, trace, row[1:], strict=True):
                    expected = reference(n, sample)
                    if js is not expected or db is not expected:
                        raise AssertionError((label, sample, n["id"], expected, js, db, sql))
                    node_count += 1
                facts_count += 1
    print(f"PASS DuckDB {duckdb.__version__}: {len(batches)} queries, {facts_count} rows, {node_count} node judgments")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) == 2 else None)
