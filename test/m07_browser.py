"""Compare the exported M07 article with independent DuckDB interval aggregation."""
import os
import sys
import duckdb
from playwright.sync_api import sync_playwright

cases = duckdb.sql("""
WITH flow(t,v) AS (VALUES (599,10),(600,20),(659,30),(660,40)),
params AS (
 SELECT s,w,a,n FROM range(599,602) AS starts(s)
 CROSS JOIN (VALUES (1),(2),(59),(60),(61),(120)) AS widths(w)
 CROSS JOIN (VALUES (1),(50),(51),(100)) AS amounts(a)
 CROSS JOIN (VALUES (1),(2),(3),(4)) AS counts(n)
)
SELECT s,w,a,n,coalesce(sum(v),0),count(v),coalesce(sum(v),0)>=a AND count(v)>=n
FROM params LEFT JOIN flow ON t>=s AND t<s+w AND v>0
GROUP BY s,w,a,n ORDER BY s,w,a,n
""").fetchall()
assert len(cases) == 288
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv('MUSEUM_TEST_CHROMIUM') or None)
    page = browser.new_page(viewport={'width':1600, 'height':2200})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(sys.argv[1])
    lab = page.locator('#lab-m07')
    status = lab.locator('[role=status]')
    status.wait_for(timeout=5000)
    totals = lab.locator('.rule-tree > span')
    assert totals.inner_text() == '共 2 笔流入，合计 50 USDT。'
    assert page.locator('script[src$="/rule.js"]').count() == 1
    assert page.locator('.rule-lab').count() == 4
    lab.get_by_text('后移 1 分钟').click()
    assert totals.inner_text() == '共 2 笔流入，合计 70 USDT。'
    lab.get_by_text('重置').click()
    actual = lab.evaluate("""(lab, rows) => {
      const $ = selector => lab.querySelector(selector)
      const controls = lab.querySelectorAll('input[type=number]')
      const buttons = lab.querySelectorAll('.rl-panel button')
      let current=600
      function set(input, value) {
        input.value = value
        input.dispatchEvent(new Event('input'))
      }
      return rows.map(([start, width, amount, count]) => {
        if (start !== current) buttons[start < current ? 0 : 1].click()
        current=start
        set($('input[type=range]'),width)
        set(controls[4], amount)
        set(controls[5], count)
        return [$('.rule-tree > span').textContent, $('[role=status]').textContent,
          $('[data-threshold]').textContent,$('[data-count-target]').textContent]
      })
    }""", cases)
    for row, got in zip(cases, actual, strict=True):
        start, width, amount, count, total, number, hit = row
        assert got == [f'共 {number} 笔流入，合计 {total} USDT。', '命中规则' if hit else '未命中规则',
                       str(amount),str(count)], (row,got)
    lab.get_by_text('重置').click()
    nums = lab.locator('input[type=number]')
    nums.first.fill('')
    assert '合计 50' in totals.inner_text()
    nums.nth(1).fill('-10')
    assert '1 笔流入，合计 30' in totals.inner_text()
    nums.nth(2).fill('0')
    assert '0 笔流入，合计 0' in totals.inner_text()
    nums.nth(1).fill('')
    assert '未知' in status.inner_text()
    nums.nth(1).fill('50001')
    assert status.inner_text() == '暂停判断'
    lab.get_by_text('重置').click()
    nums.last.fill('3')
    assert status.inner_text() == '未命中规则'
    assert '窗口流入笔数 3' in lab.locator('code').first.text_content()
    assert '窗口流入笔数 >= 3' in lab.locator('code').last.text_content()
    for theme in ['light','dark']:
        page.emulate_media(color_scheme=theme)
        lab.locator('svg.rl-'+theme).wait_for(state='visible')
        assert lab.locator('svg:visible [data-count-target]').text_content() == '3'
        lab.evaluate("x => x.scrollIntoView({block:'center',behavior:'instant'})")
        page.wait_for_timeout(350)
        lab.screenshot(path='output/m07-'+theme+'.png')
    assert page.locator('#lab-m10 [role=status]').inner_text() == '命中规则'
    assert page.locator('#lab-m11 [role=status]').inner_text() == '命中规则'
    plain=browser.new_page(java_script_enabled=False)
    plain.goto(sys.argv[1])
    assert plain.locator('#lab-m07 .rule-tree li').count()==3
    assert '09:59/+10' in plain.locator('body').inner_text()
    assert not errors, errors
    print('PASS 288 DuckDB comparisons, time boundaries, signed edits, invalid, unknown, four labs, themes and no JS')
    browser.close()
