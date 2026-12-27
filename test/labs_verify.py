"""Replay Org lab fixtures and independent edge cases with Node, DuckDB and SQLite.

From the publisher checkout:
    python test/labs_verify.py ../lab-notes
Requires Python 3.10+, duckdb and Node 22.7+. Runs only fixed reference queries
and the trusted runtime's generated SELECTs, never SQL copied from notes.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import random
import re
import sqlite3
import string
import subprocess

import duckdb

ENGINE = Path(__file__).resolve().parents[1]
SEED = 20261225
UNITS = {"rank": "SQL-WIN-009", "join": "SQL-JOIN-002", "mean": "M03"}
RULES = {"rank": ("ASC", "DESC"), "join": ("LEFT", "INNER"), "mean": ("GT",)}
SCHEMA = {
    "scores": "id VARCHAR PRIMARY KEY,score INTEGER",
    "orders": "id VARCHAR PRIMARY KEY,k INTEGER,amount INTEGER",
    "tags": "id VARCHAR PRIMARY KEY,k INTEGER",
    "accounts": "id VARCHAR PRIMARY KEY,currency VARCHAR,balance INTEGER",
}
NODE_DRIVER = """
import {readFileSync} from 'node:fs';
import {compute} from './resources/labs/runtime.js';
import init from './resources/labs/sql-wasm-inline.js';
const {cases, schema} = JSON.parse(readFileSync(0, 'utf8'));
const db = new (await init()).Database();
const version = db.exec('SELECT sqlite_version()')[0].values[0][0];
for (const [table, fields] of Object.entries(schema))
    db.run('CREATE TABLE ' + table + '(' + fields + ')');
