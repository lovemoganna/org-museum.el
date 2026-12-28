"""Exercise generated Org Museum V2 lessons in a loopback-only Chromium context."""
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
from threading import Thread
from urllib.parse import urlsplit


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _variable(area, note, case, edit):
    data = case['data']
    fields = area.locator('input[type=number]')
    values = [v for _, score, weight in data['terms'] for v in (score, weight)]
    values.append(data['threshold'])
    _require(fields.count() == len(values), 'missing factor controls')
    for index, v in enumerate(values):
        field = fields.nth(index)
        if edit and field.input_value() != str(v):
            field.fill(str(v))
        _require(field.input_value() == str(v), 'factor not applied')
    total, weight, passed = case['expected']
    # Match JS toFixed(2), including decimal ties represented as binary floats.
    mean = Decimal.from_float(total / weight).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
    text = note.inner_text()
    _require(re.search(fr'^加权均值 {total} ÷ {weight} [≈=] {re.escape(str(mean))}，', text)
             and note.locator('strong').inner_text() == ('达到阈值' if passed else '低于阈值'),
             'weighted result does not match')


def _relation(area, note, case, edit):
    data = case['data']
    unique = area.get_by_role('checkbox')
    if edit:
        unique.set_checked(data['unique'])
    _require(unique.is_checked() == data['unique'], 'cardinality control mismatch')
    nodes, conflicts = case['expected']
    counts = Counter(edge[0] for edge in data['edges'])
    wrong = [key for key, *_ in data['nodes'] if data['unique'] and counts[key] > 1]
    expected = '、'.join(wrong) + ' 超过每个起点一条的限制。' if wrong else '当前关系符合约束。'
    _require(note.inner_text().startswith(f'{nodes} 个实体有出边。')
             and note.locator('strong').inner_text() == expected
             and area.locator('.gl-entity .gl-warning').count() == conflicts,
             'relationship conflict mismatch')


def _shared(area, note, case, edit):
    links = case['data']['links']
    rows = area.locator('.gl-observation')
    _require(rows.count() == len(links), 'wrong observation count')
    seen = set()
    for index, (account, device) in enumerate(links):
        row = rows.nth(index)
        field = row.get_by_role('combobox')
        if edit and field.input_value() != device:
            field.select_option(device)
        _require(row.locator('strong').inner_text() == account and field.input_value() == device,
                 'account or device mismatch')
        duplicate = (account, device) in seen
        _require(row.locator('.gl-warning').inner_text() == ('重复，忽略' if duplicate else ''),
                 'wrong duplicate flag')
        seen.add((account, device))
    # Self-join the observations independently of the JS per-account set intersection.
    pairs = {}
    for a, d in seen:
        for b, other in seen:
            if a < b and d == other:
                pairs.setdefault((a, b), set()).add(d)
    _require([list(p) for p in sorted(pairs)] == case['expected'], 'wrong expected shared pairs')
    _require(area.locator('.gl-match strong').all_text_contents() == [' — '.join(p) for p in sorted(pairs)]
             and area.locator('.gl-match span').all_text_contents() ==
             ['、'.join(sorted(pairs[p])) for p in sorted(pairs)], 'wrong account pairs or evidence')
    _require(note.inner_text().startswith(f'{len(links)} 条记录，去重后 {len(seen)} 条。共 {len(pairs)} 对账户'),
             'wrong shared summary')


def _process(area, note, case, edit):
    steps = case['data']['steps']
    buttons = area.get_by_role('checkbox')
    _require(buttons.count() == len(steps), 'wrong number of process steps')
    for i, (_, enabled) in enumerate(steps):
        item = buttons.nth(i)
        if edit:
            item.set_checked(enabled)
        _require(item.is_checked() == enabled, 'process condition mismatch')
    step = area.get_by_role('button', name='下一步', exact=True)
    count, complete = case['expected']
    for i in range(count):
        _require(step.is_enabled(), 'process stopped early')
        step.click()
        _require(note.inner_text().startswith(f'已完成 {i + 1} / {len(steps)}。'), 'wrong progress')
    ending = '流程结束。' if complete else f'请满足“{steps[count][0]}”的条件再继续。'
    _require(step.is_disabled() and note.inner_text() == f'已完成 {count} / {len(steps)}。' + ending,
             'process endpoint mismatch')


