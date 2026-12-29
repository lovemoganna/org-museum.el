"""Read-only Org lesson triage and paired draft verifier. Standard library only."""
import argparse
from collections import Counter
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import re
import sys

# Match an explicit teaching mechanism and a separate, observable signal.
RULES = {
    'variable': ('加权平均|weighted_avg|加权均值', '权重|份数|weighted_avg', '让高值与低值交换权重，检查阈值是否翻转'),
    'relation': ('一对多|多对多|1:N|多对一|一对一|外键', '账户|实体|交易|主键|对象|关联|映射', '改变一条边，核对哪个实体违反基数约束'),
    'process': ('回归|验收|状态更新|执行顺序|前置条件', '阻塞|未通过|回滚|停止|退出条件|重试|禁止发布', '让中间一步失败，预测后续动作是否允许'),
    'decision': ('事实|证据|依据|证件|线索', '证据不足|待核验|无法判断|还需|补证|排除|误判|复审|不能确认', '删去一项关键证据，再决定原判断能否成立'),
}
NORMAL = re.compile(r'[a-zA-Z][a-zA-Z0-9-]{0,63}')


def leaves(text):
    """Use only visible prose; skip blocks, drawers and excluded subtrees."""
    block = hidden = drawer = sql = None
    section = None
    for n, line in enumerate(text.splitlines(), 1):
        if block:
            if re.match(r'\s*#\+end_' + re.escape(block) + r'\b', line, re.I):
                if sql is not None and re.fullmatch(r'\s*#\+end_src\s*', line, re.I):
                    section['sql'].append('\n'.join(sql))
                sql = None
                block = None
            elif sql is not None:
                sql.append(line)
            continue
        begin = re.match(r'\s*#\+begin_(\w+)', line, re.I)
        if begin:
            block = begin[1]
            if section and not drawer and re.fullmatch(r'\s*#\+begin_src\s+sql\s*', line, re.I):
                sql = []
            continue
        h = re.match(r'^(\*+)[ \t]+(.+)', line)
        if h:
            depth = len(h[1])
            if hidden and depth > hidden:
                continue
            if section and depth <= section['depth']:
                yield section
            section = drawer = hidden = None
            if re.search(r'^COMMENT\b|:noexport:', h[2], re.I):
                hidden = depth
            else:
                section = dict(depth=depth, line=n, title=h[2], anchor='', body=[], active=False, sql=[])
            continue
        if not section or hidden:
            continue
        if drawer:
            if drawer == 'PROPERTIES' and (anchor := re.fullmatch(r'\s*:CUSTOM_ID:\s*(\S+)\s*', line, re.I)):
                section['anchor'] = anchor[1]
            if line.strip().upper() == ':END:':
                drawer = None
            continue
        if (start := re.fullmatch(r'\s*:([\w-]+):\s*', line)):
            drawer = start[1].upper()
            continue
        if line.lstrip().upper().startswith('#+MUSEUM_LAB:'):
            section['active'] = True
        if not line.lstrip().startswith(('#', ':')):
            section['body'].append(line)
    if section:
        yield section


def candidates(text):
    for s in leaves(text):
        if s['active']:
            continue
        content = s['title'] + '\n' + '\n'.join(s['body'])
        for kind, (mechanism, signal, probe) in RULES.items():
            a = re.search(mechanism, content, re.I)
            b = next((m for m in re.finditer(signal, content, re.I)
                      if a and (m.start() >= a.end() or m.end() <= a.start())), None)
            if not a or not b or a.span() == b.span():
                continue
            example = bool(re.search('样本|例如|案例|举例|示例|测试数据|拿这组数据', content))
            boundary = bool(re.search('不能|例外|失败|反例|相等|缺失|不等于|边界|否则|重复', content))
            if not (example or boundary):
                continue
            yield dict(kind=kind, anchor=s['anchor'], section=s['title'], line=s['line'],
                       matches=[a[0], b[0]], example=example, boundary=boundary,
                       score=2 + example + boundary, probe=probe)


