"""Independent DuckDB oracle for the three M07 teaching policies.

Run python test/simulation_oracle.py from the publisher checkout. Point
MUSEUM_ONTOLOGY_ORG at the article to include its literal transaction example.
"""
from itertools import product
import json
import os
from pathlib import Path
import subprocess
import sys

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import rule_lab

NODE = """
import fs from 'node:fs';
import {simulate} from './resources/labs/simulation.js';
import assert from 'node:assert/strict';
const {cases, root} = JSON.parse(fs.readFileSync(0, 'utf8'));
for (const [index, invalid] of [[1,0],[1,1.5],[1,1441],[5,0],[5,1.5],[5,481]]) {
  const args = structuredClone(cases[0]);
  args[index] = invalid;
  assert.throws(() => simulate(...args));
}
const results = cases.map(args => {
  const tree = structuredClone(root);
  tree.children[0].target = args[3];
  tree.children[1].target = args[4];
  const before = structuredClone(tree);
  const result = simulate(...args, tree);
  assert.deepEqual(tree, before);
  assert.deepEqual(result, simulate(...args));
  return result;
});
process.stdout.write(JSON.stringify(results));
"""

# Do not reuse any feature SQL, rules, or metrics from the implementation.
ORACLE = """
WITH events AS (
  SELECT t[1] AS scenario, t[2] AS stamp, t[3] AS delta
  FROM unnest(?::INTEGER[][]) AS u(t)
), windows AS (
  SELECT w[1] AS scenario, w[2] AS cutoff, w[3]::BOOLEAN AS label,
         w[4] AS duration, w[5] AS minimum, w[6] AS required_count
  FROM unnest(?::INTEGER[][]) AS u(w)
), stats AS (
  SELECT w.*, count(e.stamp) <> count(e.delta) OR w.cutoff < w.duration AS missing,
         coalesce(sum(e.delta) FILTER (e.delta > 0), 0) AS total,
         count(*) FILTER (e.delta > 0) AS n
  FROM windows w LEFT JOIN events e
   ON w.scenario = e.scenario AND e.stamp >= w.cutoff - w.duration AND e.stamp < w.cutoff
  GROUP BY w.scenario, w.cutoff, w.label, w.duration, w.minimum, w.required_count
), facts AS (
  SELECT *, IF(missing, NULL, total) AS amount, IF(missing, NULL, n) AS cnt
  FROM stats
)
SELECT scenario, cutoff, label, amount, cnt,
       amount >= minimum AND cnt >= required_count,
       amount >= minimum OR cnt >= required_count,
       amount >= minimum AND NOT(cnt >= required_count)
FROM facts ORDER BY scenario, cutoff
"""


def fixtures():
    rule = rule_lab.load("m07")
    rows = [[599, 10], [600, 20], [659, 30], [660, 40]]
    duration = 60
    if os.environ.get("MUSEUM_ONTOLOGY_ORG"):
        text = Path(os.environ["MUSEUM_ONTOLOGY_ORG"]).read_text(encoding="utf-8-sig")
        section = text.split("* M07 ", 1)[1].split("\n* ", 1)[0]
        window = rule_lab.bind_example(rule, section)["window"]
        rows = window["rows"]
        duration = window["end"] - window["start"]
    amount, count = (c["target"] for c in rule["root"]["children"])
    outcomes = rule["outcomes"]
    yield [rows, duration, outcomes, amount, count, 15]
    # Labels must affect evaluation only, never the prediction.
    yield [rows, duration, [[t, not v] for t, v in outcomes], amount, count, 15]
    for events, width, minimum, n in product(
        (rows, list(reversed(rows)), [[600, 500], [600, -1], [600, 0]],
         [[600, 25], [600, 25], [659, -100], [660, None]],
         [[600, None], [659, 50]], [[600, None], [601, None]],
         [[0, 50000], [1439, 50000]], [[600, -50000], [601, 0]]),
        (1, 59, 60, 61, 120), (1, 50, 51, 500), (1, 2, 3, 16)
    ):
        yield [events, width, outcomes, minimum, n, 17]
    # Before midnight, incomplete history, missing at cutoff, duplicate timestamps.
    edges = [[0, False], [1, True], [2, False], [61, True], [1439, False]]
    for width in (1, 2, 60, 120):
        yield [[[0, 1], [1, None], [1438, 30], [1438, 20]], width, edges, 50, 2, 1]
    # Deliberately cover a cohort where no outcome can be classified.
    yield [[[600, None]], 60, [[601, True], [660, False]], 50, 2, 30]


def verify(cases, results):
    events, windows = [], []
    for i, (rows, width, labels, amount, count, _) in enumerate(cases):
        events.extend([i, t, v] for t, v in rows)
        windows.extend([i, end, int(label), width, amount, count] for end, label in labels)
    with duckdb.connect(":memory:", config={"enable_external_access": False}) as db:
        expected = db.execute(ORACLE, [events, windows]).fetchall()
    offset = 0
    for i, (args, result) in enumerate(zip(cases, results, strict=True)):
        n = len(args[2])
        subset = expected[offset:offset+n]
        offset += n
        for row, sample in zip(subset, result["samples"], strict=True):
            j, end, label, amount, count, *hits = row
            if (j != i or sample["end"] != end or sample["label"] is not label
                    or sample["amount"] != amount or sample["count"] != count
                    or any(x is not y for x, y in zip(sample["hits"], hits, strict=True))):
                raise AssertionError((i, args, row, sample))
        for k, actual in zip(range(3), result["metrics"], strict=True):
            metrics = {name: 0 for name in ("tp", "fp", "fn", "tn", "unknown")}
            for row in subset:
                label, hit = row[2], row[5+k]
                name = "unknown" if hit is None else ("t" if label == hit else "f") + ("p" if hit else "n")
                metrics[name] += 1
            metrics["cost"] = (metrics["tp"] + metrics["fp"]) * args[-1]
            if any(actual[key] != value for key, value in metrics.items()):
                raise AssertionError((i, args, k, metrics, actual))
    print(f"PASS DuckDB {duckdb.__version__}: {len(cases)} scenarios, {offset} windows, "
          f"{3 * offset} decisions, {3 * len(cases)} confusion matrices and costs")


if __name__ == "__main__":
    cases = list(fixtures())
    output = subprocess.check_output(
        ["node", "--input-type=module", "-e", NODE],
        cwd=ROOT, input=json.dumps({"cases": cases, "root": rule_lab.load("m07")["root"]}).encode(), timeout=60)
    verify(cases, json.loads(output))
