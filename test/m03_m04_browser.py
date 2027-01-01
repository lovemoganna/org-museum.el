"""Check M03 and M04 against the Org source, Chromium and standalone DuckDB."""
import json
import os
import sys
from itertools import product
from pathlib import Path

import duckdb
from playwright.sync_api import expect, sync_playwright


def article(page, text, name):
    section = text.split('* ' + name + ' ', 1)[1].split('\n* ', 1)[0]
    box = page.locator('#lab-' + name.lower())
    box.locator('select').first.wait_for(timeout=45000)
    declaration = json.loads(section.split('#+MUSEUM_LAB:')[1].splitlines()[0])
    assert json.loads(box.get_attribute('data-museum-lab')) == declaration
    sample, answer = [section.split('- ' + key + '：')[1].split('。')[0]
                      for key in ('拿这组数据测试', '应得到')]
    return box, declaration, sample, answer


def mean(db, box, declaration, sample, answer):
    cases = declaration['cases']
    accounts = [[a, c, int(n)] for a, c, n in
                (row.split('/') for row in sample.split('; '))]
    assert accounts == cases[0]['data']['accounts']
    box.locator('details.lab-sql summary').click()
    run = box.get_by_role('button', name='执行 SQL', exact=True)

    def verify(rows):
        result = db.execute("""
            WITH a(id,c,b) AS (VALUES (?,?,?), (?,?,?), (?,?,?)),
                 m AS (SELECT c, avg(b) AS av FROM a GROUP BY c)
            SELECT id, c, b, av, (b > av)::int FROM a JOIN m USING (c) ORDER BY id
        """, [v for row in rows for v in row]).fetchall()
        predicted = [[a, c, str(b), str(int(av)) if av.is_integer() else str(av),
                      '高于' if hit else '等于' if b == av else '低于']
                     for a, c, b, av, hit in result]
        def cells(area):
            return box.locator(area + ' tbody tr').evaluate_all(
                "rs => rs.map(r => Array.from(r.cells, c => c.textContent))")
        assert cells('.lab-prediction') == predicted
        run.click()
        expect(box.locator('.lab-feedback')).to_contain_text('核对通过', timeout=90000)
        assert cells('.lab-actual') == [p[:4] + [str(r[4])] for p, r in zip(predicted, result)]
        return [list(r) for r in result]

    for i, case in enumerate(cases):
        box.get_by_label('场景').select_option(str(i))
        result = verify(case['data']['accounts'])
        assert result == case['expected']
        if not i:
            assert '、'.join(r[0] for r in result if r[4]) == answer
    box.get_by_role('button', name='重置').click()
    amount = box.get_by_label('C 余额')
    amount.fill('900')
    accounts[2][2] = 900
    assert verify(accounts)[1][4] == 1
    box.get_by_label('C 币种').select_option('USDT')
    accounts[2][1] = 'USDT'
    assert verify(accounts)[1][3:] == [400, 0]
    for invalid in ['', '-1', '1.5', '1000000']:
        amount.fill(invalid)
        assert run.is_disabled() and not box.locator('.lab-prediction table').count()
    box.get_by_role('button', name='重置').click()
    assert amount.input_value() == '50'
    print('PASS M03: 5 native DuckDB vs prediction vs DuckDB-Wasm checks, 4 invalid edits, reset')


def relation(db, box, declaration, sample, answer):
    ids, txs = sample.split('; ')
    accounts = ids.split(',')
    events = [tx.split('/') for tx in txs.split(',')]
    data = declaration['data']
    names = {key: label for key, label, _ in data['nodes']}
    for (start, _, end), (tx, account, amount) in zip(data['edges'], events, strict=True):
        assert start == account and names[end] == '交易 ' + tx
        assert [end, names[end], '金额 ' + amount] in data['nodes']
    for starts in product(accounts, repeat=2):
        for i, account in enumerate(starts, 1):
            box.get_by_label(f'关系 {i} 起点').select_option(account)
        result = db.execute("""
            WITH a(id) AS (VALUES (?), (?)), t(tx_id,id) AS (VALUES (?,?), (?,?))
            SELECT a.id, count(tx_id), count(*) FROM a LEFT JOIN t USING (id)
            GROUP BY a.id ORDER BY a.id
        """, [*accounts, events[0][0], starts[0], events[1][0], starts[1]]).fetchall()
        for account, count, total in result:
            entity = box.locator('.gl-entity').filter(has_text='账户 ' + account)
            assert f'{count} 条出边' in entity.inner_text()
            if not count:
                assert total == 1
        if starts == tuple(row[1] for row in events):
            assert '; '.join(f'{a}={count}笔' for a, count, _ in result) == answer
            assert declaration['expected'] == [sum(count > 0 for _, count, _ in result), 0]
    box.get_by_role('button', name='重置').click()
    assert '2 条出边' in box.locator('.gl-entity').first.inner_text()
    box.get_by_role('button', name='复制关系').first.click()
    assert '3 条出边' in box.locator('.gl-entity').first.inner_text()
    targets = box.locator('select[aria-label$="终点"]').evaluate_all('els => els.map(el => el.value)')
    assert len(targets) == 3 and len(set(targets)) == 2
    box.get_by_role('button', name='重置').click()
    print('PASS M04: 4 valid endpoint assignments vs LEFT JOIN COUNT(tx_id), COUNT(*) counterexample, reset')


if __name__ == '__main__':
    url, source = sys.argv[1:]
    text = Path(source).read_text(encoding='utf8')
    with sync_playwright() as pw, duckdb.connect() as db:
        browser = pw.chromium.launch(executable_path=os.getenv('MUSEUM_TEST_CHROMIUM') or None)
        page = browser.new_page(viewport={'width': 1600, 'height': 1100})
        page.goto(url, wait_until='domcontentloaded', timeout=90000)
        relation(db, *article(page, text, 'M04'))
        mean(db, *article(page, text, 'M03'))
        browser.close()
