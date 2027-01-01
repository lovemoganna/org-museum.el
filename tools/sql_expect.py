"""Compare only explicit, unambiguous Org expectations with WASM display values."""
import re
from decimal import Decimal

NUM = r"-?(?:0|[1-9]\d*)(?:\.\d+)?"
ATOM = r"(?:[A-Za-z0-9_][A-Za-z0-9_-]*|-?\d+(?:\.\d+)?|\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)"
DYNAMIC = re.compile(r"\b(?:random|now|current_timestamp|current_date|current_time|uuid|approx_\w+)\b", re.I)


def manual(reason):
    return dict(status="manual", message="人工核对：" + reason)


def display(value):
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return str(value).upper()
    if isinstance(value, str):
        return repr(value)
    return str(value)


def equal(token, value):
    if token.upper() == "NULL":
        return value is None
    if token.upper() in ("TRUE", "FALSE"):
        return value is (token.upper() == "TRUE")
    if token.startswith("文本"):
        return value == token[2:]
    if isinstance(value, str):
        if re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", token):
            return token.replace(" ", "T") + ".000" == value or token == value
        return token == value
    return (type(value) in (int, float) and re.fullmatch(NUM, token)
            and Decimal(token) == Decimal(str(value)))


def table_spec(text):
    lines = text.splitlines()
    while lines and not lines[0].strip():
        lines.pop(0)
    if not lines or not lines[0].startswith("|"):
        return None
    cells = []
    while lines and lines[0].startswith("|"):
        line = lines.pop(0).strip()
        if not line.endswith("|"):
            return None
        if not re.fullmatch(r"\|[-+]+\|", line):
            cells.append([v.strip() for v in line[1:-1].split("|")])
    if len(cells) < 2:
        return None
    names = [re.sub(r"（[^（）]+）$", "", v).strip() for v in cells[0]]
    if (len(names) != len(set(names)) or not all(names)
            or any(len(row) != len(names) or not all(row) for row in cells[1:])):
        return None
    return [dict(zip(names, row)) for row in cells[1:]], bool("".join(lines).strip())


def salary_spec(text):
    # The first named employee has a full raise/reduction example. Later names
    # carry only a bonus. Never infer unwritten values for the other employees.
    name = r"([A-Za-z]+)"
    num = f"({NUM})"
    pattern = (rf"{name} 加 {num} 后为 {num}，减 {num} 后为 {num}，奖金 {num}，半薪 {num}"
               rf"((?:[；，]{name} 奖金 {num})*)")
    match = re.fullmatch(pattern, text)
    if not match:
        return None
    who, inc, new, dec, reduced, bonus, half, tail = match.groups()[:8]
    if max(map(len, (new, inc, reduced, dec))) > 12:
        return None
    salary = Decimal(new) - Decimal(inc)
    if salary != Decimal(reduced) + Decimal(dec):
        return None
    return [dict(name=who, salary=str(salary), increased=new, reduced=reduced,
                 bonus=bonus, half_salary=half)] + [
                     dict(name=n, bonus=b) for n, b in re.findall(rf"{name} 奖金 {num}", tail)]


def prose_spec(text, columns):
    text = text.removeprefix("预期结果：").removesuffix("。").strip()
    if "后为" in text:
        return salary_spec(text)
    if re.fullmatch(rf"\w+={ATOM}(?:，\w+={ATOM})*", text):
        pairs = [v.split("=") for v in text.split("，")]
        return [dict(pairs)] if len(dict(pairs)) == len(pairs) else None
    if len(columns) == 2 and columns[0] == "name" and re.fullmatch(
            rf"[A-Za-z]+ {ATOM}(?:[、，][A-Za-z]+ {ATOM})+", text):
        return [dict(zip(columns, pair.split())) for pair in re.split("[、，]", text)]
    if len(columns) == 3 and re.fullmatch(
            rf"(?:[A-Za-z]+|{NUM}) (?:(?:对应|为) )?{NUM}、{NUM}(?:；(?:[A-Za-z]+|{NUM}) (?:(?:对应|为) )?{NUM}、{NUM})+", text):
        return [dict(zip(columns, row.replace("对应 ", "").replace("为 ", "").replace("、", " ").split()))
                for row in text.split("；")]
    if text.startswith("文本") and re.fullmatch(r"文本\d+", text) and len(columns) == 1:
        return [{columns[0]: text}]
    if re.fullmatch(rf"一行{ATOM}", text):
        text = text[2:]
    if re.fullmatch(rf"两行{ATOM}、{ATOM}", text) and len(columns) == 1:
        text = text[2:]
    if not re.fullmatch(rf"{ATOM}(?:[,；、]{ATOM})*", text):
        return None
    matrix = [re.split("[,、]", line) for line in text.split("；")]
    if len(columns) == 1 and len(matrix) == 1:
        matrix = [[v] for v in matrix[0]]
    if any(len(line) != len(columns) for line in matrix):
        return None
    return [dict(zip(columns, line)) for line in matrix]


