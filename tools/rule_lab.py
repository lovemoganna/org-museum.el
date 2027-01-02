"""Closed, non-evaluating parser for the curated Org teaching registry."""
import hashlib
import html
import json
from pathlib import Path
import re

SOURCE = Path(__file__).resolve().parents[1] / "resources/labs/withdrawal.org"
ATOMS = SOURCE.with_name("atoms.org")
IDENTIFIER = re.compile(r"[a-z][a-z0-9_]{0,31}")
NAME = re.compile(r"[\u4e00-\u9fff][\u4e00-\u9fffA-Za-z0-9]{0,48}")


def require(ok, reason):
    if not ok:
        raise ValueError("规则实验：" + reason)


def literal(value, kind):
    if kind == "bool":
        require(value in ("true", "false"), "布尔值只能为 true 或 false")
        return value == "true"
    require(re.fullmatch(r"0|[1-9][0-9]{0,4}", value) and int(value) <= 50000, "金额须为 0–50000 整数")
    return int(value)


def header(source, name):
    lines = re.findall(r"^#\+" + name + r": (.+)$", source, re.M)
    require(len(lines) == 1, name)
    return lines[0]


def tables(source, names):
    """Accept named literal Org tables only, including Emacs-aligned cells."""
    result = {}
    current = None
    for line in source.splitlines():
        line = line.strip()
        if line.startswith("#+NAME: "):
            current = line[8:].strip()
            require(current in names and current not in result, "未知或重复表格 " + current)
            result[current] = []
        elif line.startswith("|"):
            require(current and line.endswith("|"), "表格必须紧接名称，且末尾需要 |")
            if re.fullmatch(r"\|[-+]+\|", line):
                continue
            cells = [s.strip() for s in line.split("|")[1:-1]]
            rows = result[current]
            require(all(cells) and (not rows or len(cells) == len(rows[0])), "空白或错列表格 " + current)
            rows.append(cells)
        else:
            current = None
    require(result.keys() == set(names) and all(len(t) >= 2 for t in result.values()), "表格缺失或为空")
    return result


def registry():
    source = ATOMS.read_text("utf8")
    require(header(source, "VERSION") == "1", "注册表版本")
    data = tables(source, ("scopes", "atoms", "rules"))
    scopes, atoms, rules = {}, {}, {}
    for name, columns in (("scopes", "范围 主体 粒度 时间 组合依据"),
                          ("atoms", "范围 ID 原子 类型 单位 来源 定义 前置条件"),
                          ("rules", "规则 范围 标题 上限")):
        require(data[name][0] == columns.split(), "注册表列不匹配 " + name)
    for group, *scope in data["scopes"][1:]:
        require(IDENTIFIER.fullmatch(group) and group not in scopes, "范围无效或重复")
        scopes[group] = scope
        atoms[group] = {}
    for group, key, name, kind, unit, origin, meaning, guard in data["atoms"][1:]:
        require(group in scopes and IDENTIFIER.fullmatch(key) and key not in atoms[group], "范围或原子 ID 无效")
        require(NAME.fullmatch(name) and all(a["name"] != name for a in atoms[group].values()), "原子名称无效或重复")
        require((kind, unit) == {"amount": ("int", "USDT"), "days": ("int", "天"), "count": ("int", "笔"), "minutes": ("int", "分钟")}.get(key, ("bool", "-")), "类型或单位错误")
        atom = dict(id=key, name=name, kind=kind, unit=unit, origin=origin, meaning=meaning)
        if guard != "-":
            require(kind == "int" and guard != key, "无效前置条件")
            atom["requires"] = guard
        atoms[group][key] = atom
    for group, items in atoms.items():
        for atom in items.values():
            if "requires" in atom:
                require(items.get(atom["requires"], {}).get("kind") == "bool", "跨范围或无效前置条件")
    for ref, group, title, maximum in data["rules"][1:]:
        require(IDENTIFIER.fullmatch(ref) and ref not in rules and group in scopes, "规则 ID 或范围错误")
        require(NAME.fullmatch(title) and literal(maximum, "int") > 0, "标题或教学上限无效")
        rules[ref] = (title, scopes[group], atoms[group], int(maximum))
    # Only the reviewed ontology is pinned. Alignment and new rules do not change it.
    normalized = json.dumps([scopes, atoms], ensure_ascii=False, sort_keys=True).encode()
    digest = hashlib.sha256(normalized).hexdigest()
    require(digest == ATOMS.with_suffix(".sha256").read_text("ascii").strip(),
            "原子定义或范围已变化，需审核登记表，当前摘要 " + digest)
    return rules


