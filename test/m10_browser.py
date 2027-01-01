"""Run against the M10 article URL served over localhost."""
import os
import sys
from itertools import product
from pathlib import Path

import duckdb
from playwright.sync_api import sync_playwright, expect

url = sys.argv[1]
db = duckdb.connect()
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv('MUSEUM_TEST_CHROMIUM') or None)
    context = browser.new_context(viewport={"width": 1600, "height": 2040},
                                  permissions=["clipboard-read", "clipboard-write"])
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(url)
    lab = page.locator('#lab-m10')
    status = lab.locator('[role=status]')
    status.wait_for(timeout=8000)
    assert status.inner_text() == '命中规则'
    assert lab.locator('svg script').count() == 0
    assert lab.locator('input[type=number]').last.input_value() == '100'
    nums = lab.locator('[type=number]')
    currency = lab.locator('select')
    for i, value in product(range(3), (99, 100, 101, None)):
        currency.select_option('0')
        nums.first.fill('' if value is None else str(value))
        currency.select_option(str(i))
        expected = db.execute("""select case when c='USDT' then a>=100
            when c is null then NULL else false end from (values (?,?)) v(c,a)""",
                              [['USDT', 'USDC', None][i], value]).fetchone()[0]
        assert status.inner_text() == {True:'命中规则',False:'未命中规则',None:'未知 · 证据不足'}[expected]
        assert nums.first.is_disabled() == (i != 0)
        if i == 1:
            assert '不适用' in lab.locator('[data-node=amount]').inner_text()
    lab.locator('button').first.click()
    nums.last.fill('101')
    assert status.inner_text() == '未命中规则'
    for idx in range(2):
        code = lab.locator('.rl-code code').nth(idx)
        assert '101' in code.text_content()
        assert code.locator('.hljs-number').count() >= 2
        assert code.locator('.hljs-keyword').first.evaluate(
            '(el) => getComputedStyle(el).color !== getComputedStyle(el.parentElement).color')
        lab.locator('.rl-copy').nth(idx).click()
        expect(lab.locator('.rl-copy').nth(idx)).to_have_text('已复制', timeout=2500)
        assert page.evaluate('navigator.clipboard.readText()').replace('\r\n','\n') == code.text_content()
    for theme in ['light','dark']:
        page.emulate_media(color_scheme=theme)
        page.wait_for_selector('#lab-m10 .rl-' + theme + ':visible')
        assert lab.locator('svg:visible').count() == 1
        assert lab.locator('svg:visible [data-threshold]').text_content() == '101'
        assert lab.locator('svg:visible').evaluate("""svg => {
            const box = svg.viewBox.baseVal
            return [...svg.querySelectorAll('text')].every(t => {
              const b=t.getBBox()
              return b.x>=0 && b.y>=0 && b.x+b.width<=box.width && b.y+b.height<=box.height
            })
        }""")
        page.wait_for_timeout(1700)
        lab.locator('figure').scroll_into_view_if_needed()
        lab.locator('figure').screenshot(path='output/m10-chart-' + theme + '.png')
        lab.evaluate("x => x.scrollIntoView({block:'center',behavior:'instant'})")
        lab.screenshot(path='output/m10-' + theme + '.png')
    lab.locator('button').first.click()
    assert '100' in lab.locator('svg:visible [data-threshold]').text_content()
    plain = browser.new_page(java_script_enabled=False)
    plain.goto(url)
    assert plain.locator('#lab-m10 svg:visible').count() == 1
    assert plain.locator('#lab-m10 .rule-tree li').count() == 3
    assert plain.locator('#lab-m10 code').all_text_contents() == lab.locator('code').all_text_contents()
    assert not errors, errors
    print('PASS M10: 12 DuckDB comparisons, both themes, copy, highlighted code, SVG labels, reset, no JS')
    browser.close()