const results = cases.map(({kind,data,rule,name}) => {
    const before = JSON.stringify(data);
    const result = compute(kind,data,rule);
    if (JSON.stringify(data) !== before) throw Error(name + ': compute mutated input');
    for (const [table, fields] of Object.entries(schema)) {
        db.run('DELETE FROM ' + table);
        const params = fields.split(',').map(() => '?').join(',');
        for (const row of data[table] || [])
            db.run('INSERT INTO ' + table + ' VALUES (' + params + ')', row);
    }
    const stmt = db.prepare(result.sql);
    const columns = stmt.getColumnNames();
    const rows = [];
    while (stmt.step()) rows.push(stmt.get());
    stmt.free();
    return {...result, bundled: {rows, columns}};
});
db.close();
console.log(JSON.stringify({results, version}));
"""


def declarations(repo):
    sources = {}
    for file in sorted((repo / "notes").rglob("*.org")):
        for line in file.read_text(encoding="utf-8-sig").splitlines():
            match = re.fullmatch(r"#\+MUSEUM_LAB:\s*(.*)", line, re.I)
            if not match:
                continue
            lab = json.loads(match[1])
            if lab.get("v") == 2:
                continue
            kind = lab["kind"]
            if (lab["v"] != 1 or kind in sources or UNITS.get(kind) != lab["unit"]
                    or not lab["cases"]):
                raise AssertionError(f"Unexpected V1 declaration in {file}")
            sources[kind] = file.name
            for case in lab["cases"]:
                yield dict(case, kind=kind, origin="org", expected=case["expected"])
    if set(sources) != set(UNITS):
        raise AssertionError(f"Expected all three V1 labs under {repo}/notes, got {sources}")


def probes():
    fixtures = [
        ("rank", "interleaved-ties", dict(scores=[["D", 3], ["B", 9], ["E", 0], ["C", 3], ["A", 9]])),
        ("rank", "all-tied", dict(scores=[["Z", 0], ["A", 0], ["D", 0]])),
        ("rank", "singleton", dict(scores=[["S", 999999]])),
        ("join", "null-vs-null", dict(orders=[["A", None, 60]], tags=[["B", None]])),
        ("join", "no-match", dict(orders=[["A", 1, 0]], tags=[["X", 2]])),
        ("join", "many-to-many", dict(orders=[["B", 7, 21], ["A", 7, 3], ["C", 8, 11]],
                                      tags=[["Z", 7], ["X", 7], ["Y", 7]])),
        ("mean", "m03", dict(accounts=[["A", "USDT", 100], ["B", "USDT", 200], ["C", "USDC", 50]])),
        ("mean", "equal-and-single", dict(accounts=[["B", "USDC", 5], ["A", "USDC", 5], ["C", "USDT", 999999]])),
        ("mean", "fractional", dict(accounts=[["C", "USDC", 2], ["A", "USDC", 1], ["B", "USDC", 2]])),
        ("mean", "middle-equals-average", dict(accounts=[["A", "USDT", 0], ["B", "USDT", 1], ["C", "USDT", 2]])),
    ]
    for kind, name, data in fixtures:
        for rule in RULES[kind]:
            yield dict(kind=kind, name=name, data=data, rule=rule, origin="boundary")
    rng = random.Random(SEED)
    for i in range(48):
        ids = rng.sample(string.ascii_uppercase, rng.randint(1, 6))
        keys = [None, 1, 2, 3]
        tables = {
            "rank": dict(scores=[[x, rng.choice([0, 1, 1, 9, 10, 999999])] for x in ids]),
            "join": dict(orders=[[x, rng.choice(keys), rng.randrange(1000)] for x in ids],
                         tags=[[x, rng.choice(keys)] for x in rng.sample(string.ascii_uppercase, rng.randint(1, 6))]),
            "mean": dict(accounts=[[x, rng.choice(["USDC", "USDT"]), rng.randrange(100)] for x in ids]),
        }
        for kind, data in tables.items():
            for rule in RULES[kind]:
                yield dict(kind=kind, name=f"seed-{i}", data=data, rule=rule, origin="random")


def reference(kind, rule):
    if rule not in RULES[kind]:
        raise ValueError(rule)
    if kind == "rank":
        return f"""SELECT id, score, row_number() OVER (ORDER BY score {rule}, id),
                   rank() OVER w, dense_rank() OVER w FROM scores
                   WINDOW w AS (ORDER BY score {rule}) ORDER BY score {rule}, id"""
    if kind == "join":
        return f"""SELECT o.id, o.amount, t.id FROM orders o {rule} JOIN tags t
                   ON o.k=t.k ORDER BY o.id,t.id"""
    # Use aggregate + join instead of the runtime's group accumulation.
    return """SELECT a.id, a.currency, a.balance, g.av,
              CASE WHEN a.balance > g.av THEN 1 ELSE 0 END FROM accounts a
              JOIN (SELECT currency, AVG(balance) AS av FROM accounts GROUP BY currency) g
              USING (currency) ORDER BY a.id"""


def compare(got, wanted, label, kind):
    if len(got) != len(wanted):
        raise AssertionError(f"{label} row count {len(got)} vs {len(wanted)}")
    for i, (actual, expected) in enumerate(zip(got, wanted)):
        if len(actual) != len(expected):
            raise AssertionError(f"{label} wrong column count at row {i}")
        for j, (a, e) in enumerate(zip(actual, expected)):
            if kind == "mean" and j == 3 and type(a) in (float, int):
                ok = math.isclose(a, e, rel_tol=0, abs_tol=1e-9)
            else:
                ok = a == e and not isinstance(a, bool)
            if not ok:
                raise AssertionError(f"{label} row {i} column {j}: {a!r} vs {e!r}")


def run(repo):
    cases = [*declarations(repo), *probes()]
    replay = json.loads(subprocess.run(
        ["node", "--input-type=module", "-e", NODE_DRIVER], cwd=ENGINE,
        input=json.dumps(dict(cases=cases, schema=SCHEMA)).encode(), stdout=subprocess.PIPE, check=True, timeout=30
    ).stdout)
    db = duckdb.connect(":memory:", config={"enable_external_access": "false", "threads": "1"})
    sqlite = sqlite3.connect(":memory:")
    for name, fields in SCHEMA.items():
        for conn in [db, sqlite]:
            conn.execute(f"CREATE TABLE {name} ({fields})")
    for case, result in zip(cases, replay["results"], strict=True):
        kind, rule = case["kind"], case["rule"]
        label = f"{kind} {case['name']} {rule}"
        for name, rows in case["data"].items():
            fields = SCHEMA[name].split(",")
            for conn in [db, sqlite]:
                conn.execute(f"DELETE FROM {name}")
                if rows:
                    conn.executemany(f"INSERT INTO {name} VALUES ({','.join('?' for _ in fields)})", rows)
        expected = db.execute(reference(kind, rule)).fetchall()
        if case["origin"] == "org":
            compare(case["expected"], expected, label + " declaration", kind)
        compare(result["rows"], expected, label + " JS", kind)
        cursor = sqlite.execute(result["sql"])
        if not [col[0] for col in cursor.description] == result["columns"] == result["bundled"]["columns"]:
            raise AssertionError(f"{label} runtime columns differ from SQL")
        compare(cursor.fetchall(), expected, label + " SQLite", kind)
        compare(result["bundled"]["rows"], expected, label + " sql.js", kind)
    print(json.dumps(dict(passed=len(cases), seed=SEED, by_origin=Counter(c["origin"] for c in cases),
                          by_kind=Counter(c["kind"] for c in cases), duckdb=duckdb.__version__,
                          sqlite=sqlite3.sqlite_version, bundled_sqlite=replay["version"],
                          node=subprocess.check_output(["node", "-v"], text=True).strip())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path, help="Org notes repository root")
    run(parser.parse_args().repo)
