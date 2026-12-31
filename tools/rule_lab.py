"""Closed, non-evaluating parser for the curated Org teaching registry."""
import html
import json
from pathlib import Path
import re

SOURCE = Path(__file__).resolve().parents[1] / "resources/labs/withdrawal.org"
SCOPE = ["账户", "本次提币", "申请时点", "同账户同申请的登录会话与提币记录"]
# Approved references constrain the relation and measurement, never the predicate.
ROLES = {"device": ("新设备登录", "模拟登录会话", "当前设备此前未登录该账户"), "ip": ("新IP登录", "模拟登录会话", "当前IP此前未登录该账户"),
         "amount": ("最近24小时提币金额", "模拟提币申请", "过去24小时申请总额，含本次，左开右闭"), "address": ("提币地址首次使用", "模拟提币申请", "该账户此前未向此地址申请提币")}


REGISTRY = {
    "withdrawal": ("异常提币模式", SCOPE, ROLES,
                   "同一账户的一次提币申请。试把首次地址改为否，再将新 IP 改为是。历史不完整时选未知。命中只表示满足条件，不能据此认定欺诈。"),
    "m10": ("事件金额阈值",
            ["事件", "事件×规则版本", "事件发生时", "固定教学版本 V1，事件币种与规则币种匹配后才比较金额"],
            {"currency": ("币种一致", "M10 · Event 与 Rule", "事件币种与规则币种 USDT 相同"),
             "amount": ("事件金额", "M10 · Event", "仅取同币种事件金额，空值不补零")},
            "M10 · 固定规则版本 V1。把 100 改成 99，再清空金额。切换为异币种时不换算，不参与金额比较。未命中不代表安全。"),
}


def require(ok, reason):
    if not ok:
        raise ValueError("规则实验：" + reason)


def literal(value, kind):
    if kind == "bool":
        require(value in ("true", "false"), "布尔值只能为 true 或 false")
        return value == "true"
    require(re.fullmatch(r"0|[1-9][0-9]{0,4}", value) and int(value) <= 50000, "金额须为 0–50000 整数")
    return int(value)


def compile_rule(source, ref="withdrawal"):
    def header(name):
        lines = re.findall(r"^#\+" + name + r": (.+)$", source, re.M)
        require(len(lines) == 1, name)
        return lines[0]

    title = header("TITLE")
    expected_title, expected_scope, roles, intro = REGISTRY[ref]
    require(header("VERSION") == "1" and title == expected_title, "名称或版本不支持")
    scope = header("SCOPE").split(" | ")
    require(scope == expected_scope, "没有登记的组合依据")
    atoms = {}
    rows = [line for line in source.splitlines() if line.strip().startswith("|")]
    require(len(rows) == len(roles)+1, "登记表缺行或多行")
    for line in rows[1:]:
        fields = [x.strip() for x in line.strip().split("|")[1:-1]]
        require(len(fields) == 10, "原子表列数错误")
        key, name, kind, unit, subject, grain, time, origin, meaning, sample = fields
        require(roles.get(key) == (name, origin, meaning) and name not in atoms, "原子、来源或定义无效")
        require([subject, grain, time] == scope[:3], f"{name} 主体、粒度或时间不一致")
        require((kind, unit) == (("int", "USDT") if key == "amount" else ("bool", "-")), f"{name} 类型或单位错误")
        atoms[name] = dict(id=key, name=name, kind=kind, unit=unit, origin=origin, meaning=meaning,
                           value=None if sample == "unknown" else literal(sample, kind))
    blocks = re.findall(r"^#\+begin_src lisp :eval never\n(.*?)^#\+end_src$", source, re.M | re.S)
    require(len(blocks) == 1 and len(blocks[0]) <= 1024, "需要一个受限 Lisp 块")
    tokens = re.findall(r"[^()\s]+|[()]", blocks[0])[::-1]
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
            require(op == "=" or (op == ">=" and atom["kind"] == "int"), f"{name} 不支持 {op}")
            node = dict(op=op, target=literal(take(), atom["kind"]), **atom)
        take(")")
        return node

    take("(")
    take(title)
    root = parse(1)
    take(")")
    require(not tokens and used == set(atoms), "多余内容或缺少必要原子")
    # A changed rule must still explain the registered counterexamples.
    def check(node, facts):
        op = node["op"]
        if "children" in node:
            values = [check(child, facts) for child in node["children"]]
            return {"OR": any(values), "AND": all(values), "NOT": not values[0]}[op]
        actual = facts[node["id"]]
        return actual == node["target"] if op == "=" else actual >= node["target"]

    def threshold(node):
        if node["id"] == "amount":
            return node["target"]
        return next((v for c in node.get("children", []) if (v := threshold(c)) is not None), None)

    limit = threshold(root)
    rule = dict(v=1, title=title, scope=scope, root=root, key=ref, intro=intro, maximum=50000)
    if ref == "m10":
        require(limit <= 500, "M10 教学范围为 0–500")
        for matching, delta, expected in [(True, -1, False), (True, 0, True), (True, 1, True), (False, 1, False)]:
            require(check(root, dict(currency=matching, amount=limit + delta)) == expected, "M10 反例失败")
        require(root["op"] == "AND" and [c["id"] for c in root["children"]] == ["currency", "amount"],
                "M10 须先核对币种")
        root["children"][1]["requires"] = "currency"
        require(atoms["事件金额"]["value"] is None or atoms["事件金额"]["value"] <= 500, "金额超出教学范围")
        rule["maximum"] = 500
        return rule
    for device, delta, ip, address, expected in (
            (True, 0, False, True, True), (True, 0, True, False, True),
            (True, 1, True, True, True), (False, 0, True, True, False),
            (True, -1, True, True, False), (True, 0, False, False, False)):
        facts = dict(device=device, amount=limit + delta, ip=ip, address=address)
        require(check(root, facts) == expected, f"教学反例不通过 {facts}")
    return rule


def load(key):
    require(key in REGISTRY, "未登记的规则引用")
    return compile_rule(SOURCE.with_name(key + ".org").read_text("utf-8"), key)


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
    import hashlib
    # Reserve five digits so changing a teaching parameter never needs Java.
    template = re.sub(r"(?m)(>= )\d+$", r"\g<1>50000", puml)
    style = SOURCE.with_name(STYLE).read_text("utf8")
    return template, hashlib.sha256((template + "\n" + style).encode()).hexdigest()


def artwork(key, puml):
    _, digest = layout(puml)
    data = json.loads(SOURCE.with_name(key + ".wbs.json").read_text("utf8"))
    require(data["digest"] == digest, "图形已过期，请运行 tools/render_rule_diagrams.py")
    target = re.search(r">= (\d+)", puml)[1]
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
                if text == "50000" and name in ("lengthAdjust", "textLength"):
                    continue
                options += f' {name}="{value}"'
            if tag == "text" and text == "50000":
                options += ' data-threshold=""'
                text = target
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

    return f"""<section id="lab-{key}" class="rule-lab" data-rule="{payload}" aria-label="{title}">
<strong>{title} · 模拟教学</strong>
<p>{html.escape(rule["intro"])}</p>
<div class="rule-tree"><ul>{tree}</ul></div>
{block("lisp", "规则定义 · Lisp", lisp)}
<figure class="rl-figure"><figcaption>规则结构 · PlantUML</figcaption>{artwork(key, puml)}</figure>
{block("plantuml", "图形源码 · PlantUML", puml)}
</section>"""


if __name__ == "__main__":
    import sys
    print(render(load(sys.argv[1])))