def scan(root, pipeline):
    records = pipeline.validate(root)
    rows = []
    for rec in records:
        if rec['status'] != 'published':
            continue
        text = (root / rec['path']).read_text('utf-8-sig')
        options = sorted(candidates(text), key=lambda x: (
            not bool(NORMAL.fullmatch(x['anchor'])), -x['score'], x['line']))
        active = [s['anchor'] for s in leaves(text) if s['active']]
        best = options[0] if options else {}
        status = ('保留静态' if not options else
                  '复核规则' if NORMAL.fullmatch(best['anchor']) else '先核锚点')
        rows.append(dict(title=rec['title'], wiki=rec['id'], path=rec['path'], href=rec['href'], active=active,
                         score=best.get('score', 0), status=status, options=options))
    return sorted(rows, key=lambda x: (-x['score'], x['status'], x['path']))


def report(rows):
    counts = Counter(row['status'] for row in rows)
    yield '# 正文实验候选清单\n'
    yield f"共 {len(rows)} 篇已发布笔记。已有实验 {sum(len(r['active']) for r in rows)} 个。"
    yield '，'.join(f'{k} {v} 篇' for k, v in counts.items()) + '。\n'
    yield ('每篇优先展示已有合法锚点的候选章节，再按文本信号排序。机制与可观察信号同时出现计 2 分，示例与边界词各加 1 分，'
           '至少有一项加分才列为候选。分数只衡量文本信号，未测量实际学习收益。已有实验章节不重复推荐。'
           '不匹配时保留静态，可能漏掉仅在代码或父章节出现的概念。复核后才可起草，缺少合法锚点时不得改动原 ID。\n')
    yield '|信号分|文章与源行|处理|组件及线索|可证伪的问题|已有实验|'
    yield '|---|---|---|---|---|---|'
    for row in rows:
        op = row['options'][0] if row['options'] else {}
        title = row['title'].replace('|', '｜').replace('[', '［').replace(']', '］')
        source = row['path'] + '#L' + str(op.get('line', 1))
        name = f"[{title}](https://github.com/lovemoganna/org-notes/blob/main/{source})"
        clues = op.get('kind', '') + ' ' + ' / '.join(op.get('matches', []))
        yield f"|{row['score']}|{name}|{row['status']}|{clues}|{op.get('probe','—')}|{', '.join(row['active'])}|"


def expected(kind, d):
    if kind == 'shared':
        import lesson_shared
        return lesson_shared.expected(d)
    if kind == 'average':
        values = [v for v in d['values'] if v is not None]
        return [sum(values),len(values)]
    if kind == 'balance':
        end = d['opening'] + sum(x for _,x,included in d['entries'] if included)
        return [end, end-d['closing']]
    if kind == 'variable':
        total = sum(v*w for _, v, w in d['terms'])
        weight = sum(w for _, _, w in d['terms'])
        return [total, weight, total >= weight*d['threshold']]
    if kind == 'relation':
        counts = Counter(edge[0] for edge in d['edges'])
        return [len(counts), sum(n > 1 for n in counts.values()) if d['unique'] else 0]
    if kind == 'process':
        done = next((i for i, (_, passed) in enumerate(d['steps']) if not passed), len(d['steps']))
        return [done, done == len(d['steps'])]
    if kind == 'decision':
        return d['options'][d['answer']]
    raise ValueError('Unknown kind')