def _decision(area, note, case, edit):
    data = case['data']
    if edit:
        note.get_by_role('button', name='改变证据，再判断').click()
    buttons = area.locator('.gl-actions button')
    _require(area.locator('.gl-facts li').all_text_contents() == data['facts']
             and buttons.all_text_contents() == data['options'], 'facts or options mismatch')
    _require('参考判断：' not in note.inner_text() and data['evidence'] not in note.inner_text(),
             'answer shown before choosing')
    buttons.nth(data['answer']).click()
    text = note.inner_text()
    _require('与参考判断一致。' in text and '参考判断：' + case['expected'] in text
             and data['evidence'] in text and data['condition'] in text,
             'decision feedback mismatch')


def _numbers(area, note, case, edit):
    mean = case['kind'] == 'average'
    values = case['data']['values'] if mean else case['data']['entries']
    fields = area.locator('input[type=number]')
    checks = area.get_by_role('checkbox')
    _require(checks.count() == len(values), 'wrong numeric row count')
    for i, row in enumerate(values):
        checked = row is None if mean else row[2]
        if edit:
            checks.nth(i).set_checked(checked)
        field = fields.nth(i if mean else i+1)
        _require(checks.nth(i).is_checked() == checked and
                 field.is_disabled() == (checked if mean else not checked), 'wrong inclusion state')
        target = row if mean else row[1]
        if target is not None:
            _require(field.input_value() == str(target), 'incorrect numeric input')
    a, b = case['expected']
    text = note.inner_text()
    if mean:
        if b:
            display = Decimal.from_float(a/b).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
            number = format(display, 'f').rstrip('0').rstrip('.')
            symbol = '=' if float(display) == a/b else '≈'
            expected = f'AVG = {a} ÷ {b} {symbol} {number}'
        else:
            expected = 'AVG = NULL'
        _require(note.locator('strong').inner_text() == expected, 'mean mismatch')
        if edit:
            for i in range(len(values)):
                checks.nth(i).check()
            _require(note.locator('strong').inner_text() == 'AVG = NULL', 'empty average must be NULL')
            for i, row in enumerate(values):
                checks.nth(i).set_checked(row is None)
    else:
        _require(f"= {a}，期末记录 {case['data']['closing']}。" in text and
                 note.locator('strong').inner_text() == '差额 ' + ('+' if b > 0 else '') +
                 str(b) + (' · 不一致' if b else ' · 一致'), 'balance mismatch')


CHECKS = dict(variable=_variable, relation=_relation, shared=_shared, process=_process,
              decision=_decision, average=_numbers, balance=_numbers)


def _snapshot(root):
    return root.evaluate("""el => [el.innerText, ...Array.from(el.querySelectorAll(
        'input, select, button'), field => [field.value, field.checked, field.disabled])]""")


