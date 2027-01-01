"""Local Emacs form adapter. The publisher remains the validation authority."""
import csv
import io
import json
import re
import sys

from pathlib import Path
from museum_pipeline import (changed_sql, sql_cases, check_sql_reviews, format_sql_batch, Invalid, LABS, MODEL_INDEX, check_model_reviews, model_reviews, compact_decision, general_result,
                             lab_anchor, lab_expected, metadata, parse_lab)

# Editable rows. Uppercase fields are singletons, lowercase are repeatable.
FIELDS = {
    "question": ("问题", "S"),
    "terms": ("样本|数值|权重", "sii"), "threshold": ("阈值", "I"),
    "values": ("数值或NULL", "k"), "links": ("账户|设备", "ss"),
    "opening": ("期初", "I"), "closing": ("期末", "I"),
    "entries": ("项目|金额|计入", "sib"),
    "nodes": ("编号|名称|属性", "sss"), "edges": ("起点|关系|终点", "sss"),
    "unique": ("限制单一去向", "B"), "steps": ("步骤|通过", "sb"),
    "facts": ("事实", "s"), "options": ("选项", "s"), "answer": ("答案序号", "A"),
    "evidence": ("证据缺口", "S"), "condition": ("适用条件", "S"),
    "name": ("场景", "S"), "rule": ("规则", "S"),
    "scores": ("编号|成绩", "si"), "orders": ("订单|键|金额", "ski"),
    "tags": ("标签|键", "sk"), "accounts": ("账户|币种|余额", "ssi"),
}
SAMPLES = {
    "average": ("补录一个零值，平均数会变吗？", dict(values=[10, 20, None])),
    "variable": ("加权均值达到阈值了吗？", dict(terms=[["甲", 10, 1], ["乙", 20, 3]], threshold=17)),
    "shared": ("哪些账户共用设备？", dict(links=[["A", "D1"], ["B", "D1"], ["C", "D2"]])),
    "balance": ("漏记费用会产生多少差额？", dict(opening=100, entries=[["收入", 50, True],
                                                       ["费用", -2, False]], closing=148)),
    "relation": ("一个账户可以关联几笔交易？", dict(nodes=[["A", "账户", "付款方"],
                  ["X", "交易一", "金额 10"], ["Y", "交易二", "金额 20"]],
                  edges=[["A", "发生", "X"], ["A", "发生", "Y"]], unique=False)),
    "process": ("哪一步阻止了发布？", dict(steps=[["构建", True], ["测试", False], ["发布", True]])),
    "decision": ("可以确认送达吗？", dict(facts=["包裹已发出"], options=["确认", "暂缓"],
                                     answer=1, evidence="缺少签收记录", condition="核对签收人后确认")),
}
CASES = {
    "rank": [dict(name="并列第一", rule="DESC", data=dict(scores=[["A", 90], ["B", 90], ["C", 80]]))],
    "join": [dict(name="重复匹配", rule="LEFT", data=dict(orders=[["A", 1, 20], ["B", None, 10]],
                                                   tags=[["X", 1], ["Y", 1]]))],
    "mean": [dict(name="分币种", rule="GT", data=dict(accounts=[["A", "USDT", 10],
                                                     ["B", "USDT", 20], ["C", "USDC", 50]]))],
}


def display(key, value, prefix=""):
    title, types = FIELDS[key]
    for item in [value] if types.isupper() else value:
        row = item if isinstance(item, list) else [item]
        cells = ["NULL" if v is None else ("是" if v else "否") if t == "b"
                 else str(v + 1) if t == "a" else str(v) for t, v in zip(types.lower(), row)]
        buf = io.StringIO()
        csv.writer(buf, delimiter="|", lineterminator="").writerow(cells)
        yield prefix + title + "：" + buf.getvalue()


def form(kind, lab=None):
    lines = []
    if kind in LABS:
        for case in lab["cases"] if lab else CASES[kind]:
            for key in ("name", "rule"):
                lines.extend(display(key, case[key]))
            for key, value in case["data"].items():
                lines.extend(display(key, value))
            lines.append("")
    else:
        question, data = (lab["question"], lab["data"]) if lab else SAMPLES[kind]
        lines.extend(display("question", question))
        for key in SAMPLES[kind][1]:
            lines.extend(display(key, data[key]))
        if lab and "counter" in lab:
            for key in ("facts", "answer", "evidence", "condition"):
                lines.extend(display(key, lab["counter"][key], "反例"))
    return "\n".join(lines) + "\n"


def decode(t, value):
    if t == "s":
        return value
    if t == "b":
        return {"是": True, "否": False}[value]
    if t == "k" and value.upper() == "NULL":
        return None
    return int(value) - (t == "a")


