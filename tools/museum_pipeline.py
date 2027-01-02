"""Org Museum source validation, isolated builds and source-only Git sync.

Standard library only. No input note code is ever executed.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import posixpath
from pathlib import Path
import re
import shutil
import subprocess
import sys
import difflib
import tempfile
import time
import urllib.request
from contextlib import contextmanager
from collections import Counter
from urllib.parse import unquote, urlsplit
from html.parser import HTMLParser

KINDS = {"programming", "knowledge", "reading", "ideas"}
ID = re.compile(r"[a-z0-9][a-z0-9-]{7,79}\Z")
SECRETS = [
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-(?:proj-)?[A-Za-z0-9_-]{20,}|AKIA[A-Z0-9]{16})\b"),
    re.compile(r"(?im)^\s*(?:export\s+)?(?:[A-Z_]*API_KEY|[A-Z_]*TOKEN|PASSWORD|SECRET)\s*[=:]\s*[\"']?(?!\[|<|\$|YOUR_|your_|example|REDACTED)[A-Za-z0-9_+/-]{12,}"),
    re.compile(r"(?i)https?://[^\s/]+:[^\s/@]+@"),
    re.compile(r"(?i)\b[A-Z]:[\\/](?:Users|Documents and Settings)[\\/]|file:///|\\\\[A-Za-z0-9_.-]+\\"),
]
ASSET_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf", ".csv", ".json", ".txt", ".sql", ".py", ".sh",
                    ".mp3", ".wav", ".ogg", ".m4a", ".mp4", ".webm"}

class Invalid(ValueError):
    pass

def git(root: Path, *args: str, binary=False):
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True)
    if result.returncode:
        # Never include arbitrary content or credentials from Git diagnostics.
        error = result.stderr.decode("utf-8", "replace").lower()
        if any(x in error for x in ("authentication", "permission denied", "403", "401")):
            raise Invalid("authentication: GitHub access must be restored")
        if any(x in error for x in ("could not resolve", "unable to access", "connection", "timed out")):
            raise Invalid("network: source changes remain pending")
        if any(x in error for x in ("non-fast-forward", "fetch first", "cannot lock ref", "incorrect old value provided")):
            raise Invalid("retry: remote changed; source changes remain pending")
        raise Invalid("git: operation failed; source changes remain preserved")
    return result.stdout if binary else result.stdout.decode("utf-8").strip()

def privacy(text: str, label: str):
    for pattern in SECRETS:
        if pattern.search(text):
            raise Invalid(f"privacy: {label} contains a credential or private location (content withheld)")

def within(root: Path, relative: str) -> Path:
    if "\\" in relative or "\x00" in relative or ":" in relative:
        raise Invalid("path: unsupported path")
    parts = Path(relative).parts
    if Path(relative).is_absolute() or ".." in parts:
        raise Invalid("path: path escapes source root")
    path = root / relative
    if any(p.is_symlink() for p in (path, *path.parents)) or not path.resolve().is_relative_to(root.resolve()):
        raise Invalid("path: symbolic links and outside paths are unsupported")
    return path

LABS = {
    "rank": ("SQL-WIN-009", ("ASC", "DESC"), {"scores": "in"}),
    "join": ("SQL-JOIN-002", ("LEFT", "INNER"), {"orders": "ikn", "tags": "ik"}),
    "mean": ("M03", ("GT",), {"accounts": "icn"}),
}


def lab_require(ok):
    if not ok:
        raise Invalid("org: invalid lab schema, placement or expected result")


def unique_fields(pairs):
    obj = dict(pairs)
    lab_require(len(obj) == len(pairs))
    return obj


def lab_expected(kind, data, rule):
    # Independent publication check. No SQL or expressions from the source.
    rows = []
    if kind == "rank":
        sign = 1 if rule == "ASC" else -1
        scores = sorted(data["scores"], key=lambda r: (sign * r[1], r[0]))
        for index, (key, score) in enumerate(scores):
            ahead = [v for _, v in scores if sign * v < sign * score]
            rows.append([key, score, index + 1, len(ahead) + 1, len(set(ahead)) + 1])
    elif kind == "join":
        for key, k, amount in sorted(data["orders"]):
            tags = [t for t, v in sorted(data["tags"]) if k is not None and v == k]
            for tag in tags or ([None] if rule == "LEFT" else []):
                rows.append([key, amount, tag])
    else:
        for key, currency, balance in sorted(data["accounts"]):
            group = [v for _, c, v in data["accounts"] if c == currency]
            avg = sum(group) / len(group)
            rows.append([key, currency, balance, avg, int(balance > avg)])
    return rows


def table_result(kind, values):
    numbers = sorted((v for v in values if v is not None), reverse=True)
    if kind == "ranking":
        distinct = sorted(set(numbers), reverse=True)
        return [None if x is None else
                [numbers.index(x) + values[:i].count(x) + 1,
                 numbers.index(x) + 1, distinct.index(x) + 1]
                for i, x in enumerate(values)]
    if kind == "summary":
        return [len(numbers), sum(numbers) if numbers else None,
                min(numbers, default=None), max(numbers, default=None)]
    return [sum(numbers), len(numbers)]


def relational_result(kind, data):
    if kind == "condition":
        return [None if v is None else v >= data["threshold"] for v in data["values"]]
    if kind == "group":
        groups = {}
        for key, value in data["rows"]:
            values = groups.setdefault(key, [])
            if value is not None:
                values.append(value)
        return [[key, len(values), sum(values) if values else None]
                for key, values in groups.items()]
    result = []
    for i, (key, amount) in enumerate(data["rows"], 1):
        hits = [j for j, (other, _) in enumerate(data["right"], 1)
                if key is not None and key == other]
        result.extend([i, j, amount] for j in hits or [None])
    return result


def validate_general(lab):
    """Return the full runtime payload, expanding only redundant decision fields."""
    if "counter" in lab:
        base = validate_general({k:v for k,v in lab.items() if k != "counter"})
        alt = lab["counter"]
        lab_require(base["kind"] == "decision" and type(alt) is dict and
                    {"facts","answer","evidence"} <= alt.keys() <=
                    {"facts","answer","condition","evidence","expected"})
        changed = {**base["data"], **{k:v for k,v in alt.items() if k != "expected"}}
        # Never inherit the first answer. Validate the counter independently.
        second = {k:v for k,v in base.items() if k != "expected"}
        second["data"] = changed
        if "expected" in alt:
            second["expected"] = alt["expected"]
        checked = validate_general(second)
        lab_require(set(changed["facts"]) != set(base["data"]["facts"]) and
                    all(changed[k] != base["data"][k] for k in ("answer","evidence")))
        return {**base, "counter": {**alt, "condition": changed["condition"],
                                   "expected": checked["expected"]}}
    if lab.get("kind") == "decision" and "expected" not in lab:
        # Keep explicit null invalid. Only omission allows label derivation.
        lab_require(lab.keys() == {"v", "kind", "unit", "question", "data"})
    else:
        lab_require(lab.keys() == {"v", "kind", "unit", "question", "data", "expected"})
    data = lab["data"]
    lab_require(type(data) is dict and type(lab["unit"]) is str
                and re.fullmatch("[A-Za-z][A-Za-z0-9-]{0,63}", lab["unit"]))

    expected = general_result(lab)
    if "expected" not in lab:
        return {**lab, "expected": expected}
    lab_require(json.dumps(expected) == json.dumps(lab["expected"]))
    return lab


def general_result(lab):
    """Compute from validated inputs without accepting a supplied expectation."""
    kind, data = lab["kind"], lab["data"]

    def label(value):
        lab_require(type(value) is str and value.strip() and value == " ".join(value.split()) and len(value) <= 100
                    and value.isprintable() and not re.search(r"[<>]", value))
        return value

    def items(key, low, high, size=None):
        rows = data.get(key)
        lab_require(type(rows) is list and low <= len(rows) <= high)
        if size:
            lab_require(all(type(row) is list and len(row) == size for row in rows))
        return rows

    def quantity(value, low=0):
        lab_require(type(value) is int and low <= value <= 100)
        return value

    label(lab["question"])
    if kind == "variable":
        lab_require(data.keys() == {"terms", "threshold"})
        terms = items("terms", 2, 8, 3)
        lab_require(len({label(row[0]) for row in terms}) == len(terms))
        total = sum(quantity(v) * quantity(w, 1) for _, v, w in terms)
        weight = sum(row[2] for row in terms)
        expected = [total, weight, total >= weight * quantity(data["threshold"])]
    elif kind == "shared":
        lab_require(data.keys() == {"links"})
        devices = {}
        for account, device in items("links", 2, 16, 2):
            for value in (account, device):
                lab_require(re.fullmatch(r"[A-Z][A-Z0-9]{0,15}", label(value)))
            devices.setdefault(account, set()).add(device)
        accounts = sorted(devices)
        expected = [[a,b] for i,a in enumerate(accounts) for b in accounts[i+1:]
                    if devices[a] & devices[b]]
    elif kind in ("group", "matching", "condition"):
        def number(x):
            return type(x) is int and abs(x) <= 1000000

        if kind == "condition":
            lab_require(data.keys() == {"values", "threshold"} and number(data["threshold"]))
            lab_require(all(x is None or number(x) for x in items("values", 1, 16)))
        else:
            lab_require(data.keys() == ({"rows", "right"} if kind == "matching" else {"rows"}))
            for side in data:
                for key, value in items(side, 1, 16, 2):
                    lab_require(key is None or len(label(key)) <= 32)
                    if side == "right":
                        lab_require(len(label(value)) <= 32)
                    else:
                        lab_require(value is None or number(value))
        expected = relational_result(kind, data)
    elif kind in ("average", "summary", "ranking"):
        lab_require(data.keys() == {"values"})
        values = [x for x in items("values", 2, 16) if x is not None]
        lab_require(all(type(x) is int and abs(x) <= 1000000 for x in values))
        expected = table_result(kind, data["values"])
    elif kind == "balance":
        lab_require(data.keys() == {"opening","closing","entries"})
        def amount(x):
            lab_require(type(x) is int and abs(x) <= 1000000)
            return x
        total = amount(data["opening"])
        for name, signed, included in items("entries", 1, 12, 3):
            label(name)
            amount(signed)
            lab_require(type(included) is bool)
            if included:
                total += signed
        expected = [total, total - amount(data["closing"])]
    elif kind == "relation":
        lab_require(data.keys() == {"nodes", "edges", "unique"} and type(data["unique"]) is bool)
        counts = Counter()
        for key, name, detail in items("nodes", 2, 12, 3):
            lab_require(re.fullmatch("[A-Z]", label(key)) and key not in counts)
            label(name)
            label(detail)
            counts[key] = 0
        for src, action, dst in items("edges", 1, 16, 3):
            lab_require(label(src) in counts and label(dst) in counts)
            label(action)
            counts[src] += 1
        expected = [sum(n > 0 for n in counts.values()),
                    sum(n > 1 for n in counts.values()) if data["unique"] else 0]
    elif kind == "process":
        lab_require(data.keys() == {"steps"})
        steps = items("steps", 2, 12, 2)
        for name, ok in steps:
            label(name)
            lab_require(type(ok) is bool)
        done = next((i for i, (_, ok) in enumerate(steps) if not ok), len(steps))
        expected = [done, done == len(steps)]
    elif kind == "decision":
        lab_require(data.keys() == {"facts", "options", "answer", "evidence", "condition"})
        for fact in items("facts", 1, 8):
            label(fact)
        options = items("options", 2, 6)
        lab_require(len({label(x) for x in options}) == len(options))
        label(data["evidence"])
        label(data["condition"])
        lab_require(quantity(data["answer"]) < len(options))
        expected = options[data["answer"]]
    else:
        raise Invalid("org: unsupported lab kind")
    return expected


def compact_decision(lab):
    """Drop only redundant labels after checking the author's explicit answers."""
    full = parse_lab(json.dumps(lab, ensure_ascii=False, allow_nan=False))
    lab_require(full["kind"] == "decision")
    short = {k: v for k, v in full.items() if k != "expected"}
    if "counter" in full:
        alt = {k: v for k, v in full["counter"].items() if k != "expected"}
        if alt["condition"] == full["data"]["condition"]:
            del alt["condition"]
        short["counter"] = alt
    return short