def case_history(rows, observe):
    require(rows[0] == ["案件", "十二月日期", "状态"] and 1 <= observe <= 31, "观察日或事件表头错误")
    cases = {}
    for case, raw, state in rows[1:]:
        require(re.fullmatch("[A-Z]", case), "案件标识须为单个大写字母")
        day = literal(raw, "int")
        events = cases.setdefault(case, [])
        require(1 <= day <= 31 and (not events or day > events[-1][0]), "日期须为 1–31 且同案严格递增")
        require(len(events) < 3 and state == ("开启", "结案", "假设重开")[len(events)], "案件状态顺序错误")
        events.append([day, state])
    require(1 <= len(cases) <= 6 and all(events[0][0] == 1 for events in cases.values()),
            "十二月教学样本只支持 1 至 6 件同月首日开启的案件")
    return dict(observe=observe, cases=cases)


def parse_expression(expr, title, atoms, *, complete=True):
    """Parse data only, with exactly the same operators for every authoring path."""
    tokens = re.findall(r"[^()\s]+|[()]", expr)[::-1]
    used = set()

    def take(expected=None):
        require(tokens, "缺少条件或右括号")
        word = tokens.pop()
        require(expected is None or word == expected, f"预期 {expected}，读到 {word}")
        return word

    def parse(depth):
        require(depth <= 6, "嵌套过深")
        take("(")
        op = take()
        if op in ("AND", "OR", "NOT"):
            children = []
            while tokens and tokens[-1] == "(":
                children.append(parse(depth+1))
            require(len(children) == 1 if op == "NOT" else len(children) >= 2, op + " 子项数量不符")
            node = dict(op=op, children=children, id=op + "-" + "-".join(sorted(c["id"] for c in children)))
        else:
            name = take()
            require(name in atoms and name not in used, "未登记或重复引用 " + name)
            used.add(name)
            atom = atoms[name]
            require(op == ({"days": ">", "amount": ">=", "count": ">=", "minutes": "<="}.get(atom["id"], "=")), f"{name} 不支持 {op}")
            node = dict(op=op, target=literal(take(), atom["kind"]), **atom)
        take(")")
        return node

    take("(")
    take(title)
    root = parse(1)
    take(")")
    require(not tokens and (not complete or used == set(atoms)), "多余内容或缺少必要原子")
    return root