def build(kind, anchor, text):
    names = {title: key for key, (title, _) in FIELDS.items()}
    cases, data, alt, top = [], {}, {}, {}
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        label, sep, raw = line.partition("：")
        counter = label.startswith("反例")
        try:
            key = names[label.removeprefix("反例")]
            types = FIELDS[key][1]
            cells = next(csv.reader([raw], delimiter="|", strict=True))
            if not sep or len(cells) != len(types):
                raise ValueError()
            row = [decode(t, v.strip()) for t, v in zip(types.lower(), cells)]
            if counter:
                if kind != "decision" or key not in ("facts", "answer", "evidence", "condition"):
                    raise ValueError()
                dest = alt
            elif kind in LABS:
                if key == "name":
                    cases.append(dict(data={}))
                dest = cases[-1] if key in ("name", "rule") else cases[-1]["data"]
            else:
                dest = top if key == "question" else data
            if types.isupper():
                if key in dest:
                    raise ValueError()
                dest[key] = row[0]
            else:
                dest.setdefault(key, []).append(row[0] if len(row) == 1 else row)
        except (KeyError, ValueError, csv.Error, IndexError, StopIteration):
            raise Invalid(f"表单第 {n} 行：请检查字段、分列、整数和是/否，单值字段不能重复") from None
    if kind in LABS:
        lab = dict(v=1, kind=kind, unit=LABS[kind][0], cases=cases)
        for case in cases:
            case["expected"] = lab_expected(kind, case["data"], case["rule"])
    else:
        lab = dict(v=2, kind=kind, unit=anchor, question=top["question"], data=data)
        if kind == "decision":
            if alt:
                lab["counter"] = alt
            lab = compact_decision(lab)
        else:
            lab["expected"] = general_result(lab)
    value = json.dumps(lab, ensure_ascii=False, separators=(",", ":"))
    if lab_anchor(parse_lab(value)) != anchor:
        raise Invalid("当前标题的 CUSTOM_ID 与实验不匹配")
    return value


def changed_issue(item):
    """Validate one local edit in isolation. Full publication checks still apply."""
    try:
        if "review" in item:
            text = item["review"]
            try:
                meta = metadata(text)
                if item.get("sql"):
                    from sql_review import inventory
                    seen = set(item.get("seen") or [])
                    tracked = {v.partition(":")[0] for v in seen}
                    return [dict(line=c["line"], message=c["key"] + " SQL 待复核", sql=True)
                            for c in inventory(text) if c["pending"] and
                            ("digest" not in c or (c["digest"].partition(":")[0] in tracked
                                                   and c["digest"] not in seen))]
                if meta.get("WIKI_ID") != MODEL_INDEX:
                    raise Invalid("模型库 WIKI_ID 不匹配")
                return [dict(line=r["line"], message=r["model"] + " 待复核")
                        for r in model_reviews(text, meta)]
            except Invalid as error:
                match = re.search(r"第\s*(\d+)\s*行", str(error))
                return [dict(line=int(match[1]) if match else 1, message=str(error), sql=bool(item.get("sql")))]
        if "table" in item:
            if not metadata(item["table"]).get("_tables"):
                return "请检查表格声明"
        else:
            anchor = item["anchor"]
            if not anchor:
                return "请在标题下紧接含 CUSTOM_ID 的属性抽屉"
            if item.get("duplicate"):
                return "本篇实验 ID 重复，每个标题只保留一条声明"
            if lab_anchor(parse_lab(item["value"])) != anchor:
                return "实验与当前标题的 CUSTOM_ID 不匹配"
    except (ValueError, TypeError, KeyError, IndexError, ArithmeticError, RecursionError) as exc:
        if "table" in item and isinstance(exc, Invalid):
            return re.sub(r"^第 \d+ 行 MUSEUM_INTERACTIVE：", "", str(exc))
        return "请检查实验声明、数据及预期结果"
    return None