def _exercise(page, reader, url, lab, other):
    unit, kind = lab['unit'], lab['kind']
    _require(re.fullmatch('[A-Za-z][A-Za-z0-9-]{0,63}', unit), 'invalid lesson id')
    _require(other['unit'] == unit and other['kind'] == kind and other['expected'] != lab['expected'],
             'counterexample must change the result')
    selector = '#lab-' + unit
    for target in (page, reader):
        target.goto(url + selector, wait_until='domcontentloaded')
        root = target.locator(selector)
        root.wait_for(state='visible')
        _require(json.loads(root.get_attribute('data-museum-lab')) == lab, 'payload mismatch')
    # Without JavaScript the original explanatory paragraph must remain visible.
    root = reader.locator(selector)
    _require(root.evaluate("""el => {
        const p = el.previousElementSibling;
        return p?.tagName === 'P' && p.offsetHeight > 0 && !!p.innerText.trim();
    }"""), 'static explanation missing')
    if kind == 'decision':
        _require(root.locator('details').count() == 2, 'missing static decision scenarios')
        for i, case in enumerate((lab, other)):
            _require(root.locator('ul').nth(i).locator('li').all_text_contents() == case['data']['facts'],
                     'static facts mismatch')
            detail = root.locator('details').nth(i)
            detail.locator('summary').click()
            _require(all(field in detail.inner_text() for field in (
                case['expected'], case['data']['evidence'], case['data']['condition'])),
                'static answer mismatch')
    else:
        _require('启用脚本' in root.inner_text(), 'static hint missing')
    root = page.locator(selector)
    area, note = root.locator('.gl-area'), root.locator('.lab-note')
    area.wait_for(state='visible')
    note.wait_for(state='visible')
    _require(root.locator('.lab-question').inner_text() == lab['question'], 'wrong question')
    reset = root.locator('.lab-heading button')
    initial = _snapshot(root)
    result = dict(unit=unit, kind=kind, no_js=True)
    for key, case in [('baseline', lab), ('counter', other)]:
        if key == 'counter' and kind == 'process':
            reset.click()
        CHECKS[kind](area, note, case, key == 'counter')
        result[key] = note.inner_text()
    if kind == 'decision':
        note.get_by_role('button', name='返回原情境').click()
        _require(_snapshot(root) == initial, 'switching back leaked the answer')
        area.locator('.gl-actions button').nth((lab['data']['answer'] + 1) % len(lab['data']['options'])).click()
        _require('与参考判断不同。' in note.inner_text(), 'wrong answer accepted')
    reset.click()
    _require(_snapshot(root) == initial, 'reset did not restore the baseline')
    return dict(result, reset=True)


def verify(site, jobs):
    """Return JSON-ready browser evidence for every job, raising on the first failure."""
    from playwright.sync_api import sync_playwright

    directory = Path(site).resolve(strict=True)
    _require(directory.is_dir() and jobs, 'expected a built site and at least one job')

    class LocalFiles(SimpleHTTPRequestHandler):
        def __init__(self, *args):
            super().__init__(*args, directory=str(directory))

        def log_message(self, *args):
            pass

        def send_head(self):
            path = Path(self.translate_path(self.path)).resolve()
            if not path.is_relative_to(directory) or not path.is_file():
                self.send_error(404)
                return None
            return super().send_head()

    results = []
    with ThreadingHTTPServer(('127.0.0.1', 0), LocalFiles) as server, sync_playwright() as p:
        origin = f'http://127.0.0.1:{server.server_port}/'
        browser = p.chromium.launch(executable_path=os.getenv('MUSEUM_TEST_CHROMIUM') or None)
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            pages = []
            errors = []
            for enabled in (True, False):
                page = browser.new_page(java_script_enabled=enabled, service_workers='block',
                                        viewport={'width': 1440, 'height': 960})
                page.context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(origin)
                                   else r.abort())
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.set_default_timeout(15000)
                pages.append(page)
            for job in jobs:
                href = job['href']
                path = urlsplit(href)
                _require(not path.scheme and not path.netloc and href == path.path
                         and href.endswith('.html') and '\\' not in href and '..' not in path.path.split('/'),
                         'expected a site-relative HTML path')
                try:
                    proof = _exercise(*pages, origin + href.lstrip('/'), job['lab'], job['other'])
                    _require(not errors, 'JavaScript error: ' + ', '.join(errors))
                    results.append(dict(proof, href=href))
                except Exception as error:
                    raise ValueError(f"{href}#{job['lab']['unit']}: {error}") from error
        finally:
            browser.close()
            server.shutdown()
    return results