def lab_anchor(lab):
    return lab["unit"].lower() if lab["v"] == 1 else lab["unit"]


def parse_lab(value):
    lab_require(len(value) <= 16384)
    try:
        lab = json.loads(value, object_pairs_hook=unique_fields)
    except (ValueError, RecursionError) as error:
        raise Invalid("org: malformed lab JSON") from error
    if type(lab) is dict and type(lab.get("v")) is int and lab["v"] == 2:
        return validate_general(lab)
    lab_require(type(lab) is dict and lab.keys() == {"v", "kind", "unit", "cases"})
    kind = lab["kind"]
    lab_require(type(lab["v"]) is int and lab["v"] == 1 and type(kind) is str and kind in LABS)
    unit, rules, tables = LABS[kind]
    lab_require(lab["unit"] == unit and type(lab["cases"]) is list and 1 <= len(lab["cases"]) <= 8)
    names = set()
    for case in lab["cases"]:
        lab_require(type(case) is dict and case.keys() == {"name", "data", "rule", "expected"})
        name, data = case["name"], case["data"]
        lab_require(type(name) is str and re.fullmatch(r"[\w -]{1,32}", name) and name not in names)
        names.add(name)
        lab_require(case["rule"] in rules and type(data) is dict and data.keys() == tables.keys())
        for table, schema in tables.items():
            records = data[table]
            lab_require(type(records) is list and 1 <= len(records) <= 12)
            ids = set()
            for row in records:
                lab_require(type(row) is list and len(row) == len(schema))
                for field, item in zip(schema, row):
                    if field == "i":
                        lab_require(type(item) is str and re.fullmatch("[A-Z]", item) and item not in ids)
                        ids.add(item)
                    elif field == "c":
                        lab_require(item in ("USDC", "USDT"))
                    elif field == "k":
                        lab_require(item is None or (type(item) is int and 1 <= item <= 999999))
                    else:
                        lab_require(type(item) is int and 0 <= item <= 999999)
        expected = case["expected"]
        lab_require(expected == lab_expected(kind, data, case["rule"]))
        lab_require(all(type(cell) is not bool for row in expected for cell in row))
    return lab


SQL_EXTENSIONS = tuple(f"extensions/v1.4.3/wasm_mvp/{name}.duckdb_extension.wasm"
                       for name in ("parquet", "excel", "json", "icu"))
SQL_RUNTIME = (*SQL_EXTENSIONS, "formatter.js", "formatter.LICENSE", "sql.js", "worker.js", "duckdb.js", "duckdb-mvp.wasm", "duckdb-eh.wasm", "duckdb.LICENSE")


def audited_duckdb_patterns(relative, text):
    # Emscripten's strptime patterns for digits and A.M./P.M. resemble UNC paths.
    # Account only for the reviewed literals in the exact pinned browser bundle.
    if (relative == "resources/labs/duckdb.js" and
            hashlib.sha256(text.encode("utf8")).hexdigest() ==
            "94c4733ff27951c646d9e5f9fc20b57521d97637747e2d6fbd5b5ec6349b75c6"):
        return (" ".join([chr(92) * 2 + token + chr(92)
                          for token in ["d"] * 14 + [".M", ".m"] * 4]))
    return ""


DATASETS = {
    "employees": ("demo_employees", "demo_salary_history", "demo_events", "demo_dirty", "demo_nested"),
    "accounts": ("account", "transactions"),
    "fiat": ("users", "fiat_transactions", "crypto_transactions", "exchange_rates"),
    "students": ("students", "classes"),
    "customers": ("customers",),
    "orders": ("order_stage_history",),
}
TABLE_GROUP = {table: group for group, tables in DATASETS.items() for table in tables}
SAMPLE_SCHEMA = {
    "nested_values": "id INTEGER,history VARCHAR,bonus INTEGER",
    "demo_employees": "id INTEGER,name VARCHAR,dept VARCHAR,salary INTEGER,hire_date DATE,checkin_at TIMESTAMP,bonus_rate DOUBLE",
    "demo_salary_history": "id INTEGER,pay_month DATE,salary INTEGER",
    "demo_events": "event_id INTEGER,id INTEGER,event_at TIMESTAMP,change_amount INTEGER",
    "demo_dirty": "id INTEGER,raw_name VARCHAR,dept VARCHAR,raw_salary VARCHAR,raw_checkin VARCHAR,email VARCHAR,employee_code VARCHAR",
    "account": "account_id VARCHAR,currency VARCHAR,balance INTEGER",
    "transactions": "transaction_id VARCHAR,account_id VARCHAR,transaction_time DATE,amount DOUBLE",
    "crypto_transactions": "crypto_order_id VARCHAR,uid VARCHAR,asset VARCHAR,amount DOUBLE",
    "exchange_rates": "asset VARCHAR,currency VARCHAR,rate DOUBLE",
    "users": "uid BIGINT,user_name VARCHAR",
    "fiat_transactions": "fiat_order_id VARCHAR,uid VARCHAR,amount DOUBLE,status VARCHAR",
    "students": "id INTEGER,name VARCHAR,class_id INTEGER,score INTEGER",
    "classes": "id INTEGER,name VARCHAR",
    "customers": "customer_id INTEGER,name VARCHAR,city VARCHAR,status VARCHAR,signup_date VARCHAR",
    "order_stage_history": "order_id VARCHAR,interpreted_stage VARCHAR,evidence_id VARCHAR,rule_version VARCHAR,valid_from TIMESTAMP,valid_to TIMESTAMP,recorded_at TIMESTAMP"
}


def sample_database(engine):
    from datetime import date, datetime
    source = (engine / "resources/labs/datasets.org").read_text("utf8")
    groups = {key: {} for key in DATASETS}
    seen = set()
    for name, body in re.findall(r"(?mi)^#\+name: (\w+)\n((?:\|.*\|\n?)+)", source):
        if name not in SAMPLE_SCHEMA or name in seen:
            raise Invalid("Unexpected sample table " + name)
        seen.add(name)
        schema = SAMPLE_SCHEMA[name]
        fields, types = zip(*(field.split() for field in schema.split(",")))
        lines = [line[1:-1].split("|") for line in body.splitlines() if not line.startswith("|-")]
        if tuple(v.strip() for v in lines[0]) != fields or not 2 <= len(lines) <= 101:
            raise Invalid("Invalid sample schema or row count for " + name)
        rows = []
        try:
            for line in lines[1:]:
                row = [json.loads(v) for v in line]
                for value, kind in zip(row, types, strict=True):
                    if value is None:
                        continue
                    if kind in ("INTEGER", "BIGINT", "DOUBLE"):
                        if type(value) not in (int, float) or not abs(value) < 2**31 or (kind != "DOUBLE" and type(value) is not int):
                            raise ValueError
                    elif not isinstance(value, str) or len(value) > 128:
                        raise ValueError
                    elif kind == "DATE":
                        date.fromisoformat(value)
                    elif kind == "TIMESTAMP":
                        datetime.fromisoformat(value)
                rows.append(row)
        except ValueError as exc:
            raise Invalid("Invalid sample data for " + name) from exc
        groups["employees" if name == "nested_values" else TABLE_GROUP[name]][name] = [schema, rows]
    if seen != set(SAMPLE_SCHEMA):
        raise Invalid("Missing sample tables")
    return json.dumps(groups, ensure_ascii=False, allow_nan=False).encode()


def sql_dataset(sql):
    # Conservative inference only. Never turn user SQL into a resource path.
    core = re.sub(r"'(?:''|[^'])*'|--[^\n]*|/\*.*?\*/", " ", sql, flags=re.S).strip().lower()
    if ";" in core.rstrip(";"):
        parts = [part.strip() for part in core.split(";") if part.strip()]
        if any(not re.match(r"(select|with|values|pivot|unpivot|create|insert|begin|rollback|commit|alter|truncate|drop|merge|describe|update|delete)\b", part)
               or re.match(r"(?:delete\s+from|update)\s+(?!demo_|t\b|tt\b|tmp_)\w+", part)
               for part in parts):
            return None
        groups = {sql_dataset(part) for part in parts}
        groups.discard(None)
        return next(iter(groups)) if len(groups) == 1 else None
    if not re.match(r"(select|with|pivot|unpivot|create\s+(?:temp\s+)?(?:table|view)|insert\s+into)\b", core):
        return None
    local = set(re.findall(r"(?:\bwith|,)\s*(\w+)\s*(?:\([^()]*\)\s*)?as\s*\(", core))
    groups = set()
    for main, name in re.findall(r"\b(?:from|join|pivot|unpivot)\s+(main\s*\.\s*)?(\w+)\b(?!\s*[.(])", core):
        if not main and name in local:
            continue
        if name in TABLE_GROUP:
            groups.add(TABLE_GROUP[name])
    return next(iter(groups)) if len(groups) == 1 else None


