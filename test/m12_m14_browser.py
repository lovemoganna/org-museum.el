"""Check the M12 balance experiment and the separate M14 F3 teaching decision."""
import json
import os
import sys
from itertools import product
from pathlib import Path

import duckdb
from playwright.sync_api import sync_playwright


def exercise(page, org, number):
    section = org.split('* M' + number + ' ', 1)[1].split('\n* ', 1)[0]
    lab = json.loads(section.split('#+MUSEUM_LAB: ')[1].splitlines()[0])
    box = page.locator('#lab-m' + number)
    box.locator('[role=status]').wait_for(timeout=45000)
    assert json.loads(box.get_attribute('data-museum-lab')) == lab
    return box, lab, section


def balance(box, lab, section):
    data = lab['data']
    opening, closing = data['opening'], data['closing']
    entries = data['entries']
    amounts = [v for _, v, _ in entries]
    assert amounts == [50, -20, -2] and all(row[2] for row in entries)
    assert f'期初{opening}; +50,-20,-2费用;期末{closing}。' in section
    assert lab['expected'] == [closing, 0] and '应得到：差额0。' in section
    toggles = box.locator('[type=checkbox]')
    numbers = box.locator('[type=number]')
    status = box.locator('[role=status]')
    assert numbers.evaluate_all('xs=>xs.map(x=>x.valueAsNumber)') == [opening,*amounts,closing]
    with duckdb.connect() as db:
        for flags in product([True,False], repeat=3):
            for i, included in enumerate(flags):
                toggles.nth(i).set_checked(included)
                assert numbers.nth(i+1).is_disabled() != included
            values = [item for pair in zip(amounts, flags) for item in pair]
            end, diff = db.execute("""
                SELECT ? + coalesce(sum(amount) FILTER (WHERE posted), 0) AS ending,
                       ending - ? FROM (VALUES (?,?), (?,?), (?,?)) t(amount, posted)
            """, [opening,closing,*values]).fetchone()
            assert f'= {end}，' in status.inner_text()
            expected = f'{diff:+}' if diff else '0'
            assert status.locator('strong').inner_text() == (
                '差额 ' + expected + (' · 不一致' if diff else ' · 一致'))
    box.get_by_text('重置').click()
    for value in ('', '0.01', '1000001'):
        numbers.nth(3).fill(value)
        assert '整数' in status.inner_text() and '差额' not in status.inner_text()
    numbers.nth(3).fill('-3')
    assert '差额 -1 ' in status.inner_text()
    box.get_by_text('重置').click()
    assert '差额 0 · 一致' in status.inner_text()
    print('PASS M12: 8 inclusion masks vs DuckDB, 3 invalid inputs, fee edit and reset')


def decision(box, lab, section):
    data = lab['data']
    assert 'F1关联E1,E2; F2无证据' in section and 'F3' in lab['question']
    assert data['answer'] == 1 and lab['expected'] == '暂缓确认，追溯原始记录'
    assert box.locator('.gl-facts li').all_text_contents() == data['facts']
    status = box.locator('[role=status]')
    for index, option in enumerate(data['options']):
        assert '参考判断' not in status.inner_text()
        box.get_by_role('button', name=option, exact=True).click()
        text = status.inner_text()
        assert ('与参考判断不同。', '与参考判断一致。')[index] in text
        assert '参考判断：' + lab['expected'] in text
        assert data['evidence'] in text and data['condition'] in text
        assert box.locator('.gl-actions button:disabled').count() == 2
        box.get_by_text('重置').click()
        assert box.locator('.gl-actions button:disabled').count() == 0
    print('PASS M14: F3 both choices, explanation and reset (reference judgment only)')


if __name__ == '__main__':
    url, source = sys.argv[1:]
    org = Path(source).read_text(encoding='utf8')
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('MUSEUM_TEST_CHROMIUM') or None)
        page = browser.new_page()
        page.goto(url, wait_until='domcontentloaded', timeout=90000)
        balance(*exercise(page, org, '12'))
        decision(*exercise(page, org, '14'))
        browser.close()