def review_sql(req):
    from sql_review import ENGINE, selected
    from sql_expect import compare, suggestion
    text = req["source"]
    cases = selected(text, req)
    if not cases:
        return dict(report="没有待复核的 SQL 块。", items=[])
    lines = text.splitlines()
    for c in cases:
        header = lines[c["source"]-1]
        if (re.search(r"(?i)\s:(?!exports\b|run\b|dataset\b|expect-error\b|window\b|var\b|eval\b)\S+", header)
                or re.search(r"(?i)\s:var\s+\w+=\(", header)):
            raise Invalid(f"第 {c['source']} 行含不支持的网页参数")
    try:
        from audit_sql import execute_samples
        blocks = {b["sourceLine"]: b for b in changed_sql([("SQL", "", text)], req["emacs"])}
        runnable = [blocks[c["source"]] for c in cases if c["source"] in blocks]
        if not runnable and not req.get("batch"):
            raise Invalid("该块未启用网页运行或未导出，未执行")
        rows = {}
        if runnable:
            fmt = format_sql_batch(dict.fromkeys(b["sql"] for b in runnable), ENGINE)
            for b in runnable:
                b["sql"] = fmt[b["sql"]]
            for start in range(0, len(runnable), 32):
                for row in execute_samples(runnable[start:start+32], ENGINE / "resources/labs",
                                           isolated=True, capture=True):
                    rows[row["sourceLine"]] = row
    except Invalid:
        raise
    except Exception as exc:
        raise Invalid("未完成本地复核，请检查 Emacs、Playwright 和 DuckDB-Wasm 环境") from exc

    labels = {"fail": "差异或错误", "manual": "人工核对", "pass": "声明值一致", "skip": "未执行"}
    sections = {key: [] for key in labels}
    items = []
    update = None
    for case in cases:
        row = rows.get(case["source"])
        if not row:
            check = dict(status="skip", message="已停用运行或不在导出范围")
        elif "error" in row:
            check = dict(status="fail", message="DuckDB-Wasm 执行失败：" + row["error"][:300])
        elif row.get("expectedError"):
            check = dict(status="manual", message="已触发预期错误 " + str(row["expectedError"]))
        else:
            check = compare(case, row)
        status = check["status"]
        title = f"{case['key']} · 第 {case['source']} 行 · {labels[status]}"
        details = [title, check["message"]]
        if not req.get("batch") and status == "fail" and "error" not in row:
            proposed = suggestion(case, row)
            if proposed:
                from sql_review import END
                stop = next(i for i in range(case["source"], case["end"]) if END.match(lines[i]))
                for index in range(stop + 1, case["end"]):
                    old = lines[index]
                    normalized = re.sub(r"^-\s*应得到[：:]\s*", "预期结果：", old)
                    if normalized == case["expected"]:
                        prefix = old.removesuffix(normalized.removeprefix("预期结果："))
                        new = prefix + proposed.removeprefix("预期结果：")
                        update = dict(line=index+1, before=old, after=new)
                        details.extend(["建议修改（核对后按 C-c C-u，修改后仍须重新复核）", new])
                        break
        if status == "pass" or (status == "manual" and not req.get("batch")):
            items.append(case)
        if not req.get("batch") or status in ("manual", "fail"):
            details.extend(["原文预期", case["expected"] or "没有明确预期"])
            for n, table in enumerate((row or {}).get("tables", []), 1):
                details.append(f"结果 {n} · {table['count']} 行（最多显示 50 行）")
                details.append("\n".join("  |  ".join(json.dumps(v, ensure_ascii=False) for v in values)
                                         for values in [table["columns"], *table["rows"]]))
            if row:
                details.extend(["实际执行 SQL", row["sql"]])
        sections[status].append("\n".join(details))
    counts = "   ".join(f"{labels[k]} {len(v)}" for k,v in sections.items())
    report = [f"DuckDB-Wasm 本地复核 · 实跑 {len(rows)} 块", counts]
    if req.get("batch"):
        report.append("批量确认只记录声明值一致的块。人工项请在对应 SQL 内单独复核。")
    return dict(case=cases[0] if not req.get("batch") else None, items=items, update=update,
                report="\n\n".join(report + [part for parts in sections.values() for part in parts]))


def run(req):
    if req.get("impact"):
        from sql_review import impact
        return impact(req["impact"])
    if req.get("reviewSql"):
        return review_sql(req)
    if "changes" in req:
        return dict(issues=[changed_issue(item) for item in req["changes"]])
    if "source" in req:
        meta = metadata(req["source"])
        if not req.get("value"):
            check_model_reviews(req["source"], meta)
            check_sql_reviews(req["source"], meta)
        labs = meta.get("_labs", [])
        if req.get("value") and parse_lab(req["value"]) not in labs:
            raise Invalid("发布器未识别新实验，请在标题下的普通空行创建，避开块和抽屉")
        return dict(count=len(labs) + len(meta.get("_rules", [])))
    if "form" in req:
        return dict(value=build(req["kind"], req["anchor"], req["form"]))
    lab = parse_lab(req["value"]) if req.get("value") else None
    kind = lab["kind"] if lab else req["kind"]
    if kind not in LABS and kind not in SAMPLES:
        raise Invalid("此类型请使用表格菜单管理")
    return dict(kind=kind, anchor=lab_anchor(lab) if lab else LABS[kind][0].lower() if kind in LABS else None,
                form=form(kind, lab))


if __name__ == "__main__":
    try:
        result = run(json.load(sys.stdin))
    except (ValueError, TypeError, KeyError, IndexError, ArithmeticError, RecursionError) as exc:
        msg = str(exc) if isinstance(exc, Invalid) else ""
        if not msg or msg.startswith("org: invalid lab"):
            msg = "请核对必填行、编号、取值范围、答案序号及反例条件"
        match = re.search(r"第\s*(\d+)\s*行", msg)
        result = dict(error=msg, line=int(match[1]) if match else None)
    print(json.dumps(result, ensure_ascii=False))