def pair(draft, pipeline):
    """The proposed counterexample may not merely change a correct answer key."""
    kind = draft['kind']
    baseline = {k: v for k, v in draft.items() if k != 'counter'}
    other = deepcopy(baseline)
    data = other['data']
    if kind == 'decision':
        counter = draft.get('counter')
        if type(counter) is not dict or set(counter) != {'facts','answer','evidence','condition'}:
            raise ValueError('Decision counter requires facts, answer, evidence and condition')
        if (not isinstance(counter['facts'], list) or not all(isinstance(f, str) for f in counter['facts'])
                or set(counter['facts']) == set(data['facts'])
                or any(counter[k] == data[k] for k in ('answer','evidence'))):
            raise ValueError('Change the facts, answer and explanation together')
        data.update(counter)
        if data['facts'] == baseline['data']['facts'] or data['options'] != baseline['data']['options']:
            raise ValueError('Change facts but retain choices')
    else:
        if 'counter' in draft:
            raise ValueError('Automatic counterexample required')
        if kind == 'shared':
            import lesson_shared
            other['data'] = data = lesson_shared.counter(data)
        elif kind == 'balance':
            entry = next((row for row in reversed(data['entries']) if row[1]), None)
            if entry is None:
                raise ValueError('No nonzero posting to test')
            entry[2] = not entry[2]
        elif kind == 'average':
            values = data['values']
            if None in values:
                values[values.index(None)] = 0
            else:
                values[-1] = None
        elif kind == 'variable':
            initial = expected(kind, data)[2]
            for row in data['terms']:
                saved = row[1]
                row[1] = 0 if initial else 100
                if expected(kind, data)[2] != initial:
                    break
                row[1] = saved
        elif kind == 'process':
            first = expected(kind, data)[0]
            if first == len(data['steps']):
                first = 0
            data['steps'][first][1] = not data['steps'][first][1]
        elif kind == 'relation':
            data['unique'] = not data['unique']
    lines = []
    for case in (baseline, other):
        case = dict(case, expected=expected(kind, case['data']))
        line = json.dumps(case, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
        pipeline.parse_lab(line)
        lines.append('#+MUSEUM_LAB: ' + line)
    if kind in ('variable', 'relation') and expected(kind, data)[-1] == expected(kind, baseline['data'])[-1]:
        raise ValueError('Counterexample does not change conclusion')
    if kind == 'decision' and expected(kind, data) == expected(kind, baseline['data']):
        raise ValueError('Counterexample does not change conclusion')
    return lines


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--engine', type=Path, default=Path.cwd())
    cmd = p.add_subparsers(dest='action', required=True)
    query = cmd.add_parser('scan')
    query.add_argument('root', type=Path)
    query.add_argument('--json', action='store_true')
    make = cmd.add_parser('draft')
    make.add_argument('input', type=Path)
    make.add_argument('--paired', action='store_true', help='Embed the counterexample in a decision lesson')
    make.add_argument('--compact', action='store_true', help='Omit redundant labels in verified decision drafts')
    args = p.parse_args()
    sys.path.insert(0, str(args.engine.resolve()/'tools'))
    spec = importlib.util.spec_from_file_location('pipeline', args.engine/'tools/museum_pipeline.py')
    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)
    if args.action == 'scan':
        rows = scan(args.root.resolve(), engine)
        print(json.dumps(rows, ensure_ascii=False, indent=2) if args.json else '\n'.join(report(rows)))
    else:
        draft = json.loads(args.input.read_text('utf-8-sig'))
        if args.compact:
            if draft.get('kind') != 'decision' or not hasattr(engine, 'compact_decision'):
                p.error('--compact requires a decision and a compatible publisher')
            draft = engine.parse_lab(json.dumps(draft, ensure_ascii=False, allow_nan=False))
            if 'counter' in draft:
                draft['counter'].pop('expected')
        lines = pair(draft, engine)
        if args.paired:
            original, other = [json.loads(line.split(': ', 1)[1]) for line in lines]
            if original['kind'] != 'decision':
                p.error('--paired requires a decision')
            original['counter'] = {k:v for k,v in other['data'].items() if k != 'options'}
            original['counter']['expected'] = other['expected']
            payload = json.dumps(original, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
            engine.parse_lab(payload)
            lines = ['#+MUSEUM_LAB: ' + payload]
        for line in lines:
            if args.compact:
                lab = json.loads(line.split(': ', 1)[1])
                line = '#+MUSEUM_LAB: ' + json.dumps(engine.compact_decision(lab), ensure_ascii=False,
                                                    separators=(',', ':'), allow_nan=False)
            print(line)


if __name__ == '__main__':
    main()