def compare(case, row):
    """Return a judgment only for stated values, never for unmentioned fields."""
    text = (case.get("expected") or "").strip()
    if not text:
        return manual("原文没有明确预期")
    if DYNAMIC.search(case.get("sql") or row.get("sql", "")):
        return manual("时间、随机或近似查询可能随环境变化")
    tables = row.get("tables", [])
    if row.get("error") or len(tables) != 1:
        return manual("需要核对执行错误或多步结果")
    table, = tables
    cols, rows = table["columns"], table["rows"]
    if not cols or len(cols) != len(set(cols)) or any(len(r) != len(cols) for r in rows):
        return manual("结果列名重复或表结构不完整")
    if table.get("count", len(rows)) != len(rows) or len(rows) >= 50:
        return manual("结果可能截断")
    boundary = re.fullmatch(
        rf"预期结果：([A-Za-z]+(?:、[A-Za-z]+)+)，边界 ({NUM}) 和 ({NUM}) 均包含。", text)
    if boundary and "name" in cols and "salary" in cols:
        # The statement lists names and bounds independently, not name/salary pairs.
        names, low, high = boundary.groups()
        amounts = [row[cols.index("salary")] for row in rows]
        if not all(type(v) in (int, float) for v in amounts):
            return manual("工资列包含缺失值或非数值")
        if not rows or not equal(low, min(amounts)) or not equal(high, max(amounts)):
            actual = f"{min(amounts)} 至 {max(amounts)}" if rows else "空结果"
            return dict(status="fail", message=f"salary 边界预期 {low} 至 {high}，实际 {actual}")
        result = compare(dict(case, expected="预期结果：\n| name |\n" +
                              "\n".join(f"| {name} |" for name in names.split("、"))), row)
        if result["status"] == "pass":
            result["message"] = f"姓名逐行一致，salary 同时包含上下界 {low} 和 {high}"
        return result
    tail = False
    sql = case.get("sql") or row.get("sql", "")
    # Commas may be part of the string returned by a string aggregate. Never
    # silently reinterpret a concatenated scalar as a multirow expectation.
    if re.search(r"(?i)\b(?:string_agg|listagg|group_concat)\s*\(", sql):
        return manual("字符串聚合中的分隔符可能是单个值的一部分")
    if "|" in text:
        spec = table_spec(re.sub(r"^预期结果(?:如下。|：)\s*", "", text))
        if not spec:
            return manual("表头或表格内容需要解释")
        expected, tail = spec
    else:
        expected = prose_spec(text, cols)
    if (expected and len(rows) > 1 and len(cols) > 1 and len(expected) == 1
            and "|" not in text and "；" not in text and "=" not in text):
        return manual("多行多列的结果无法唯一对应简写列表")
    if not expected and "后为" in text:
        return manual("请核对加减金额和结果能否推导出同一原始工资，以及其余文字说明")
    if not expected:
        return manual("原文不是明确的逐值预期，或列数与预期不一致")
    checked_cols = set().union(*expected)
    missing = checked_cols - set(cols)
    if missing:
        return manual("预期列未找到 " + "、".join(sorted(missing)))
    differences = []
    checked = 0
    if len(expected) != len(rows):
        differences.append(f"行数预期 {len(expected)}，实际 {len(rows)}")
    for i, (spec, values) in enumerate(zip(expected, rows), 1):
        data = dict(zip(cols, values))
        label = f"第 {i} 行" + (f" {spec['name']}" if "name" in spec else "")
        for col, token in spec.items():
            checked += 1
            if not equal(token, data[col]):
                differences.append(f"{label} · {col}  预期 {token}，实际 {display(data[col])}")
    if differences:
        return dict(status="fail", message="\n".join(differences))
    if tail:
        return manual(f"表内 {checked} 项一致，表后还有文字结论")
    extra = [col for col in cols if col not in checked_cols]
    scope = "，未声明列 " + "、".join(extra) if extra else ""
    return dict(status="pass", message=f"预期中列出的 {checked} 项按行一致，仅核对声明值{scope}")


def suggestion(case, row):
    """Offer only literal numeric edits that pass the ordinary checker on replay."""
    tables = row.get("tables") or []
    if len(tables) != 1 or not tables[0].get("rows"):
        return None
    table = tables[0]
    data = dict(zip(table["columns"], table["rows"][0]))
    text = case["expected"]
    if len(data) == 1 and len(table["rows"]) == 1 and re.fullmatch(rf"预期结果：{NUM}。?", text):
        value, = data.values()
        if type(value) not in (int, float) or not re.fullmatch(NUM, str(value)):
            return None
        updated = re.sub(NUM, str(value), text)
    elif (salary_spec(text.removeprefix("预期结果：").removesuffix("。"))
          and all(type(data.get(k)) is int for k in ("salary", "increased"))
          and data["increased"] >= data["salary"]):
        inc = data["increased"] - data["salary"]
        updated = re.sub(rf" 加 {NUM} 后为 {NUM}，", f" 加 {inc} 后为 {data['increased']}，", text, count=1)
    else:
        return None
    if updated != text and compare(dict(case, expected=updated), row)["status"] == "pass":
        return updated