def compile_rule(source, ref="withdrawal", *, catalog=None):
    catalog = registry() if catalog is None else catalog
    require(ref in catalog, "未登记的规则引用")
    title, scope, roles, maximum = catalog[ref]
    require(header(source, "VERSION") == "1" and header(source, "TITLE") == title, "名称或版本不支持")
    intro = header(source, "INTRO")
    timeline = None
    sequence = "minutes" in roles
    metric = "minutes" if sequence else "days" if "days" in roles else "amount"
    combined = "count" in roles
    if sequence:
        data = tables(source, ("checks",))
        keys, samples = ["matched", "minutes"], ["unknown", "unknown"]
    elif combined:
        data = tables(source, ("checks", "outcomes") if "#+NAME: outcomes" in source else ("checks",))
        keys, samples = ["amount", "count"], ["unknown", "unknown"]
    elif metric == "days":
        data = tables(source, ("events", "checks"))
        require(maximum == 30, "十二月最多经过 30 天")
        timeline = case_history(data["events"], literal(header(source, "OBSERVE"), "int"))
        keys, samples = ["pending", "days"], ["unknown", "unknown"]
    else:
        data = tables(source, ("samples", "checks"))
        require(len(data["samples"]) == 2, "需要一行示例")
        keys, samples = data["samples"]
    require(len(set(keys)) == len(keys) and metric in keys and 2 <= len(keys) <= 12, "原子重复或缺少度量")
    atoms = {}
    for key, sample in zip(keys, samples):
        require(key in roles, "未登记或跨范围原子 " + key)
        atom = roles[key]
        value = None if sample == "unknown" else literal(sample, atom["kind"])
        require(value is None or value <= maximum, "示例超出教学上限")
        record = {k: v for k, v in atom.items() if k != "requires"}
        record["value"] = value
        if "requires" in atom:
            record["requires"] = atom["requires"]
        atoms[atom["name"]] = record
    blocks = re.findall(r"^#\+begin_src lisp :eval never\n(.*?)^#\+end_src$", source, re.M | re.S)
    require(len(blocks) == 1 and len(blocks[0]) <= 1024, "需要一个受限 Lisp 块")
    root = parse_expression(blocks[0], title, atoms)
    amount = next(a for a in atoms.values() if a["id"] == metric)
    guard = amount.get("requires")
    if guard:
        require(root["op"] == "AND" and root["children"][0]["id"] == guard
                and root["children"][0].get("target") is True and root["children"][1]["id"] == metric,
                "比较前须先核对所属范围的前置条件")

    def check(node, facts):
        op = node["op"]
        if "children" in node:
            values = [check(child, facts) for child in node["children"]]
            if op == "NOT":
                return None if values[0] is None else not values[0]
            decisive = op == "OR"
            if decisive in values:
                return decisive
            return None if None in values else not decisive
        actual = facts[node["id"]]
        if actual is None or ("requires" in node and facts[node["requires"]] is not True):
            return None
        if op == "<=":
            return actual <= node["target"]
        if op == ">":
            return actual > node["target"]
        return actual == node["target"] if op == "=" else actual >= node["target"]

    def threshold(node):
        if node["id"] == metric:
            return node["target"]
        return next((v for c in node.get("children", []) if (v := threshold(c)) is not None), None)

    if combined:
        require(root["op"] == "AND" and [n["id"] for n in root["children"]] == keys,
                "需同时核对窗口金额与笔数")
        minimum = root["children"][1]["target"]
        require(1 <= minimum <= 16, "笔数阈值须为 1–16")
    limit = threshold(root)
    require(limit <= maximum, "阈值超出教学范围")
    columns, *cases = data["checks"]
    require(columns == keys + ["预期"], "反例列须对应示例")
    offsets = {"T-1": -1, "T": 0, "T+1": 1}
    for number, row in enumerate(cases, 1):
        facts = {}
        for key, raw in zip(keys, row):
            if combined and key == "count" and raw in ("N", "N-1"):
                facts[key] = minimum - int(raw == "N-1")
            elif key == metric and raw in offsets:
                facts[key] = limit + offsets[raw]
            else:
                facts[key] = None if raw == "unknown" else literal(raw, roles[key]["kind"])
        require(facts[metric] is None or 0 <= facts[metric] <= maximum,
                f"第 {number} 组反例的数值超出教学范围 0–{maximum}")
        if combined:
            require(facts["count"] is None or facts["count"] <= 16, "反例笔数超过上限")
        expected = None if row[-1] == "unknown" else literal(row[-1], "bool")
        require(check(root, facts) is expected, f"第 {number} 组教学反例不通过")
    neighbor = "T+1" if ((timeline or sequence) and limit < maximum) or not limit else "T-1"
    require({row[-1] for row in cases} == {"true", "false", "unknown"}
            and {"T", neighbor} <= {row[keys.index(metric)] for row in cases}, "缺少三态或阈值边界反例")
    rule = dict(v=1, title=title, scope=scope, root=root, key=ref, intro=intro, maximum=maximum)
    if combined:
        require({"N", "N-1"} <= {row[1] for row in cases}, "缺少笔数边界反例")
        rule["window"] = None
        if "outcomes" in data:
            columns, *labels = data["outcomes"]
            require(columns == ["UTC观察时刻", "模拟需调查"] and 2 <= len(labels) <= 16, "回测标签表需 2–16 行")
            observations = []
            for clock, label in labels:
                require(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", clock), "回测时刻须为同日 UTC 时分")
                minute = int(clock[:2])*60 + int(clock[3:])
                require(not observations or observations[-1][0] < minute, "回测时刻须严格递增")
                observations.append([minute, literal(label, "bool")])
            rule["outcomes"] = observations
    if sequence:
        rule["sequence"] = None
    if timeline:
        rule["timeline"] = timeline
    return rule


def bind_example(rule, section):
    """Read only literal teaching data in the current Org heading."""
    if "sequence" in rule:
        rows = re.findall(r"^- 拿这组数据测试：D1/([A-Z])/([A-Z]{2,8})/([0-9:]+); *W1/([0-9:]+); *W2/([0-9:]+)。\n- 应得到：W1(不?命中)；W2(不?命中)。$", section, re.M)
        require(len(rows) == 1, "同一标题下须有一组 M08 充值、提现时刻和预期判断")
        account, currency, deposit, first, second, expected1, expected2 = rows[0]
        def minute(raw):
            require(re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", raw), "M08 时刻应为 HH:MM")
            return int(raw[:2])*60 + int(raw[3:])
        limit = rule["root"]["children"][1]["target"]
        declared = re.findall(r"^- 按什么规则计算：每笔提现匹配最近严格更早同账户同币种充值；时间差≤([0-9]+)分钟。$", section, re.M)
        require(declared == [str(limit)], "M08 原文与规则的分钟阈值不一致")
        for number, (time, expected) in enumerate(((first,expected1),(second,expected2)), 1):
            require((0 < minute(time)-minute(deposit) <= limit) == (expected == "命中"),
                    f"W{number} 的预期判断与样本不符")
        rule["sequence"] = dict(account=account, currency=currency, deposit=minute(deposit),
                                withdrawals=[minute(first), minute(second)])
        return rule
    if "window" not in rule:
        return rule
    matches = re.findall(r"^- 拿这组数据测试：([^；\n]+)；窗口([0-9]{1,2})至([0-9]{1,2})点。\n- 应得到：([0-9]{1,6})。$", section, re.M)
    require(len(matches) == 1, "当前标题下需要一组 M07 时刻/金额样本、窗口和预期合计")
    items, start, end, expected = matches[0]
    start, end = int(start)*60, int(end)*60
    require(0 <= start < end <= 1440, "窗口须在同日内，且起点早于终点")
    rows = []
    for item in items.split(";"):
        match = re.fullmatch(r"([01][0-9]|2[0-3]):([0-5][0-9])/([+-][0-9]{1,5})", item.strip())
        require(match and abs(int(match[3])) <= 50000, "无效时刻或金额 " + item[:32])
        rows.append([int(match[1])*60 + int(match[2]), int(match[3])])
    require(1 <= len(rows) <= 16, "窗口样本须为 1–16 条交易")
    total = sum(a for t, a in rows if start <= t < end and a > 0)
    require(total == int(expected), f"正文预期与窗口流入不符，实际为 {total}")
    rule["window"] = dict(start=start, end=end, rows=rows)
    return rule


def load(key):
    catalog = registry()
    require(key in catalog, "未登记的规则引用")
    path = SOURCE.with_name(key + ".org")
    require(path.is_file(), "缺少规则文件 " + key)
    return compile_rule(path.read_text("utf-8"), key, catalog=catalog)


def template(key):
    custom = key.startswith("custom_")
    rule = load(key.removeprefix("custom_"))
    if custom:
        rule["title"] = "自拟" + rule["title"]
    return "#+begin_src lisp :museum interactive :eval never\n" + views(rule)[0] + "\n#+end_src"


def compose(expr, title, catalog):
    """Resolve a new title against one reviewed scope. No implicit joins."""
    require(NAME.fullmatch(title), "自定义标题须以汉字开头，仅含汉字、字母、数字")
    names = set(re.findall(r"\(\s*(?:=|>=|<=|>)\s+([^()\s]+)", expr))
    require(1 <= len(names) <= 4, "请使用 1–4 个登记原子")
    candidates = {}
    for _, scope, roles, maximum in catalog.values():
        if names <= {atom["name"] for atom in roles.values()}:
            candidates[tuple(scope), maximum] = roles
    require(len(candidates) == 1, "未登记或跨范围原子，请核对主体、粒度、时间和单位")
    ((scope, maximum), roles), = candidates.items()
    atoms = {a["name"]: dict(a, value=None) for a in roles.values()}
    root = parse_expression(expr, title, atoms, complete=False)
    require("children" in root, "请用 AND、OR 或 NOT 组合条件")

    def leaves(node):
        if "children" not in node:
            yield node
        else:
            for child in node["children"]:
                yield from leaves(child)

    items = list(leaves(root))
    require(len(items) <= 4, "最多四个不同原子")
    numeric = [n for n in items if n["kind"] == "int"]
    require(len(numeric) <= 2, "最多两个数值条件")
    if len(numeric) == 1 and numeric[0]["id"] == "count":
        maximum = 16
    for atom in items:
        guard = atom.get("requires")
        if guard:
            first = root["children"][0]
            require(root["op"] == "AND" and first["id"] == guard and first.get("target") is True,
                    "最外层 AND 必须先确认" + roles[guard]["name"])
        if atom["kind"] == "int":
            cap = 16 if atom["id"] == "count" else maximum
            require(0 <= atom["target"] <= cap, f'{atom["name"]}须在 0–{cap} {atom["unit"]} 内')
        # Start from explicit synthetic facts, not a precomputed decision.
        atom["value"] = atom["target"]
    root.update(generic=True, maximum=maximum)
    return dict(v=1, key="custom_" + hashlib.sha256(title.encode()).hexdigest()[:16],
                title=title, scope=list(scope), root=root, maximum=maximum, generic=True,
                intro="自定义教学组合。初始输入取比较值，仅核验特征逻辑，不代表真实记录或业务结论。")


def inline_rule(expr):
    """Retain reviewed lessons and allow new names over reviewed atoms."""
    require(0 < len(expr) <= 1024, "表达式须为 1–1024 字符")
    match = re.match(r"\s*\(\s*([^\s()]+)", expr)
    catalog = registry()
    keys = [k for k, spec in catalog.items() if match and spec[0] == match[1]]
    require(match, "缺少规则标题")
    if not keys:
        return compose(expr, match[1], catalog)
    require(len(keys) == 1, "需要唯一登记的业务规则名称，请从模板选择")
    key = keys[0]
    baseline = load(key)
    # Do not splice arbitrary text into the trusted Org metadata or evidence tables.
    require(re.fullmatch(r"[\s()\u4e00-\u9fffA-Za-z0-9<>=]+", expr), "受限表达式含非法字符")
    source = SOURCE.with_name(key + ".org").read_text("utf8")
    source = re.sub(r"(?ms)(^#\+begin_src lisp :eval never\n).*?(^#\+end_src$)",
                    lambda m: m[1] + expr.strip() + "\n" + m[2], source)
    rule = compile_rule(source, key, catalog=catalog)
    require(layout(views(rule)[1])[1] == layout(views(baseline)[1])[1],
            "逻辑结构与审核图不一致，请先登记新规则")
    if rule["root"] != baseline["root"]:
        rule["intro"] = "自定义教学阈值。调整输入，对照各节点及边界反例。命中仅表示满足当前条件。"
    return rule


def label(node):
    if "children" in node:
        return node["op"]
    return f'{node["name"]} {node["op"]} {json.dumps(node["target"])}'


def views(rule):
    diagram = ["@startwbs", "!include style-ink-and-signal.puml"]
    def visit(node, depth):
        text = label(node)
        diagram.append("*" * depth + " " + text)
        children = [visit(child, depth + 1) for child in node.get("children", [])]
        suffix = "".join("\n" + "  "*depth + item[0] for item in children)
        branch = "<ul>" + "".join(item[1] for item in children) + "</ul>" if children else ""
        prefix = node["op"] + " " + node["name"] + " " + json.dumps(node["target"]) if not children else text
        return f"({prefix}{suffix})", f'<li data-node="{node["id"]}">{html.escape(text)}{branch}</li>'

    title = rule["title"]
    expr, tree = visit(rule["root"], 1)
    lisp = f"({title}\n  " + expr.replace("\n", "\n  ") + ")"
    diagram.append("@endwbs")
    puml = "\n".join(diagram)
    return lisp, puml, tree


STYLE = "style-ink-and-signal.puml"


def layout(puml):
    # Reserve five digits so changing a teaching parameter never needs Java.
    slots = iter(("50000", "50001"))
    template = re.sub(r"(?m)([<>]=? )\d+$", lambda m: m[1] + next(slots), puml)
    style = SOURCE.with_name(STYLE).read_text("utf8")
    return template, hashlib.sha256((template + "\n" + style).encode()).hexdigest()


def artwork(key, puml):
    source, digest = layout(puml)
    if key.startswith("custom_"):
        # The standalone publisher also loads this module directly by file path.
        import importlib.util
        spec = importlib.util.spec_from_file_location("render_rule_diagrams", Path(__file__).with_name("render_rule_diagrams.py"))
        renderer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(renderer)
        data = renderer.automatic(source, digest, SOURCE.with_name(STYLE))
    else:
        path = SOURCE.with_name(key + ".wbs.json")
        if not path.is_file():
            # A second lesson may reuse a previously approved diagram verbatim.
            path = next((p for p in sorted(SOURCE.parent.glob("*.wbs.json"))
                         if json.loads(p.read_text("utf8")).get("digest") == digest), None)
            require(path is not None, "缺少布局，请运行 tools/render_rule_diagrams.py")
        data = json.loads(path.read_text("utf8"))
    require(data["digest"] == digest, "图形已过期，请运行 tools/render_rule_diagrams.py")
    targets = {str(50000+i): value for i, value in enumerate(re.findall(r"[<>]=? (\d+)", puml))}
    parts = []
    for theme in ("light", "dark"):
        bounds, shapes = data["images"][theme]
        require(re.fullmatch(r"[0-9 .]+", bounds), "画布尺寸错误")
        parts.append(f'<svg class="rl-{theme}" viewBox="{bounds}" role="img" aria-label="规则逻辑树">')
        for tag, attrs, text in shapes:
            require(tag in ("line", "rect", "text"), "非法图元")
            options = ""
            for name, value in attrs.items():
                require(name in ("x", "y", "x1", "x2", "y1", "y2", "width", "height", "rx", "ry", "fill",
                                 "style", "font-family", "font-weight", "font-size", "lengthAdjust", "textLength")
                        and re.fullmatch(r"[-a-zA-Z0-9 #.;:,]+", value), "非法图形属性")
                if text in targets and name in ("lengthAdjust", "textLength"):
                    continue
                options += f' {name}="{value}"'
            if tag == "text" and text in targets:
                options += ' data-threshold=""'
                if text == "50001":
                    options = options.replace('data-threshold', 'data-count-target')
                text = targets[text]
            parts.append(f'<{tag}{options}>{html.escape(text)}</{tag}>')
        parts.append("</svg>")
    return "".join(parts)


def render(rule):
    lisp, puml, tree = views(rule)
    key, title = rule["key"], rule["title"]
    payload = html.escape(json.dumps(rule, ensure_ascii=False))

    def block(lang, name, source):
        return (f'<details class="rl-code" open><summary>{name}</summary>'
                f'<pre><code class="language-{lang}">{html.escape(source)}</code></pre></details>')

    history = ""
    if "timeline" in rule:
        rows = []
        for case, events in rule["timeline"]["cases"].items():
            sequence = " → ".join(f"12 月 {day} 日{state}" for day, state in events)
            rows.append(f"<li>案件 {case} · {sequence}</li>")
        history = '<ul class="rl-history">' + "".join(rows) + "</ul>"
    return f"""<section id="lab-{key}" class="rule-lab" data-rule="{payload}" aria-label="{title}">
<strong>{title} · 模拟教学</strong>
<p>{html.escape(rule["intro"])}</p>{history}
<div class="rule-tree"><ul>{tree}</ul></div>
{block("lisp", "规则定义 · Lisp", lisp)}
<figure class="rl-figure"><figcaption>规则结构 · PlantUML</figcaption>{artwork(key, puml)}</figure>
{block("plantuml", "图形源码 · PlantUML", puml)}
</section>"""


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["--template"]:
        print(template(sys.argv[2]))
    elif sys.argv[1:2] == ["--preview"]:
        from museum_pipeline import metadata
        from rule_preview import preview
        meta = metadata(sys.stdin.read())
        line = int(sys.argv[2]) - 1
        choices = [rule for start, rule in meta.get("_rules", [])
                   if start <= line <= meta.get("_inline", {}).get(start, -1)]
        require(len(choices) == 1, "光标须位于交互式 Lisp 代码块")
        print(preview(choices[0]))
    elif sys.argv[1:] == ["--list"]:
        for key, (title, *_) in registry().items():
            print(key + "\t" + title)
    else:
        rule = load(sys.argv[1])
        if ("window" in rule or "sequence" in rule) and sys.argv[2:] == ["--article"]:
            from museum_pipeline import metadata
            article = sys.stdin.read() + "\n\n#+MUSEUM_RULE: " + rule["key"] + "\n"
            rule = metadata(article)["_rules"][-1][1]
        print(render(rule))
