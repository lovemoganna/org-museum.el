"""Compare the published M09 shared-device exercise with a DuckDB self join."""
import json
import os
import sys
from itertools import product
from pathlib import Path

import duckdb
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import lesson_shared

sql = """
WITH edges AS (
    SELECT DISTINCT account, device
    FROM (VALUES (?, ?), (?, ?), (?, ?), (?, ?)) t(account, device)
)
SELECT a.account, b.account, string_agg(a.device, '、' ORDER BY a.device)
FROM edges a JOIN edges b ON a.device = b.device AND a.account < b.account
GROUP BY a.account, b.account ORDER BY 1, 2
"""


def check(url, source):
    article = Path(source).read_text(encoding='utf8')
    section = article.split('* M09 ', 1)[1].split('\n* ', 1)[0]
    prose, declaration = section.split('#+MUSEUM_LAB:')
    title, body = prose.split(':END:', 1)
    draft, _ = lesson_shared.extract(dict(title=title.splitlines()[0], body=body.splitlines()))
    lab = json.loads(declaration.splitlines()[0].strip())
    assert draft['data'] == lab['data']
    assert lab['expected'] == lesson_shared.expected(lab['data'])
    links = lab['data']['links']
    accounts, initial = zip(*links)
    devices = sorted(set(initial))
    assert len(links) == 4 and len(devices) == 2
    with sync_playwright() as pw, duckdb.connect() as db:
        browser = pw.chromium.launch(executable_path=os.getenv('MUSEUM_TEST_CHROMIUM') or None)
        page = browser.new_page(viewport={'width': 1600, 'height': 1100})
        page.goto(url, wait_until='domcontentloaded', timeout=90000)
        box = page.locator('#lab-m09')
        inputs = box.locator('select')
        inputs.first.wait_for(timeout=45000)
        assert json.loads(box.get_attribute('data-museum-lab')) == lab
        assert inputs.count() == len(links)
        for choices in product(devices, repeat=len(links)):
            for i, value in enumerate(choices):
                inputs.nth(i).select_option(value)
            rows = list(zip(accounts, choices))
            expected = db.execute(sql, [x for row in rows for x in row]).fetchall()
            got = box.locator('.gl-match').evaluate_all(
                "els => els.map(e => [...e.children].map(x => x.textContent))")
            assert got == [[a + ' — ' + b, d] for a, b, d in expected], (rows, got, expected)
            note = box.locator('[role=status]').inner_text()
            assert f'去重后 {len(set(rows))} 条' in note and f'{len(expected)} 对账户' in note
            assert '不能证明' in note
            marks = box.locator('.gl-warning').all_text_contents()
            assert marks == ['重复，忽略' if row in rows[:i] else '' for i, row in enumerate(rows)]
        box.get_by_role('button', name='重置').click()
        assert tuple(inputs.evaluate_all('els=>els.map(e=>e.value)')) == initial
        assert box.locator('.gl-match strong').all_text_contents() == ['A — B']
        inputs.nth(2).select_option('D1')
        assert box.locator('.gl-match').count() == 3
        box.screenshot(timeout=120000, path='m09-counter.png')
        plain = browser.new_page(java_script_enabled=False)
        plain.goto(url, wait_until='domcontentloaded', timeout=90000)
        assert 'A/D1重复' in plain.locator('#text-m09').inner_text()
        browser.close()
    print('PASS M09: Org, declaration, 16 DuckDB comparisons, evidence, duplicate marks, reset, no JS')


if __name__ == '__main__':
    check(*sys.argv[1:])
