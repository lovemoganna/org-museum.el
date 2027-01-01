"""Read existing Org expectations. Emacs remains authoritative for runnable blocks."""
import hashlib
import json
from pathlib import Path
import re

import museum_pipeline as m

ENGINE = Path(__file__).resolve().parents[1]
BEGIN = re.compile(r"(?i)^[ \t]*#\+begin_src[ \t]+(?:sql|duckdb)\b")
END = re.compile(r"(?i)^[ \t]*#\+end_src\s*$")


def expectation(lines):
    body = "\n".join(lines).strip()
    chunk = re.match(r"-\s*应得到[：:]\s*([^\n]+)", body)
    if chunk:
        return "预期结果：" + chunk[1]
    table = re.match(r"(?i)(?:#\+caption:.*预期.*|预期[^|\n]*|#\+results:.*)\n\s*((?:[ \t]*\|[^\n]*(?:\n|$))+)", body)
    if table:
        return "预期结果如下。\n" + body[table.start(1):].strip()
    return body.split("\n\n")[0] if body.startswith("预期") else ""


def inventory(text):
    meta = m.metadata(text)
    numbered = {c["source"]: c for c in m.sql_cases(text, meta)}
    fixtures = json.loads(m.sample_database(ENGINE))
    lines = text.splitlines()
    entries = []
    occurrence = {}
    heading, anchor = "", ""
    i = 0
    while i < len(lines):
        header = lines[i]
        i += 1
        if re.match(r"^\*+ ", header):
            heading, anchor = header.lstrip("* "), ""
        if header.strip().lower().startswith(":custom_id:"):
            anchor = header.split(":", 2)[-1].strip()
        if not re.match(r"(?i)^\s*#\+begin_src\b", header):
            continue
        source = i
        while i < len(lines) and not END.match(lines[i]):
            i += 1
        if not BEGIN.match(header):
            continue
        if i == len(lines):
            raise m.Invalid(f"第 {source} 行 SQL 块未结束")
        if source in numbered:
            entries.append(numbered[source])
            continue
        sql = "\n".join(lines[source:i])
        end = i + 1
        while end < len(lines) and not re.match(r"(?i)^(?:\*+ |[ \t]*#\+begin_)", lines[end]):
            end += 1
        expected = expectation(lines[i+1:end])
        match = re.search(r"(?i)\s:dataset\s+(\S+)", header)
        groups = m.sql_dependencies(sql, match[1] if match else m.sql_dataset(sql))
        key = anchor or f"L{source}"
        label = anchor or heading
        occurrence[label] = occurrence.get(label, 0) + 1
        identity = hashlib.sha256(json.dumps([meta.get("WIKI_ID"), label, occurrence[label]]).encode()).hexdigest()
        raw = [identity, header, sql, expected,
               {name: fixtures.get(name) for name in groups}]
        digest = hashlib.sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest()
        entries.append(dict(source=source, line=source, end=end, key=key, expected=expected,
                            groups=groups, sql=sql, digest=identity + ":" + digest, pending=True))
    return entries


def impact(root):
    """Only read local Org sources. No browser, SQL or Babel execution."""
    base = (Path(root) / "notes").resolve()
    if not base.is_dir():
        raise m.Invalid("找不到知识库 notes 目录")
    items = []
    for path in sorted(base.rglob("*.org")):
        if not path.resolve().is_relative_to(base):
            continue
        text = path.read_text("utf-8-sig")
        if not any(BEGIN.match(line) for line in text.splitlines()):
            continue
        for c in inventory(text):
            for group in c["groups"]:
                items.append(dict(group=group, path=str(path), line=c["source"], key=c["key"]))
    return dict(groups={g: list(t) + (["nested_values"] if g == "employees" else [])
                        for g,t in m.DATASETS.items()}, items=items)


def selected(text, req):
    cases = inventory(text)
    if req.get("batch"):
        seen = set(req.get("seen", []))
        return [c for c in cases if req.get("all") or
                (c["pending"] and c.get("digest") not in seen)]
    match = next((c for c in cases if c["line"] <= req["line"] <= c["end"]), None)
    if not match:
        raise m.Invalid("请将光标放在 SQL 块内或编号案例中")
    return [match]