def rule_lab_module():
    # Also support test runners importing this script by file path.
    import importlib.util
    spec = importlib.util.spec_from_file_location("rule_lab", Path(__file__).with_name("rule_lab.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def inject_rule(candidate, record, assets, engine, rule, original=None):
    page = candidate / record["href"]
    doc = page.read_text("utf-8")
    key = rule["key"]
    marker = rf"<p>\s*MuseumRuleSlotV1{key}\s*</p>"
    if len(re.findall(marker, doc)) != 1 or "</head>" not in doc:
        raise Invalid("org: 规则引用须独立成段 " + record["path"])
    files = ["rule.js", "rule.css"]
    if any(rule.get(k) for k in ("window", "sequence", "timeline")):
        files.append("feature-sql.js")
    if rule.get("outcomes"):
        files.append("simulation.js")
    for name in files:
        shutil.copyfile(engine / "resources/labs" / name, assets / name)
    prefix = Path(os.path.relpath(assets, page.parent)).as_posix()
    head = (f'<link rel="stylesheet" href="{prefix}/rule.css">\n'
            f'<script type="module" src="{prefix}/rule.js"></script>\n')
    if f'id="lab-{key}"' in doc:
        raise Invalid(f"org: lab-{key} 已被占用")
    source_lines = original or ["#+MUSEUM_RULE: " + key]
    doc = doc.replace(f'<span class="museum-org-line">MuseumRuleSlotV1{key}</span>',
                      "\n".join(f'<span class="museum-org-line">{html.escape(line)}</span>'
                                for line in source_lines))
    doc = re.sub(marker, lambda _: rule_lab_module().render(rule), doc)
    page.write_bytes(doc.replace("</head>", ("" if head in doc else head) + "</head>", 1).encode("utf-8"))


def inject_labs(root, engine, candidate, records):
    # Plain SQL blocks can run even on sites without declared lessons.
    # These files are served locally, never linked or fetched on page load.
    assets = candidate / "resources/labs"
    assets.mkdir(parents=True, exist_ok=True)
    (assets / "datasets.json").write_bytes(sample_database(engine))
    for name in SQL_RUNTIME:
        (assets / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(engine / "resources/labs" / name, assets / name)
    installed = set()
    for record in records:
        if record["status"] != "published":
            continue
        article = (root / record["path"]).read_text(encoding="utf-8-sig")
        meta = metadata(article)
        for start, rule in meta.get("_rules", []):
            stop = meta.get("_inline", {}).get(start)
            original = article.splitlines()[start:stop+1] if stop is not None else None
            inject_rule(candidate, record, assets, engine, rule, original)
        labs = meta.get("_labs", [])
        if not labs:
            continue
        versions = {lab["v"] for lab in labs}
        for version in versions - installed:
            files = (("ui.js", "runtime.js")
                     if version == 1 else ("general.js", "general.css", "mount.js"))
            for name in ("labs.css", *files):
                shutil.copyfile(engine / "resources/labs" / name, assets / name)
            installed.add(version)
        page = candidate / record["href"]
        doc = page.read_text(encoding="utf-8")
        prefix = Path(os.path.relpath(assets, page.parent)).as_posix()
        head = f'<link rel="stylesheet" href="{prefix}/labs.css">\n'
        if 1 in versions:
            head += f'<script type="module" src="{prefix}/ui.js"></script>\n'
        if 2 in versions:
            head += (f'<link rel="stylesheet" href="{prefix}/general.css">\n'
                     f'<script type="module" src="{prefix}/mount.js"></script>\n')
        lab_require('<body class="' in doc and '</head>' in doc)
        doc = doc.replace('<body class="', '<body class="museum-labs-page ', 1)
        doc = doc.replace('</head>', head + '</head>', 1)
        for lab in labs:
            anchor = lab_anchor(lab)
            lab_require(f'id="lab-{anchor}"' not in doc)
            table = anchor in meta.get("_tables", {})
            if table:
                matches = list(re.finditer(fr'<table\b[^>]*\bclass="[^"]*\b{anchor}\b[^"]*"[^>]*>', doc))
                if len(matches) != 1:
                    raise Invalid(f"org: cannot locate declared table {anchor} in {record['path']}")
                end = doc.index('</table>', matches[0].end()) + len('</table>')
                wrapper = re.match(r'\s*</section>', doc[end:])
                pos = end + (wrapper.end() if wrapper else 0)
            else:
                headings = list(re.finditer(fr'<h[2-6] id="{anchor}">', doc))
                lab_require(len(headings) == 1)
                start = headings[0].end()
                end = re.search(r'</p>\s*</div>\s*</div>', doc[start:])
                lab_require(end and not re.search(r'<h[1-6]\b', doc[start:start + end.start()]))
                pos = start + end.start() + len('</p>')
            payload = html.escape(json.dumps(lab, ensure_ascii=False, allow_nan=False), quote=True)
            hint = '启用脚本可修改输入并运行 SQL。' if lab['v'] == 1 else '启用脚本可操作本节实验。'
            if table and lab["kind"] == "group":
                hint = html.escape("；".join(
                    f"{key or 'NULL'}：非空 {count}，合计 {total if count else 'NULL'}，"
                    f"均值 {str(total) + ' ÷ ' + str(count) if count else 'NULL'}"
                    for key, count, total in lab["expected"]))
            elif table and lab["kind"] == "matching":
                amounts = [amount for _, _, amount in lab["expected"] if amount is not None]
                hint = (f"LEFT JOIN 输出 {len(lab['expected'])} 行，金额合计 "
                        f"{sum(amounts) if amounts else 'NULL'}。NULL 键不匹配。")
            elif table and lab["kind"] == "condition":
                results = ["未知" if x is None else "满足" if x else "不满足" for x in lab["expected"]]
                hint = f"按 ≥ {lab['data']['threshold']} 逐行判断：" + "，".join(results)
            elif table and lab["kind"] == "summary":
                hint = " · ".join(f"{label} {v if v is not None else 'NULL'}"
                                  for label, v in zip(("非空行数","合计","最小值","最大值"),lab["expected"]))
            elif table and lab["kind"] == "ranking":
                results = ["—" if row is None else "/".join(map(str, row)) for row in lab["expected"]]
                hint = "降序，按原行展示序号/排名/密集排名（NULL 不参与）：" + "，".join(results)
            elif table:
                total, count = lab["expected"]
                formula = f"{total} ÷ {count}" if count else "NULL"
                if count:
                    value = f"{total/count:.2f}".rstrip("0").rstrip(".")
                    formula += (" = " if total * 100 % count == 0 else " ≈ ") + value
                hint = f'平均值为 {formula}。NULL 不计入分母，0 计入。'
            if lab["kind"] == "decision":
                hint = html.escape(lab["expected"] + "。" + lab["data"]["evidence"] + lab["data"]["condition"])
                hint = "<details><summary>查看参考判断</summary>" + hint + "</details>"
                if "counter" in lab:
                    def scenario(label, data):
                        facts = "".join("<li>" + html.escape(f) + "</li>" for f in data["facts"])
                        answer = html.escape(data["expected"] + "。" + data["evidence"] + data["condition"])
                        return f"<p>{label}</p><ul>{facts}</ul><details><summary>查看参考判断</summary>{answer}</details>"
                    hint = html.escape(lab["question"]) + scenario("情境一", dict(lab["data"], expected=lab["expected"])) + scenario("情境二", lab["counter"])
            block = (f' \n<section id="lab-{anchor}" data-museum-lab="{payload}">'
                     f'{hint}</section>')
            doc = doc[:pos] + block + doc[pos:]
        page.write_text(doc, encoding="utf-8")


def install_practice(source, engine, candidate, records):
    pages, catalog = [], []
    for record in records:
        if record["status"] != "published":
            continue
        href = record["href"]
        pages.append(href)
        org = (source / record["path"]).read_text("utf-8-sig")
        for lab in metadata(org).get("_labs", []):
            catalog.append(dict(href=href + "#lab-" + lab_anchor(lab), title=record["title"], lab=lab))
    if not catalog:
        return
    assets = candidate / "resources"
    for name in ("practice.js", "labs/library.js", "labs/library.css"):
        shutil.copyfile(engine / "resources" / name, assets / name)
    (assets / "labs/catalog.json").write_text(json.dumps(catalog, ensure_ascii=False), "utf-8")
    for href in pages:
        page = candidate / href
        src = posixpath.relpath("resources/practice.js", posixpath.dirname(href))
        tag = f'<script type="module" src="{src}"></script>\n'
        page.write_text(page.read_text("utf-8").replace("</head>", tag + "</head>", 1), "utf-8")


def interactive_table(lines, index, value, unit):
    """Only literal Org table cells. No Babel evaluation or inferred formulas."""
    def fail(reason):
        raise Invalid(f"第 {index+1} 行 MUSEUM_INTERACTIVE：{reason}")
    def read_table(start, minimum):
        rows = []
        end = start
        while end < len(lines) and lines[end].strip().startswith("|"):
            line = lines[end].strip()
            end += 1
            if re.fullmatch(r"\|[-+]+\|", line):
                continue
            if not line.endswith("|"):
                fail("表格每行需要以 | 结尾")
            rows.append([cell.strip() for cell in line[1:-1].split("|")])
        if not minimum + 1 <= len(rows) <= 17:
            fail(f"请紧接含表头和 {minimum}–16 行数据的 Org 表格")
        fields, *data = rows
        if any(len(row) != len(fields) for row in data):
            fail("表格列数不一致")
        return fields, data, end

    def literal(cell, n):
        if cell.upper() == "NULL":
            return None
        if re.fullmatch(r"[+-]?[0-9]{1,7}", cell) and abs(int(cell)) <= 1000000:
            return int(cell)
        fail(f"数据第 {n} 行须为 ±1000000 内整数或 NULL")

    def pairs(fields, rows, right=False):
        if (len(fields) != 2 or len(set(fields)) != 2 or
                any(not name or len(name) > 48 or name != " ".join(name.split())
                    or not name.isprintable() or re.search("[<>]", name) for name in fields)):
            fail("需要两列，首列是键，表头不得重复")
        result = []
        for n, (key, cell) in enumerate(rows, 1):
            for text in ([key, cell] if right else [key]):
                if (not text or len(text) > 32 or text != " ".join(text.split())
                        or not text.isprintable() or re.search("[<>]", text)):
                    fail(f"第 {n} 行键或标签需为 1–32 个普通字符")
            result.append([None if key.upper() == "NULL" else key, cell if right else literal(cell,n)])
        return result

    operation, *target = value.split(maxsplit=1)
    kind = {"average":"average", "summary":"summary", "rank":"ranking",
            "group":"group", "join":"matching", "condition":"condition"}.get(operation.lower())
    if not kind:
        fail("仅支持 average、summary、rank、group、join、condition")
    fields, data, end = read_table(index+1, 1 if kind in ("group","matching","condition") else 2)
    if kind in ("group","matching"):
        if target:
            fail("按表格前后两列读取，无需额外参数")
        model = {"rows": pairs(fields, data)}
        marker = index
        question = "调整分组或数值，观察各组的计数、合计和均值。"
        if kind == "matching":
            if end == len(lines) or lines[end].strip():
                fail("左表后空一行，再填写右表（键、标签）")
            while end < len(lines) and not lines[end].strip():
                end += 1
            marker = end - 1
            names, rows, _ = read_table(end, 1)
            model["right"] = pairs(names, rows, True)
            question = "同一个键匹配多行时，金额为什么会重复累计？"
        return validate_general(dict(v=2, kind=kind, unit=unit, question=question, data=model,
                                     expected=relational_result(kind,model))), marker
    if kind == "condition":
        if not target:
            fail("请指定整数阈值，例如 condition 60 成绩")
        raw, *target = target[0].split(maxsplit=1)
        if not re.fullmatch(r"[+-]?[0-9]{1,7}", raw) or abs(int(raw)) > 1000000:
            fail("阈值须为 ±1000000 内的整数")
        threshold = int(raw)
    if target:
        if fields.count(target[0]) != 1:
            fail("找不到唯一的指定列，请核对表头")
        column = fields.index(target[0])
    elif len(fields) == 1:
        column = 0
    else:
        fail("多列表格请指定列名，如 average 余额")
    name = fields[column]
    if not name or len(name) > 48 or re.fullmatch(r"[+-]?\d+|NULL", name, re.I):
        fail("请提供文字表头")
    values = [literal(row[column], n) for n,row in enumerate(data,1)]
    if kind == "condition":
        model = dict(values=values, threshold=threshold)
        return validate_general(dict(v=2, kind=kind, unit=unit, data=model,
            question=f"「{name}」恰好等于阈值时，判断会怎样改变？",
            expected=relational_result(kind, model))), index
    question = {"average":"改变「{}」的值，平均值和分母会怎样变化？",
                "summary":"把「{}」中的一个值换成 NULL，哪些统计量会改变？",
                "ranking":"让两行「{}」相同，下一名会跳号吗？"}[kind]
    return validate_general(dict(v=2, kind=kind, unit=unit,
        question=question.format(name), data=dict(values=values), expected=table_result(kind, values))), index


def metadata(text: str):
    headers = {}
    anchor = drawer = None
    custom_lines = {}
    blocks = []
    lines = text.splitlines()
    section = []
    inline = None
    for index, line in enumerate(lines):
        begin = re.match(r"\s*#\+begin_(\w+)\b", line, re.I)
        end = re.match(r"\s*#\+end_(\w+)\b", line, re.I)
        if begin:
            if blocks and blocks[-1] in {"src", "example", "export"}:
                continue
            if begin[1].lower() == "export" and re.search(r"\shtml\b", line, re.I):
                raise Invalid("org: raw active HTML is unsupported")
            if begin[1].lower() == "src" and re.search(r"\s:museum\s+interactive\b", line, re.I):
                if (blocks or drawer == "properties" or
                        not re.fullmatch(r"#\+begin_src\s+lisp\s+:museum\s+interactive(?:\s+:eval\s+never)?\s*", line, re.I)):
                    raise Invalid(f"第 {index+1} 行：仅支持正文 #+begin_src lisp :museum interactive")
                if headers.get("WIKI_ID") == MODEL_INDEX:
                    raise Invalid(f"第 {index+1} 行：已审模型库请保留 #+MUSEUM_RULE 引用")
                inline = index
            blocks.append(begin[1].lower())
            continue
        if end:
            if blocks and end[1].lower() == blocks[-1]:
                blocks.pop()
                if inline is not None:
                    if ((inline and lines[inline-1].strip()) or
                            (index+1 < len(lines) and lines[index+1].strip()) or
                            not re.fullmatch(r"#\+end_src\s*", line, re.I)):
                        raise Invalid(f"第 {inline+1} 行：请独立成块，前后保留空行")
                    try:
                        module = rule_lab_module()
                        rule = module.inline_rule("\n".join(lines[inline+1:index]))
                        rules = headers.setdefault("_rules", [])
                        if any(other["key"] == rule["key"] for _, other in rules):
                            raise Invalid("本文已引用此规则")
                        rules.append((inline, module.bind_example(rule, "\n".join(section))))
                        headers.setdefault("_inline", {})[inline] = index
                    except ValueError as exc:
                        raise Invalid(f"第 {inline+1} 行：{exc}") from exc
                    inline = None
            elif not blocks or blocks[-1] not in {"src", "example"}:
                raise Invalid("org: mismatched block end")
            continue
        if blocks:
            continue
        # Org pipe tables have one physical line per row. Permit only the
        # attribute-free break snippet that ox-html already renders natively;
        # remove it for validation, never rewrite the stored note or code.
        if re.match(r"^\*+[ \t]", line):
            if headers.get("WIKI_ID") == MODEL_INDEX:
                headers.setdefault("_model_headings", []).append(index)
            section.clear()
            anchor, drawer = None, "heading"
        elif drawer == "heading":
            drawer = "properties" if line.strip().upper() == ":PROPERTIES:" else None
        elif drawer == "properties":
            if line.strip().upper() == ":END:":
                drawer = None
            else:
                custom = re.fullmatch(r"\s*:CUSTOM_ID:\s*(\S+)\s*", line, re.I)
                if custom:
                    anchor = custom[1]
                    custom_lines.setdefault(anchor, []).append(index + 1)
                elif not re.match(r"\s*:[\w-]+:", line):
                    anchor = drawer = None
        section.append(line)
        active_line = line
        if re.fullmatch(r"[ \t]*\|.*\|[ \t]*", line):
            active_line = re.sub(r"@@html:<br(?: ?/)?>@@", "", line)
        if re.search(r"@@html:|<script\b", active_line, re.I):
            raise Invalid("org: raw active HTML is unsupported")
        keyword = re.match(r"\s*#\+([\w_]+):\s*(.*)$", line, re.I)
        if keyword:
            key, value = keyword[1].upper(), keyword[2].strip()
            if key in {"INCLUDE", "SETUPFILE", "BIND", "HTML_HEAD", "HTML_HEAD_EXTRA", "MACRO"}:
                raise Invalid(f"org: active export directive {key} is unsupported")
            if key in headers and key in {"TITLE", "WIKI_ID", "CATEGORY", "DATE", "FILETAGS", "SOURCE", "INGEST_ID"}:
                raise Invalid(f"org: duplicate {key}")
            if key == "MUSEUM_RULE":
                if ((index and lines[index-1].strip()) or
                        (index+1 < len(lines) and lines[index+1].strip())):
                    raise Invalid(f"第 {index+1} 行：请在规则引用前后保留空行")
                rules = headers.setdefault("_rules", [])
                if any(rule["key"] == value for _, rule in rules) or drawer == "properties":
                    raise Invalid("org: 规则重复或位于属性抽屉")
                try:
                    module = rule_lab_module()
                    rule = module.load(value)
                    rules.append((index, module.bind_example(rule, "\n".join(section))))
                except ValueError as exc:
                    raise Invalid(f"第 {index+1} 行：{exc}") from exc
                continue
            if key == "MUSEUM_INTERACTIVE":
                if not value or drawer == "properties":
                    raise Invalid(f"第 {index+1} 行：请在表格正上方填写 #+MUSEUM_INTERACTIVE: average")
                tables = headers.setdefault("_tables", {})
                operation = value.split()[0].lower()
                prefix = f"table-{operation}-"
                unit = prefix + str(1 + sum(k.startswith(prefix) for k in tables))
                labs = headers.setdefault("_labs", [])
                if any(lab_anchor(x) == unit for x in labs):
                    raise Invalid(f"第 {index+1} 行：表格实验 ID 重复")
                lab, marker = interactive_table(lines, index, value, unit)
                labs.append(lab)
                tables[unit] = marker
                continue
            if key == "MUSEUM_LAB":
                try:
                    lab = parse_lab(value)
                except (ValueError, TypeError, KeyError, IndexError) as exc:
                    raise Invalid(f"第 {index+1} 行：请核对实验数据和预期结果 ({exc})") from exc
                labs = headers.setdefault("_labs", [])
                if drawer is not None or anchor != lab_anchor(lab):
                    raise Invalid(f"第 {index+1} 行：实验与标题 CUSTOM_ID 不匹配，请检查属性抽屉位置")
                if any(lab_anchor(l) == anchor for l in labs):
                    raise Invalid(f"第 {index+1} 行：实验 ID 重复")
                labs.append(lab)
                continue
            headers[key] = value
    if blocks:
        raise Invalid("org: unterminated block")
    for lab in headers.get("_labs", []):
        locations = custom_lines.get(lab_anchor(lab), [])
        if len(locations) > 1:
            raise Invalid(f"第 {locations[1]} 行：实验 CUSTOM_ID 与第 {locations[0]} 行重复")
    return headers

def prose(text):
    return re.sub(r"(?ims)^\s*#\+begin_(src|example)\b[^\n]*\n.*?^\s*#\+end_\1\s*$", "", text)

# Fixed scope of test/ontology_audit.py. A stamp records inputs, not proof of a
# successful run. The publication job independently runs the actual tests.
MODEL_INDEX = "9c6e12b4-5a87-4d03-bf21-76a8e0c439d2"
MODEL_IDS = tuple(f"M{i:02}" for i in range(1, 15))


def model_reviews(text, meta):
    """Bind each reviewed section to its own Org text and resolved rule inputs."""
    if meta.get("WIKI_ID") != MODEL_INDEX:
        return []
    lines = text.splitlines()
    rules = dict(meta.get("_rules", []))
    boundaries = [i for i in meta.get("_model_headings", []) if lines[i].startswith("* ")]
    reviews = {}
    for start, stop in zip(boundaries, boundaries[1:] + [len(lines)]):
        heading = re.match(r"^\* (M\d+)\s", lines[start])
        if not heading or heading[1] not in MODEL_IDS:
            continue
        key = heading[1]
        prefix = f"第 {start+1} 行：{key} "
        if key in reviews:
            raise Invalid(prefix + "重复")
        if lines[start+1:start+3] != [":PROPERTIES:", ":CUSTOM_ID: " + key.lower()]:
            raise Invalid(prefix + "请核对 CUSTOM_ID 和属性抽屉")
        slot = start + 3
        stamps = [i for i in range(start, stop) if lines[i].strip().upper().startswith(":MUSEUM_REVIEW:")]
        if stamps and stamps != [slot]:
            raise Invalid(prefix + "核验记录重复或位置错误")
        end = slot + bool(stamps)
        if end >= stop or lines[end] != ":END:":
            raise Invalid(prefix + "请核对属性抽屉")
        status = [i for i in range(end+1, stop) if lines[i].startswith("- 状态：")]
        if len(status) != 1 or not lines[status[0]].startswith("- 状态：已验证"):
            raise Invalid(prefix + "缺少唯一的已验证状态，请复核")
        # Keep the model grammar flat. Examples in code blocks must not stand
        # in for the actual sample, answer, or status.
        body = [s.rstrip() for s in lines[end+1:stop] if s.strip()]
        if any(re.match(r"\s*#\+begin_|^\*+\s", s, re.I) for s in body):
            raise Invalid(prefix + "模型字段需使用普通正文")
        for label in ("拿这组数据测试", "应得到", "按什么规则计算"):
            if sum(s.startswith("- " + label + "：") for s in body) != 1:
                raise Invalid(prefix + label + "缺失或重复")
        deps = [rules[i] for i in range(end+1, stop) if i in rules]
        payload = [MODEL_INDEX, key, lines[start].rstrip(), body, deps]
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()
        stamp = ":MUSEUM_REVIEW: v1-" + hashlib.sha256(raw).hexdigest()
        reviews[key] = dict(model=key, line=status[0]+1, slot=slot,
                            old=lines[slot] if stamps else None, stamp=stamp)
    missing = [key for key in MODEL_IDS if key not in reviews]
    if missing:
        raise Invalid("模型库缺少 " + "、".join(missing))
    return [item for item in reviews.values() if item["old"] != item["stamp"]]


# Fixed published series. Removing a stamp or a whole case must not silence review.
SQL_SERIES = {
    "8a84eb3c-c50b-454d-97e7-608b62581a12": ("A", 18),
    "e6cb4a2d-2f8a-4fbc-9c10-4a7435161ed2": ("B", 18),
    "7df67520-fcac-4c02-8be1-4bbca571652f": ("C", 13),
    "9ec22c71-9a75-4dbe-a2a9-f11330a75c32": ("D", 10),
    "4bca6f89-9652-4c12-82ae-c064e9773e55": ("E", 16),
    "d53fb753-4e53-4bd9-9618-4bdaaf5ff423": ("F", 15),
    "b6aef194-ec34-4a88-a571-e516cf7c1a62": ("G", 14),
    "25d17348-5017-48c7-b48c-3af6e165f441": ("H", 12),
    "f2d24e3f-2135-4ae2-bf12-a1e6330135e7": ("I", 10),
}

SQL_STAMP = "# MUSEUM_SQL_REVIEW: "


def sql_dependencies(sql, group):
    """Mirror worker.js file inputs, which bypass normal dataset inference."""
    groups = {group} if group else set()
    for path in re.findall(r"(?i)'fixtures/([^']+)'", sql):
        groups.add("fiat" if path.startswith("users.") else "employees")
    if re.search(r"(?i)\bcopy\s*\(\s*select\b[^;]*\bfrom\s+demo_", sql):
        groups.add("employees")
    return sorted(groups)


def sql_cases(text, meta):
    """Parse the flat, numbered practical chapters only. No Babel evaluation."""
    wiki = meta.get("WIKI_ID")
    if wiki not in SQL_SERIES:
        return []
    prefix, count = SQL_SERIES[wiki]
    if re.search(r"(?im)^[ \t]*(?:#\+property:\s*header-args|:header-args:|#\+headers?:)", text):
        raise Invalid("SQL 专题暂不支持继承参数，请在 SQL 块首行声明网页参数")
    required = {f"{prefix}{i:02}" for i in range(1, count + 1)}
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith("* ")] + [len(lines)]
    fixtures = json.loads(sample_database(Path(__file__).resolve().parents[1]))
    out = []
    for start, end in zip(starts, starts[1:]):
        key = lines[start][2:].split(" ", 1)[0]
        if not re.fullmatch(r"[A-I]\d\d", key):
            continue
        where = f"第 {start+1} 行 {key}"
        if key not in required:
            raise Invalid(where + " 编号重复或不属于本章")
        required.remove(key)
        body = lines[start+1:end]
        stamps = [i for i, line in enumerate(body) if line.startswith("# MUSEUM_SQL_REVIEW:")]
        if stamps and stamps != [0]:
            raise Invalid(where + " 复核记录应仅在标题下一行出现一次")
        begin = [i for i, line in enumerate(body) if re.match(r"(?i)^\s*#\+begin_src\b", line)]
        stop = [i for i, line in enumerate(body) if re.fullmatch(r"(?i)\s*#\+end_src\s*", line)]
        if len(begin) != 1 or len(stop) != 1 or begin[0]+1 >= stop[0]:
            raise Invalid(where + " 需要一个完整的 SQL 块")
        a, b = begin[0], stop[0]
        if not re.match(r"(?i)^\s*#\+begin_src\s+(sql|duckdb)\b", body[a]):
            raise Invalid(where + " 需要 SQL 源块")
        expected = "\n".join(body[b+1:]).strip()
        if not re.match(r"^(第一条查询)?预期", expected):
            raise Invalid(where + " 请保留块后的预期说明")
        sql = "\n".join(body[a+1:b])
        dataset = re.search(r"(?i)\s:dataset\s+(\S+)", body[a])
        group = dataset[1] if dataset else sql_dataset(sql)
        payload = [wiki, key, body[a:b+1], expected, group, fixtures.get(group)]
        dependencies = sql_dependencies(sql, group)
        payload.extend([name, fixtures.get(name)] for name in dependencies if name != group)
        stamp = SQL_STAMP + "v1-" + hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        out.append(dict(key=key, sql=sql, groups=dependencies, line=start+1, source=start+a+2, end=end, expected=expected,
                        stamp=stamp, replace=bool(stamps), pending=not stamps or body[0] != stamp))
    if required:
        raise Invalid("缺少 SQL 案例 " + "、".join(sorted(required)))
    return out


def check_sql_reviews(text, meta):
    pending = [c for c in sql_cases(text, meta) if c["pending"]]
    if pending:
        raise Invalid(f"第 {pending[0]['line']} 行 SQL 待复核 " +
                      "、".join(c["key"] for c in pending) + "，请运行 M-x org-museum-sql-review")


def check_model_reviews(text, meta):
    pending = model_reviews(text, meta)
    if pending:
        names = "、".join(item["model"] for item in pending)
        raise Invalid(f"第 {pending[0]['line']} 行：{names} 待复核，请运行 M-x org-museum-model-review")


def validate(root: Path, *, local_files=None):
    root = root.resolve()
    records, seen = [], set()
    notes = root / "notes"
    if not notes.exists():
        return records
    if local_files is not None:
        if not local_files or any(not p.startswith(("notes/", "note-assets/")) for p in local_files):
            raise Invalid("check: expected managed files")
        selected = [within(root, p) for p in local_files]
        if any(not p.is_file() for p in selected):
            raise Invalid("check: missing file")
    for path in sorted(notes.rglob("*") if local_files is None else
                       (p for p in selected if p.is_relative_to(notes))):
        relative = path.relative_to(root).as_posix()
        within(root, relative)
        if not path.is_file():
            continue
        if path.suffix != ".org":
            raise Invalid(f"path: unsupported source file {relative}")
        parts = path.relative_to(notes).parts
        if len(parts) != 3 or parts[0] not in KINDS or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", parts[1]):
            raise Invalid(f"path: expected notes/<kind>/<topic>/<id>.org: {relative}")
        text = path.read_text(encoding="utf-8-sig")
        privacy(text, relative)
        meta = metadata(text)
        check_model_reviews(text, meta)
        check_sql_reviews(text, meta)
        for key in ("TITLE", "WIKI_ID", "CATEGORY", "DATE", "FILETAGS", "SOURCE", "INGEST_ID"):
            if not meta.get(key):
                raise Invalid(f"org: missing {key} in {relative}")
        note_id = meta["WIKI_ID"]
        if not ID.fullmatch(note_id) or note_id != path.stem or note_id in seen:
            raise Invalid("org: note ID must be unique and match the filename")
        seen.add(note_id)
        if not ID.fullmatch(meta["INGEST_ID"]):
            raise Invalid("org: invalid stable ingestion ID")
        import datetime
        try:
            datetime.date.fromisoformat(meta["DATE"])
        except ValueError as error:
            raise Invalid("org: DATE must be an ISO calendar date") from error
        raw_status = meta.get("WIKI_STATUS", "published").strip().lower()
        status = "published" if raw_status == "publish" else raw_status
        if status not in {"published", "draft"}:
            raise Invalid("org: unsupported publication status")
        for target in re.findall(r"\[\[file:([^]\n]+)\]", prose(text)):
            target = unquote(target.split("::", 1)[0])
            destination = (path.parent / target).resolve()
            if not destination.is_relative_to(root) or not destination.is_file() or destination.is_symlink():
                raise Invalid(f"link: unresolved or outside file link in {relative}")
            if not (destination.is_relative_to(notes) or destination.is_relative_to(root / "note-assets")):
                raise Invalid("link: file links must resolve to notes or note-assets")
        records.append({"id": note_id, "ingestId": meta["INGEST_ID"], "path": relative,
                        "title": meta["TITLE"], "status": status,
                        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                        "href": "pages/collected/" + path.relative_to(notes).with_suffix(".html").as_posix()})
    # Cross-note references and global uniqueness require the publication snapshot.
    if local_files is None:
        known_ids = seen | {p["id"] for p in legacy_records(root)}
    for record in records if local_files is None else ():
        text = prose((root / record["path"]).read_text(encoding="utf-8-sig"))
        for target in re.findall(r"\[\[wiki:([^]\n]+)\]", text):
            if target.split("#", 1)[0] not in known_ids:
                raise Invalid(f"link: unresolved wiki link in {record['path']}")
    for path in sorted((root / "note-assets").rglob("*") if local_files is None else
                       (p for p in selected if p.is_relative_to(root / "note-assets"))):
        within(root, path.relative_to(root).as_posix())
        if path.is_file():
            if path.suffix.lower() not in ASSET_EXTENSIONS or path.stat().st_size > 20 * 1024 * 1024:
                raise Invalid("asset: unsupported format or attachment larger than 20 MiB")
            if path.suffix.lower() in {".csv", ".json", ".txt", ".sql", ".py", ".sh"}:
                privacy(path.read_text(encoding="utf-8"), "attachment")
    return records

def legacy_records(root: Path):
    source = root / "resources/org-museum-related-data.js"
    if not source.exists():
        return []
    text = source.read_text(encoding="utf-8")
    payload = json.JSONDecoder().raw_decode(text[text.index("=") + 1:].lstrip())[0]
    result = []
    for page in payload.get("pages", []):
        href = page["href"]
        if href.startswith("pages/collected/"):
            continue
        if not href.startswith("pages/") or not within(root, href).is_file():
            raise Invalid("legacy: catalog references a missing or invalid page")
        # Keep the safe placeholder at its URL, out of public discovery.
        with within(root, href).open("rb") as source_page:
            if b'org-museum-privacy-placeholder' in source_page.read(1024):
                continue
        result.append({k: page.get(k) for k in ("id", "title", "category", "tags", "description", "modifiedDate", "linksTo", "href")})
    return result

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.ids = [], set()
    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if attributes.get("id"):
            self.ids.add(attributes["id"])
        for key in ("href", "src", "poster"):
            if attributes.get(key):
                self.links.append(attributes[key])

def check_site(output: Path, new_records: list):
    parsed = {}
    # Preserved pages can have pre-existing broken links. Check regenerated pages
    # and shared entrypoints, without claiming to repair historical content.
    files = [output / r["href"] for r in new_records if r["status"] == "published"]
    files += [output / x for x in ("index.html", "graph.html", "timeline.html", "related.html")]
    for path in files:
        if not path.is_file():
            raise Invalid("build: a required page is missing")
        text = path.read_text(encoding="utf-8")
        privacy(text, "generated HTML")
        parser = Links()
        parser.feed(text)
        for link in parser.links:
            url = urlsplit(link)
            if url.scheme or url.netloc or not url.path:
                continue
            destination = (path.parent / unquote(url.path)).resolve()
            if not destination.is_relative_to(output.resolve()) or not destination.is_file():
                raise Invalid(f"build: unresolved link from {path.relative_to(output)}")
            if url.fragment and destination.suffix == ".html":
                if destination not in parsed:
                    target = Links()
                    target.feed(destination.read_text(encoding="utf-8"))
                    parsed[destination] = target.ids
                if unquote(url.fragment) not in parsed[destination]:
                    raise Invalid(f"build: unresolved fragment from {path.relative_to(output)}")

# Only touch literal SQL in the exporter's code wrapper. Never parse or rewrite
# nested markup, displayed Org source, RESULTS blocks or other languages.
SQL_BLOCK = re.compile(
    r'(<pre class="src src-(?:sql|duckdb)"[^>]*>)'
    r'(<code class="language-(?:sql|duckdb)">)([^<]*)(</code></pre>)', re.I)


def sql_context(source, archived):
    """Explain explicit opt-outs and known non-standalone archived SQL forms."""
    sql = re.sub(r"--[^\n]*", "", source).strip().lower()
    if re.match(r"attach\b", sql):
        return "本地 DuckDB · 需挂载数据库"
    if re.match(r"install\s+excel\b", sql):
        return "本地安装示例 · 网页按需加载 Excel"
    if re.match(r"set\s+threads\b", sql):
        return "本地 DuckDB · 需修改线程配置"
    if archived:
        if re.match(r"set\s+http_proxy\b", sql):
            return "外部数据源 · 需代理和联网权限"
        if re.match(r"drop\s+table\s+if\s+exists\s+order_items\b", sql):
            return "本地练习 1/2 · 在空白测试库重建表"
        if re.match(r"insert\s+into\s+customers\b", sql):
            return "本地练习 2/2 · 在上一步的库中插入数据"
        if re.match(r"cast\s*\(", sql):
            return "条件片段 · 放入 JOIN 的 ON 子句"
        if re.match(r"values\b", sql) and re.search(r"\bas\s+trades\s*\([^)]*\)\s*select\s+\*\s*;?$", sql):
            return "语法拆解 · 完整查询见上文"
        if re.search(r"\bdescribe\s*<\s*table\s*>", sql):
            return "分析模板 · 先替换表名和字段"
    return ""


def format_sql_batch(queries, engine: Path, timeout=90):
    """Use the same pinned, token-preserving formatter for publishing and preview."""
    proc = subprocess.run(
        ["node", str(engine / "tools/format_sql.mjs")],
        input=json.dumps(list(queries)).encode(), capture_output=True, timeout=timeout)
    if proc.returncode:
        raise Invalid("SQL formatter failed to start or finish")
    result = json.loads(proc.stdout)
    if not isinstance(result, list) or len(result) != len(queries) or not all(isinstance(q, str) for q in result):
        raise Invalid("SQL formatter returned an invalid batch")
    return dict(zip(queries, result))


def window_panel(queries, events):
    """Recognize only the taught frames. Never infer members from result totals."""
    if len(queries) != 2:
        raise Invalid("需要一组窗口查询")
    common = r"selectevent_id,event_at,change_amount,sum\(change_amount\)over\(orderbyevent_at"
    end = r"precedingandcurrentrow\)as{}fromdemo_eventswhereid=1orderbyevent_at,event_id;?"
    frames = [r",event_idrowsbetween2", r"rangebetweeninterval'1hour'"]
    for sql, frame, alias in zip(queries, frames, ("last_three_sum", "last_hour_sum")):
        text = re.sub(r"(?m)^[ \t]*--[^\n]*", "", sql).strip().lower()
        if not re.fullmatch(common + frame + end.format(alias), re.sub(r"\s+", "", text)):
            raise Invalid("窗口对照需要相邻的最近三笔和一小时查询，请核对原始 SQL")
    rows = [r for r in events if r[1] == 1]
    if (len(rows) < 3 or any(type(r[0]) is not int or type(r[3]) is not int or
                            not isinstance(r[2], str) or not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", r[2])
                            for r in rows) or len({r[0] for r in rows}) != len(rows)
            or len({r[2][:10] for r in rows}) != 1):
        raise Invalid("窗口对照需要同日流水、唯一编号和完整的时间与金额")
    rows.sort(key=lambda r: (r[2], r[0]))
    payload = json.dumps(dict(sql=queries, rows=rows), ensure_ascii=False, allow_nan=False)
    return '<div data-window-pair="' + html.escape(payload) + '"></div>'


def verify_window_events(root, events):
    """Read only literal VALUES from the shared lesson, never execute setup SQL."""
    notes = list((root / "notes/programming/duckdb-practice-data").glob("*.org"))
    if len(notes) != 1:
        raise Invalid("未找到唯一的 DuckDB 共享初始化笔记")
    source = notes[0].read_text(encoding="utf-8-sig")
    views = re.findall(r"CREATE OR REPLACE TEMP VIEW demo_events AS\s+SELECT \* FROM \(VALUES\s+(.*?)\)\s*t\(event_id, id, event_at, change_amount\);", source, re.S | re.I)
    if len(views) != 1:
        raise Invalid("共享流水格式变化，请核对数据")
    rows = []
    for line in views[0].strip().splitlines():
        match = re.fullmatch(r"\s*\((\d+),\s*(\d+),\s*TIMESTAMP '([^']+)',\s*(-?\d+)\),?\s*", line)
        if not match:
            raise Invalid("共享流水必须是逐行字面量")
        rows.append([int(match[1]), int(match[2]), match[3], int(match[4])])
    if rows != events:
        raise Invalid("共享初始化流水与网页样例不一致")


def install_windows(doc, engine, prefix, root=None):
    if 'data-museum-window="compare"' not in doc:
        return doc
    events = json.loads(sample_database(engine))["employees"]["demo_events"][1]
    if root is not None:
        verify_window_events(root, events)
    previous = None
    inserts = []
    for block in SQL_BLOCK.finditer(doc):
        if 'data-museum-window="compare"' in block[1]:
            pair = [previous, block]
            if any(not b or 'data-museum-dataset="employees"' not in b[1] or
                   'data-museum-run="no"' in b[1] or 'data-museum-expect-error' in b[1] for b in pair):
                raise Invalid("窗口对照需要两条可运行的 employees 查询")
            panel = window_panel([html.unescape(b[3]) for b in pair], events)
            close = re.match(r"\s*</div>", doc[block.end():])
            inserts.append((block.end() + (close.end() if close else 0), panel))
        previous = block
    if not inserts:
        raise Invalid("未定位到窗口对照代码块")
    for pos, panel in reversed(inserts):
        doc = doc[:pos] + panel + doc[pos:]
    head = (f'<link rel="stylesheet" href="{prefix}/window.css">\n'
            f'<script type="module" src="{prefix}/window.js"></script>\n')
    return doc.replace("</head>", head + "</head>", 1)


def format_article_sql(site: Path, engine: Path, root=None):
    """Format in one offline pass. No reader-side JS or database is required."""
    pages, queries = [], {}
    for path in sorted((site / "pages").rglob("*.html")):
        text = path.read_text("utf-8")
        if SQL_BLOCK.search(text):
            pages.append(path)
            for block in SQL_BLOCK.finditer(text):
                queries[html.unescape(block[3])] = None
    if not queries:
        return
    formatted = format_sql_batch(queries, engine)

    def replace(match):
        source = html.unescape(match[3])
        output = formatted[source]
        opening = match[1]
        archived = path.parent == site / "pages" / "sql"
        disabled = 'data-museum-run="no"' in opening
        reason = sql_context(source, archived) if disabled or archived else ""
        if reason and 'data-museum-context=' not in opening:
            if not disabled:
                opening = opening[:-1] + ' data-museum-run="no">'
            opening = opening[:-1] + f' data-museum-context="{html.escape(reason)}">'
        if archived and not disabled and not reason and 'data-museum-dataset=' not in opening and re.search(
                r"\bfrom\s+information_schema\.(tables|columns)\b", source, re.I) and "'fiat_transactions'" in source:
            opening = opening[:-1] + ' data-museum-dataset="fiat">'
        if 'data-museum-run="no"' not in opening and 'data-museum-dataset=' not in opening:
            group = sql_dataset(source)
            if group:
                opening = opening[:-1] + f' data-museum-dataset="{group}">'
        if output == source:
            return opening + match[2] + match[3] + match[4]
        sample = source.strip()
        if len(sample) <= 480 and sample.count("\n") < 8 and 'data-museum-short=' not in opening:
            opening = opening[:-1] + ' data-museum-short="1">'
        return opening + match[2] + html.escape(output, quote=False) + match[4]

    for path in pages:
        text = path.read_text("utf-8")
        updated = SQL_BLOCK.sub(replace, text)
        if 'data-museum-window="compare"' in updated and 'data-window-pair=' not in updated:
            assets = site / "resources/labs"
            assets.mkdir(parents=True, exist_ok=True)
            for name in ("window.js", "window.css"):
                shutil.copyfile(engine / "resources/labs" / name, assets / name)
            try:
                updated = install_windows(updated, engine, Path(os.path.relpath(assets, path.parent)).as_posix(), root)
            except Invalid as exc:
                print(f"窗口对照已停用 {path.name}: {exc}", file=sys.stderr)
        if updated != text:
            path.write_bytes(updated.encode("utf-8"))



def write_sql_catalog(site: Path):
    """Index only rendered SQL, including legacy articles, without copying Org sources."""
    class Article(HTMLParser):
        title = ""
        count = 0
        inside = False

        def handle_starttag(self, tag, attrs):
            values = dict(attrs)
            classes = (values.get("class") or "").split()
            if tag == "article" and "article-container" in classes:
                self.inside = True
                self.title = values.get("data-page-title") or ""
            if self.inside and tag == "pre" and values.get("data-museum-run") != "no" and {"src-sql", "src-duckdb"}.intersection(classes):
                self.count += 1

        def handle_endtag(self, tag):
            if tag == "article":
                self.inside = False

    entries = []
    for path in sorted((site / "pages").rglob("*.html")):
        text = path.read_text(encoding="utf-8")
        if "src-sql" not in text and "src-duckdb" not in text:
            continue
        page = Article()
        page.feed(text)
        if page.count:
            entries.append(dict(path=path.relative_to(site).as_posix(),
                                title=page.title or path.stem, count=page.count))
    (site / "sql-tutorials.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")


def refresh_legacy_shells(site: Path, preserved):
    """Migrate only the generated shell of archived pages in the disposable site."""
    blocked = set()
    for rel in preserved:
        with (site / rel).open("rb") as stream:
            if b'name="org-museum-privacy-placeholder"' in stream.read(1024):
                blocked.add(rel)
    versions = {}
    for name in ("org-museum-theme.js", "org-museum-article.js", "org-museum.css"):
        asset = site / "resources" / name
        if asset.is_file():
            versions[name] = hashlib.sha256(asset.read_bytes()).hexdigest()[:12]

    for rel in preserved:
        path = site / rel
        if rel in blocked:
            continue
        original = path.read_bytes().decode("utf-8")
        head, marker, rest = original.partition('<div id="content" class="museum-article-layout"')
        if not marker:
            continue
        head = head.replace('segment-btn is-active" data-reading-width="1320" aria-pressed="true"',
                            'segment-btn" data-reading-width="1320" aria-pressed="false"')
        head = head.replace('segment-btn" data-reading-width="980" aria-pressed="false"',
                            'segment-btn is-active" data-reading-width="980" aria-pressed="true"')
        head = head.replace('title="紧凑阅读 980px"', 'title="标准阅读 980px"').replace(
            'title="标准阅读 1024px"', 'title="阅读栏宽 1024px"')
        body, sidebar, tail = rest.partition('<aside id="org-museum-sidebar"')
        body = re.sub(r'^ style="--museum-article-max-width: (?:1024|1180|1320)px"',
                      ' style="--museum-article-max-width: 980px"', body)
        if sidebar:
            navigation, end, scripts = tail.partition("</aside>")
            links = {os.path.relpath(site / x, path.parent).replace(os.sep, "/") for x in blocked}
            navigation = re.sub(
                r'(?m)^[ \t]*(?:<li>)?<a (?:class="sidebar-starter-pill" )?href="([^"]+)">[^\r\n]*?</a>(?:</li>)?[ \t]*\r?$',
                lambda m: "" if unquote(m[1]) in links else m[0], navigation)
            tail = navigation + end + scripts
        for name, digest in versions.items():
            pattern = r'(resources/' + re.escape(name) + r'\?v=)[a-f0-9]+'
            head = re.sub(pattern, lambda m: m[1] + digest, head)
            tail = re.sub(pattern, lambda m: m[1] + digest, tail)
        updated = head + marker + body + sidebar + tail
        if updated != original:
            path.write_bytes(updated.encode("utf-8"))


def build(root: Path, engine: Path, output: Path, emacs: str):
    root, engine, output = root.resolve(), engine.resolve(), output.resolve()
    if output.exists():
        raise Invalid("build: output must be a new directory")
    records = validate(root)
    legacy = legacy_records(root)
    with tempfile.TemporaryDirectory(prefix="museum-build-") as staging:
        stage = Path(staging)
        source, candidate = stage / "source", stage / "site"
        source.mkdir()
        candidate.mkdir()
        # A tracked legacy snapshot is retained; source/config/private metadata
        # are never copied into the Pages artifact.
        for name in ("pages", "resources", "assets"):
            if (root / name).exists():
                shutil.copytree(root / name, candidate / name)
        for name in (".nojekyll", "CNAME", "ai-center.html", "ai-public.json", "assets.json"):
            if (root / name).is_file():
                shutil.copy2(root / name, candidate / name)
        if (candidate / "pages/collected").exists():
            collected = (candidate / "pages/collected").resolve()
            if not collected.is_relative_to(stage.resolve()):
                raise Invalid("build: collected output escapes temporary staging")
            shutil.rmtree(collected)
        for name in ("notes", "note-assets"):
            if (root / name).exists():
                shutil.copytree(root / name, source / name)
        (source / "notes").mkdir(exist_ok=True)
        for path in (source / "notes").rglob("*.org"):
            rel = path.relative_to(source).as_posix()
            text = path.read_text("utf-8-sig")
            if SQL_STAMP in text or "museum_interactive:" in text.lower() or "museum_rule:" in text.lower() or ":museum" in text.lower():
                lines = text.splitlines(keepends=True)
                meta = metadata(text)
                # ox-org removes trailing blank lines with comments. Keep source view spacing.
                for case in sql_cases(text, meta):
                    if not case["pending"]:
                        lines[case["line"]] = ""
                for index, rule in meta.get("_rules", []):
                    if index in meta.get("_inline", {}):
                        for pos in range(index+1, meta["_inline"][index]+1):
                            lines[pos] = ""
                    lines[index] = f'MuseumRuleSlotV1{rule["key"]}\n'
                for unit, index in meta.get("_tables", {}).items():
                    # Only mark the isolated export copy. The original table remains readable.
                    indent = re.match(r"[ \t]*", lines[index])[0]
                    lines[index] = ("\n" if not lines[index].strip() else "") + f"{indent}#+ATTR_HTML: :class {unit}\n"
                path.write_text("".join(lines), "utf-8")
            try:
                timestamp = int(git(root, "log", "-1", "--format=%ct", "--", rel))
                os.utime(path, (timestamp, timestamp))
            except (Invalid, ValueError):
                pass
        old_assets = json.loads((candidate / "assets.json").read_text(encoding="utf-8")) if (candidate / "assets.json").exists() else None
        preserved = {p.relative_to(candidate).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                     for p in (candidate / "pages").rglob("*.html")} if (candidate / "pages").exists() else {}
        virtual = source / "_legacy"
        virtual.mkdir()
        for number, page in enumerate(legacy):
            path = virtual / f"{number}.org"
            page["sourcePath"] = str(path)
            body = "\n".join(f"[[wiki:{target}]]" for target in (page.get("linksTo") or []))
            path.write_text(f"#+TITLE: {page['title']}\n#+WIKI_ID: {page['id']}\n\n{body}\n", encoding="utf-8")
        legacy_path = stage / "legacy.json"
        legacy_path.write_text(json.dumps(legacy, ensure_ascii=False), encoding="utf-8")
        env = dict(os.environ, MUSEUM_SOURCE_ROOT=str(source), MUSEUM_OUTPUT=str(candidate), MUSEUM_LEGACY=str(legacy_path))
        result = subprocess.run([emacs, "-Q", "--batch", "-L", str(engine), "-l", str(engine / "org-museum-pipeline.el"), "-f", "org-museum-pipeline-batch"], env=env, capture_output=True, timeout=600)
        if result.returncode:
            # Export errors might contain original content; keep them local.
            raise Invalid("build: Emacs export failed: " + result.stderr.decode("utf-8", "replace")[-3500:])
        for relative, digest in preserved.items():
            if hashlib.sha256((candidate / relative).read_bytes()).hexdigest() != digest:
                raise Invalid("legacy: an existing published page changed")
        # Source-only export cleanup cannot see references in preserved HTML.
        # Restore the existing public asset snapshot alongside those pages.
        if (root / "assets").exists():
            shutil.copytree(root / "assets", candidate / "assets", dirs_exist_ok=True)
        if old_assets:
            current = json.loads((candidate / "assets.json").read_text(encoding="utf-8"))
            if isinstance(current.get("assets"), list) and isinstance(old_assets.get("assets"), list):
                merged = {item["id"]: item for item in old_assets["assets"]}
                merged.update({item["id"]: item for item in current["assets"]})
                current["assets"] = list(merged.values())
                (candidate / "assets.json").write_text(json.dumps(current, ensure_ascii=False), encoding="utf-8")
        refresh_legacy_shells(candidate, preserved)
        format_article_sql(candidate, engine, root)
        inject_labs(root, engine, candidate, records)
        install_practice(root, engine, candidate, records)
        check_site(candidate, records)
        sha = git(root, "rev-parse", "HEAD")
        repository = json.loads((root / "museum.json").read_text(encoding="utf-8")).get("repository", "lovemoganna/org-notes")
        for record in records:
            record["sourceUrl"] = f"https://raw.githubusercontent.com/{repository}/{sha}/{record['path']}"
        receipt = {"schemaVersion": 1, "repository": repository, "sourceCommit": sha, "notes": records, "legacyPages": len(legacy)}
        (candidate / "museum-release.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
        for record in records:
            if record["status"] == "published":
                path = candidate / record["href"]
                text = path.read_text(encoding="utf-8")
                marker = f'<meta name="museum-source-commit" content="{sha}"><meta name="museum-note-sha256" content="{record["sha256"]}">'
                marker += (f'<meta name="museum-wiki-id" content="{html.escape(record["id"], quote=True)}">'
                           f'<meta name="museum-source-path" content="{html.escape(record["path"], quote=True)}">'
                           f'<link rel="alternate" type="text/org" href="{html.escape(record["sourceUrl"], quote=True)}">')
                path.write_text(text.replace("</head>", marker + "</head>", 1), encoding="utf-8")
        write_sql_catalog(candidate)
        (candidate / ".nojekyll").touch()
        for path in candidate.rglob("*"):
            if path.is_file() and path.suffix.lower() in {".html", ".js", ".css", ".json", ".txt"}:
                text = path.read_text(encoding="utf-8")
                baseline = root / path.relative_to(candidate)
                old = baseline.read_text(encoding="utf-8") if baseline.is_file() else ""
                old += audited_duckdb_patterns(path.relative_to(candidate).as_posix(), text)
                # Vendor regexes and already-public examples may mention file:
                # URLs. Preserve existing artifacts; reject any new findings.
                for pattern in SECRETS:
                    if Counter(match.group(0) for match in pattern.finditer(text)) - Counter(match.group(0) for match in pattern.finditer(old)):
                        raise Invalid(f"privacy: new finding in {path.relative_to(candidate)} (content withheld)")
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(candidate, output)
        return receipt

def blob(root: Path, ref: str, relative: str):
    result = subprocess.run(["git", "-C", str(root), "cat-file", "--filters", f"{ref}:{relative}"], capture_output=True)
    return result.stdout if result.returncode == 0 else None

@contextmanager
def sync_lock(root: Path):
    "An OS lock is released even if the synchronizer crashes."
    lock_path = Path(git(root, "rev-parse", "--absolute-git-dir")) / "museum-source-sync.lock"
    with lock_path.open("a+b") as handle:
        handle.seek(0)
        handle.write(b"0")
        handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise Invalid("retry: another source sync is running") from error
        try:
            yield
        finally:
            if os.name == "nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

def reconcile(root, base, head, snapshots):
    if git(root, "rev-parse", "HEAD") != base or git(root, "diff", "--cached", "--name-only"):
        raise Invalid("conflict: checkout changed during sync; local content preserved")
    changed = git(root, "diff", "--name-only", "-z", base, head, binary=True).split(b"\0")
    replacements = []
    for encoded in changed:
        if not encoded:
            continue
        relative = encoded.decode("utf-8")
        target = within(root, relative)
        before = target.read_bytes() if target.is_file() else None
        if relative in snapshots:
            continue
        if before != blob(root, base, relative):
            raise Invalid("conflict: unrelated local edit preserved, reconcile required")
        replacements.append((target, blob(root, head, relative)))
    for target, replacement in replacements:
        if replacement is None:
            target.unlink(missing_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(replacement)
    git(root, "update-ref", "refs/heads/main", head, base)
    git(root, "read-tree", head)

def changes(root):
    status = git(root, "status", "--porcelain=v1", "--untracked-files=all", "-z",
                 "--", "notes/", "note-assets/", binary=True)
    files = {}
    for entry in status.split(b"\0"):
        if not entry:
            continue
        if entry[:1] not in (b" ", b"?"):
            raise Invalid("review: finish staged changes or conflicts first")
        name = entry[3:].decode("utf-8")
        if not name.isprintable() or not name.startswith(("notes/", "note-assets/")):
            raise Invalid("review: unexpected file name")
        target = within(root, name)
        files[name] = target.read_bytes() if target.is_file() else None
    return files

def fingerprint(content):
    return "deleted" if content is None else hashlib.sha256(content).hexdigest()

def review(root):
    base = git(root, "rev-parse", "HEAD")
    rows = []
    for name, data in changes(root).items():
        before = blob(root, base, name)
        action = "delete" if data is None else "add" if before is None else "edit"
        diff = title = ""
        if name.endswith(".org"):
            old = (before or b"").decode("utf-8-sig", "replace").splitlines()
            new = (data or b"").decode("utf-8-sig", "replace").splitlines()
            title = next((line[8:].strip() for line in new or old
                          if line.upper().startswith("#+TITLE:")), "")
            diff = "\n".join(difflib.unified_diff(old, new, name, name, lineterm=""))
        rows.append(dict(path=name, action=action, digest=fingerprint(data),
                         size=len(data or b""), title=title, diff=diff))
    return dict(base=base, files=rows)

def reviewed_files(root, base, selection):
    if (not isinstance(selection, dict) or selection.get("base") != base or
            not isinstance(selection.get("files"), list) or not selection["files"]):
        raise Invalid("review: empty or outdated selection")
    available = changes(root)
    result = {}
    for row in selection["files"]:
        name = row.get("path") if isinstance(row, dict) else None
        if (not isinstance(name, str) or name not in available or name in result or
                row.get("digest") != fingerprint(available[name])):
            raise Invalid("review: selection changed; review again")
        result[name] = available[name]
    return result

def changed_sql(notes, emacs):
    """Compare old/new runnable blocks per file, independent of line moves."""
    if not notes:
        return []
    engine = Path(__file__).resolve().parents[1]
    def published(text):
        if metadata(text).get("WIKI_STATUS", "").strip().lower() == "draft":
            return ""
        return text.replace("\r\n", "\n")

    payload = [published(text) for _, old, new in notes for text in (old, new)]
    proc = subprocess.run([emacs, "-Q", "--batch", "-L", str(engine), "-l", "org-museum-sql",
                           "-f", "org-museum-sql-batch-blocks"],
                          input=json.dumps(payload).encode() + b"\n", capture_output=True, timeout=90)
    if proc.returncode:
        raise Invalid("无法解析 SQL 块，请检查 Emacs 和源块参数")
    try:
        parsed = json.loads(proc.stdout)
    except ValueError:
        raise Invalid("未收到有效的 Emacs SQL 检查结果") from None
    if len(parsed) != len(payload):
        raise Invalid("SQL 检查返回的笔记数量不一致")

    def key(block):
        return block["sql"].strip(), block["dataset"], block["expectError"]

    changed = []
    for i, (name, _, _) in enumerate(notes):
        before, after = parsed[2*i:2*i+2]
        if after["problem"]:
            raise Invalid(f"{name}:{after['problem']}")
        seen = Counter(key(b) for b in before["blocks"])
        for block in after["blocks"]:
            signature = key(block)
            if seen[signature]:
                seen[signature] -= 1
                continue
            changed.append(dict(block, page=name, sql=signature[0],
                                dataset=block["dataset"] or sql_dataset(signature[0])))
    return changed


def check_sql_changes(root, selection, emacs):
    """Check only the reviewed bytes. The sync path independently rechecks the digests."""
    root = root.resolve()
    base = git(root, "rev-parse", "HEAD")
    files = reviewed_files(root, base, selection)
    notes = []
    for name, content in files.items():
        if not (name.startswith("notes/") and name.endswith(".org") and content):
            continue
        new = content.decode("utf-8-sig")
        if not re.search(r"(?im)^[ \t]*#\+begin_src[ \t]+(?:sql|duckdb)\b", new):
            continue
        old = (blob(root, base, name) or b"").decode("utf-8-sig")
        notes.append((name, old, new))
    samples = changed_sql(notes, emacs)
    if not samples:
        return 0
    engine = Path(__file__).resolve().parents[1]
    formatted = format_sql_batch(dict.fromkeys(b["sql"] for b in samples), engine)
    for block in samples:
        block["sql"] = formatted[block["sql"]]
    try:
        from audit_sql import execute_samples
        rows = execute_samples(samples, engine / "resources/labs", isolated=True)
    except Exception:
        raise Invalid("本地 SQL 验证未完成，请检查 Playwright、Chromium 和 DuckDB-Wasm 资源") from None
    for row in rows:
        if "error" in row:
            where = f"{row['page']}:{row['sourceLine']}"
            detail = row["error"][:180]
            raise Invalid(f"{where} 网页 SQL 运行失败：{detail}。请预览此块或设为 :run no")
    return len(rows)


def sync(root: Path, selection=None):
    with sync_lock(root.resolve()):
        return sync_locked(root, selection)

def sync_locked(root: Path, selection):
    root = root.resolve()
    config = json.loads((root / "museum.json").read_text(encoding="utf-8"))
    if config.get("publishMode") != "actions" or config.get("repository") != "lovemoganna/org-notes":
        raise Invalid("sync: source repository is not configured")
    remote = git(root, "config", "--get", "remote.origin.url")
    if remote.rstrip("/").removesuffix(".git") not in {"https://github.com/lovemoganna/org-notes", "git@github.com:lovemoganna/org-notes"}:
        raise Invalid("sync: unexpected remote")
    if git(root, "branch", "--show-current") != "main" or git(root, "diff", "--cached", "--name-only"):
        raise Invalid("sync: requires main and an empty staging area")
    base = git(root, "rev-parse", "HEAD")
    if selection is None:
        validate(root)
        snapshots = changes(root)
    else:
        snapshots = reviewed_files(root, base, selection)
    paths = sorted(snapshots)
    git(root, "fetch", "origin", "main")
    head = git(root, "rev-parse", "origin/main")
    if selection is not None and head != base:
        raise Invalid("review: remote changed; update main and review again")
    if subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", base, head], capture_output=True).returncode:
        raise Invalid("sync: local history is ahead or diverged; no commits discarded")
    if not paths:
        reconcile(root, base, head, {})
        return {"status": "unchanged", "commit": head}
    for relative in paths:
        remote_content = blob(root, head, relative)
        if remote_content != blob(root, base, relative) and remote_content != snapshots[relative]:
            raise Invalid(f"conflict: {relative}; local content preserved")
    with tempfile.TemporaryDirectory(prefix="museum-sync-") as temporary:
        checkout = Path(temporary) / "checkout"
        git(root, "worktree", "add", "--detach", str(checkout), head)
        try:
            for relative, content in snapshots.items():
                target = within(checkout, relative)
                if content is None:
                    target.unlink(missing_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(content)
            validate(checkout)
            git(checkout, "--literal-pathspecs", "add", "--", *paths)
            if git(checkout, "diff", "--cached", "--name-only"):
                git(checkout, "commit", "-m", "notes: sync saved knowledge sources")
                head = git(checkout, "rev-parse", "HEAD")
                if selection is not None:
                    if (git(root, "rev-parse", "HEAD") != base or
                            git(root, "branch", "--show-current") != "main" or
                            git(root, "diff", "--cached", "--name-only") or
                            reviewed_files(root, base, selection) != snapshots):
                        raise Invalid("review: checkout changed; review again")
                git(checkout, "push", "origin", f"{head}:refs/heads/main")
            # Keep note edits made while sync ran; they remain dirty for retry.
            reconcile(root, base, head, snapshots)
            return {"status": "submitted", "commit": head}
        finally:
            if checkout.resolve().is_relative_to(Path(temporary).resolve()):
                git(root, "worktree", "remove", "--force", str(checkout))

def verify_live(site: str, commit: str, attempts=12, interval=15):
    "Attest real deployed bytes, so Chat can read proof using GitHub logs."
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise Invalid("verify: invalid source commit")
    site = site.rstrip("/") + "/"
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(site + "museum-release.json?commit=" + commit,
                                            headers={"Cache-Control": "no-cache"})
            with urllib.request.urlopen(request, timeout=20) as response:
                receipt = json.load(response)
            if receipt.get("sourceCommit") != commit:
                raise Invalid("verify: CDN has not served this source version yet")
            for note in receipt["notes"]:
                if note["status"] != "published":
                    continue
                href = note["href"]
                if not href.startswith("pages/collected/") or ".." in Path(href).parts:
                    raise Invalid("verify: invalid published page path")
                with urllib.request.urlopen(site + href + "?commit=" + commit, timeout=20) as response:
                    page = response.read().decode("utf-8")
                if (f'name="museum-source-commit" content="{commit}"' not in page or
                    f'name="museum-note-sha256" content="{note["sha256"]}"' not in page):
                    raise Invalid("verify: page does not contain the expected content version")
            receipt["status"] = "published"
            receipt["siteUrl"] = site
            return receipt
        except (OSError, ValueError) as error:
            if attempt == attempts - 1:
                raise Invalid("verify: live page version could not be confirmed") from error
            time.sleep(interval)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["validate", "build", "check", "review", "sync", "verify"])
    parser.add_argument("--file", action="append")
    parser.add_argument("--check-sql", action="store_true", help="verify changed SQL before sync")
    parser.add_argument("--selection", help="reviewed JSON manifest, or - for stdin")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--engine", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--emacs", default="emacs")
    parser.add_argument("--site", default="https://lovemoganna.github.io/org-notes/")
    parser.add_argument("--commit")
    args = parser.parse_args()
    try:
        if args.command == "validate":
            result = {"status": "valid", "notes": validate(args.root)}
        elif args.command == "check":
            if not args.file:
                raise Invalid("check: no files")
            validate(args.root, local_files=args.file)
            result = {"status":"checked"}
        elif args.command == "review":
            result = review(args.root.resolve())
        elif args.command == "sync":
            if not args.selection:
                raise Invalid("review: explicit --selection required")
            raw = sys.stdin.buffer.read() if args.selection == "-" else Path(args.selection).read_bytes()
            try:
                selection = json.loads(raw)
            except (UnicodeError, ValueError) as error:
                raise Invalid("review: invalid manifest") from error
            if not isinstance(selection, dict):
                raise Invalid("review: invalid manifest")
            if args.check_sql:
                count = check_sql_changes(args.root, selection, args.emacs)
            result = sync(args.root, selection)
            if args.check_sql:
                result["sqlChecked"] = count
        elif args.command == "verify":
            if not args.commit:
                parser.error("verify requires --commit")
            result = verify_live(args.site, args.commit)
        else:
            if not args.engine or not args.output:
                parser.error("build requires --engine and --output")
            result = build(args.root, args.engine, args.output, args.emacs)
        print(("MUSEUM-PUBLISHED-RECEIPT " if args.command == "verify" else "") + json.dumps(result, ensure_ascii=False))
    except (Invalid, OSError, subprocess.TimeoutExpired) as error:
        print(json.dumps({"status": "failed", "error": str(error)}, ensure_ascii=False))
        raise SystemExit(1)

if __name__ == "__main__":
    main()
