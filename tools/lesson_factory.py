"""Generate reviewable lesson patches from explicit Org rules, never publish."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

import museum_pipeline as pipeline
import lesson_semantics

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE / 'skills' / 'interactive-knowledge-engineering'))
import lessons


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf8')


def write_plan(out, result):
    """Keep the human-readable review index beside the complete evidence."""
    write(out/'plan.json', result)
    lines = ['# 语义模型复核', '',
             f"已扫描 {result['scanned']} 篇，识别 {len(result['models'])} 条语义记录。"
             f"本次共有 {len(result['jobs'])} 个候选实验，含原有步骤表和判断分支生成器的结果。",
             '', '| 来源 | 原文与行号 | 命题 | 状态 |', '|---|---|---|---|']
    for model in result['models']:
        topic = model['path'].split('/')[-2]
        anchor = model['anchor'] or '无锚点'
        label = f"{topic} / {anchor} L{model['line']}"
        cells = [model['source'],label,model['hypothesis'],model['status']]
        lines.append('| ' + ' | '.join(s.replace('|','｜').replace('<','＜').replace('>','＞')
                                        .replace('[','［').replace(']','］') for s in cells) + ' |')
    (out/'models.md').write_text('\n'.join(lines)+'\n', encoding='utf8')


def extract(section):
    """Copy conditions and labels verbatim. Do not infer policy from prose."""
    body = [line.strip() for line in section['body']]
    branches = [s for s in body if s.startswith('判断分支：')]
    tables = [i for i, s in enumerate(body) if re.fullmatch(
        r'\|\s*步骤\s*\|\s*(具体操作|操作|调查任务)\s*\|\s*(产出|决策依据)\s*\|', s)]
    if not branches and not tables:
        return None
    context = '\n'.join([section['title'], *body])
    if re.search(r'废止|作废|反例|旧版|旧规定|已失效|错误示范|错误演示|错误示例|不要照做|不再适用', context):
        raise ValueError('包含反例或历史规则，需确认适用范围')
    if tables and re.search(r'并行|任选|可跳过|不分先后|无需按序|不必按序', context):
        raise ValueError('无法确认先后依赖')
    if len(branches) + len(tables) != 1:
        raise ValueError('多个规则，需拆分复核')
    if branches:
        parts = branches[0].removeprefix('判断分支：').removesuffix('。').split('；')
        if not 2 <= len(parts) <= 6 or any(s.count('时，') != 1 for s in parts):
            raise ValueError('条件和结论不能逐条对应')
        pairs = [s.split('时，') for s in parts]
        facts, choices = zip(*pairs)
        if len(set(facts)) != len(facts) or len(set(choices)) != len(choices):
            raise ValueError('条件或结论重复')

        def scenario(i):
            return dict(facts=[facts[i]], answer=i, evidence=f'题设满足「{facts[i]}」这一条件。',
                        condition='只复现本节判断分支。未给出的事实不作推断。')
        return dict(kind='decision', question='按本节的判断分支，当前事实对应哪一步？',
                    data=dict(options=list(choices), **scenario(0)), counter=scenario(1)), branches
    index = tables[0]
    rows = []
    for pos, s in enumerate(body[index+1:], index+1):
        if not s.startswith('|'):
            if any(row.startswith('|') for row in body[pos+1:]):
                raise ValueError('存在分离的表格或续表')
            break
        if not rows and re.fullmatch(r'\|[-+]+\|', s):
            continue
        fields = [x.strip() for x in s[1:-1].split('|')]
        if (not s.endswith('|') or len(fields) != 3 or not all(fields)
                or not re.fullmatch(str(len(rows)+1) + r'\.\s+.+', fields[0])):
            raise ValueError('步骤表缺列或编号不连续')
        rows.append(fields)
    if not 3 <= len(rows) <= 12 or len(set(r[1] for r in rows)) != len(rows):
        raise ValueError('需要 3 至 12 个不同步骤')
    return dict(kind='process', question='按表中顺序模拟。第二步未完成时，后面的步骤能完成吗？',
                data=dict(steps=[[row[1], i != 1] for i, row in enumerate(rows)])), rows


def make_job(record, section, extracted):
    draft, evidence = extracted
    draft.update(v=2, unit=section['anchor'])
    baseline, other = [json.loads(line.split(': ', 1)[1]) for line in lessons.pair(draft, pipeline)]
    if draft['kind'] == 'decision':
        baseline['counter'] = dict(draft['counter'], expected=other['expected'])
        hint = '先根据给出的事实选择，再切换情境。对照本节原文，找出导致判断改变的条件。'
    else:
        hint = {
            'average':'按上面的样本推演 AVG。先预测把 NULL 改为 0 会发生什么，再切换空值。这里按规则计算，不执行原文 SQL。',
            'variable':'按样本推演加权平均。阈值仅用于练习，不执行原文 SQL。',
            'balance':'先核对期初和期末，再取消计入最后一笔费用。差额按推算期末减去期末记录计算。',
            'shared':'修改一条设备记录，观察共享账户对。重复记录只计算一次，共享设备不能证明账户属于同一个人。',
            'process':'这里假设每一步都依赖上一步。先预测停在哪一步，再补齐条件重试。只模拟表中顺序。',
        }[draft['kind']]
    payload = json.dumps(baseline, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    pipeline.parse_lab(payload)
    return dict(path=record['path'], href=record['href'], wiki=record['wiki'],
                line=section['line'], anchor=section['anchor'], evidence=evidence,
                lab=baseline, other=other, hint=hint)


def plan(root):
    jobs, review, models = [], [], []
    rows = lessons.scan(root, pipeline)
    for row in rows:
        text = (root / row['path']).read_text('utf-8-sig')
        seen = set()
        for section in lessons.leaves(text):
            anchor = section['anchor']
            try:
                model, inferred = lesson_semantics.analyze(section)
                if model:
                    model.update(path=row['path'], line=section['line'], anchor=anchor,
                                 status='已有实验' if section['active'] else '待复核')
                    models.append(model)
                if section['active']:
                    continue
                legacy = extract(section)
                if legacy and inferred:
                    raise ValueError('同一小节存在不同规则，需要拆分')
                extracted = legacy or inferred
                if not extracted:
                    continue
                if not lessons.NORMAL.fullmatch(anchor):
                    raise ValueError('需要已有的合法 CUSTOM_ID')
                if text.count(':CUSTOM_ID: ' + anchor + '\n') != 1:
                    raise ValueError('锚点不唯一或格式需复核')
                if extracted[0]['kind'] in seen:
                    raise ValueError('本篇已有同类候选，先核实新增教学价值')
                jobs.append(make_job(row, section, extracted))
                if model:
                    model['status'] = '候选'
                seen.add(extracted[0]['kind'])
            except (ValueError, pipeline.Invalid) as error:
                review.append(dict(path=row['path'], line=section['line'], reason=str(error)))
    return dict(scanned=len(rows), candidates=rows, jobs=jobs, review=review, models=models)


def render(original, jobs):
    """Insert only complete new lines. Preserve the original BOM and line endings."""
    lines = original.splitlines(keepends=True)
    newline = b'\r\n' if b'\r\n' in original else b'\n'
    for job in sorted(jobs, key=lambda j: -j['line']):
        start = job['line']
        end = next((i for i in range(start, len(lines)) if re.match(rb'^\*+\s', lines[i])), len(lines))
        markers = [line.strip().lower() for line in lines[start:end]
                   if re.search(rb'^\s*#\+(?:begin|end)_', line, re.I)]
        if markers and (markers != [b'#+begin_src sql', b'#+end_src']
                        or job['lab']['kind'] not in ('average','variable')):
            raise ValueError('只允许已识别的单个静态 SQL 样本块')
        payload = json.dumps(job['lab'], ensure_ascii=False, separators=(',', ':'), allow_nan=False)
        block = '#+MUSEUM_LAB: ' + payload + '\n\n' + job['hint'] + '\n\n'
        if lines[end-1].strip():
            block = ('\n' if lines[end-1].endswith(b'\n') else '\n\n') + block
        lines.insert(end, block.encode().replace(b'\n', newline))
    result = b''.join(lines)
    meta = pipeline.metadata(result.decode('utf-8-sig'))
    if not all(job['lab'] in meta.get('_labs', []) for job in jobs):
        raise ValueError('声明未绑定原章节')
    return result


def stage(source, out):
    result = plan(source)
    write_plan(out, result)
    jobs = result['jobs']
    if not jobs:
        raise ValueError('没有可自动生成的实验，见 plan.json')
    for path in sorted({job['path'] for job in jobs}):
        file = source/path
        file.write_bytes(render(file.read_bytes(), [j for j in jobs if j['path'] == path]))
    pipeline.validate(source)
    return jobs


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def head(root):
    return pipeline.git(root, 'rev-parse', 'HEAD')


def clean(root):
    require(not pipeline.git(root, 'status', '--porcelain', '--untracked-files=no'),
            '请先保存受版本管理的改动，再从确定的提交生成')
    require(not pipeline.git(root, 'ls-files', '--others', '--', 'notes', 'note-assets'),
            '发现未提交的笔记或资源，不能把旧版本当作当前知识源')


def snapshot(root, dest):
    # An independent local checkout, with neither a push URL nor credentials.
    subprocess.run(['git', 'clone', '--local', '--quiet', '--no-hardlinks',
                    '--no-tags', str(root), str(dest)], check=True)
    pipeline.git(dest, 'remote', 'remove', 'origin')
    require(head(dest) == head(root), '源版本发生变化')


def review_status(identity, units, verdict):
    if verdict is None:
        return dict(status='REVIEW_REQUIRED')
    require(isinstance(verdict, dict) and verdict.get('identity') == identity
            and verdict.get('units') == units, '审核未绑定本次版本、补丁与全部候选')
    require(verdict.get('approved') is True and isinstance(verdict.get('reason'), str)
            and verdict['reason'].strip(), '缺少明确审核意见')
    return dict(status='READY_FOR_PR', reason=verdict['reason'])


def gate(root, out, review=None):
    from lesson_integrity import compare_pages
    from lesson_interact import verify
    source, candidate = out/'source', out/'candidate'
    before, after = out/'before', out/'after'
    clean(root)
    clean(source)
    revision = head(root)
    require(head(source) == revision == head(candidate), '基线和候选必须来自当前同一提交')
    computed = plan(source)
    jobs = computed['jobs']
    require(jobs and computed == json.loads((out/'plan.json').read_text('utf8'),
            object_pairs_hook=pipeline.unique_fields),
            '候选清单与当前规则不一致')
    paths = sorted({job['path'] for job in jobs})
    changed = pipeline.git(candidate, 'diff', '--name-only', 'HEAD').splitlines()
    require(sorted(changed) == paths and not pipeline.git(candidate, 'ls-files', '--others', '--exclude-standard'),
            '隔离工作区出现计划外修改')
    for path in paths:
        expected = render((source/path).read_bytes(), [j for j in jobs if j['path'] == path])
        require((candidate/path).read_bytes() == expected, '源文件改动超出计划')
    reports = {}
    for directory, site in [(source,before), (candidate,after)]:
        manifest = json.loads((site/'museum-release.json').read_text('utf8'))
        require(manifest['sourceCommit'] == revision, '导出版本过期')
        records = pipeline.validate(directory)
        require(len(records) == len(manifest['notes']), '导出记录数量不匹配')
        published = {r['path']:r for r in manifest['notes']}
        required_assets = set()
        for record in records:
            require(all(published[record['path']][k] == v for k,v in record.items()), '导出内容绑定不匹配')
            if record['status'] == 'published':
                require((site/record['href']).is_file(), '缺少文章页面')
                meta = pipeline.metadata((directory/record['path']).read_text('utf-8-sig'))
                for lab in meta.get('_labs', []):
                    required_assets.add('labs.css')
                    required_assets.update(
                        ('ui.js','runtime.js','sql.js','worker.js','sql-wasm-inline.js','sql.js.LICENSE')
                        if lab['v'] == 1 else ('general.js','general.css','mount.js'))
        for name in required_assets:
            rel = Path('resources/labs')/name
            require((ENGINE/rel).read_bytes() == (site/rel).read_bytes(), '实验运行时版本不一致')
    for href in sorted(r['href'] for r in records if r['status']=='published'):
        try:
            counts = compare_pages(before/href, after/href)
        except ValueError as error:
            raise ValueError(f'{href}: {error}') from error
        require(counts['added_labs'] == sum(j['href'] == href for j in jobs), '新增声明数量不符')
        reports[href] = counts
    proof = verify(after, jobs)
    require(len(proof) == len(jobs), '浏览器验收未覆盖全部候选')
    patch = pipeline.git(candidate, 'diff', '--binary', 'HEAD', '--', *paths, binary=True)
    require(bool(patch), '未生成补丁')
    identity = dict(source=revision, patch=digest(patch),
                    pages={href:digest((after/href).read_bytes()) for href in reports},
                    runtime={p.name:digest(p.read_bytes()) for p in (ENGINE/'resources/labs').iterdir()
                             if p.suffix in ('.js','.css')})
    units = [j['wiki'] + '#' + j['anchor'] for j in jobs]
    # Decisions about teaching value belong to a reviewer, never the generator.
    verdict = None if review is None else json.loads(
        review.read_text('utf-8-sig'), object_pairs_hook=pipeline.unique_fields)
    report = dict(identity=identity, units=units, source_checks=reports, browser=proof,
                  **review_status(identity, units, verdict))
    clean(root)
    require(head(root) == revision, '验收期间源版本发生变化')
    (out/'review.patch').write_bytes(patch)
    write(out/'review-template.json', dict(identity=identity, units=units, approved=False, reason=''))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['plan','run','check'])
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--emacs', default='emacs')
    parser.add_argument('--review', type=Path)
    args = parser.parse_args()
    root, out = args.root.resolve(), args.output.resolve()
    if out.is_relative_to(root) or (args.review and args.action != 'check'):
        parser.error('请使用知识库之外的输出目录，审核只用于 check')
    if args.action == 'check':
        if not out.is_dir() or not any((out/name).is_file() for name in ['plan.json','status.json']):
            parser.error('请指定由本工具生成的验收目录')
    else:
        out.mkdir(parents=True, exist_ok=False)
    status = out/'status.json'
    write(status, dict(status='BLOCKED', reason='验收尚未完成'))
    try:
        if args.action == 'plan':
            result = plan(root)
            write_plan(out, result)
            report = dict(status='PLAN_ONLY', scanned=result['scanned'], generated=len(result['jobs']))
        else:
            if args.action == 'check':
                require((out/'plan.json').is_file(), '缺少上一轮的 plan.json')
            if args.action == 'run':
                clean(root)
                snapshot(root, out/'source')
                snapshot(root, out/'candidate')
                stage(out/'candidate', out)
                for src, site in [('source','before'), ('candidate','after')]:
                    pipeline.build(out/src, ENGINE, out/site, args.emacs)
            report = gate(root, out, args.review)
    except Exception as error:
        write(status, dict(status='BLOCKED', reason=str(error)))
        raise
    write(status, report)
    print(report['status'], status)


if __name__ == '__main__':
    main()
