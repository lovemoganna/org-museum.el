"""Check rendered M08 matches against an independent DuckDB ranking query."""
import os
import sys
import duckdb
from playwright.sync_api import sync_playwright

rows = duckdb.sql("""
WITH params AS (
 SELECT scenario,extra,w,lim FROM range(4) AS modes(scenario)
 CROSS JOIN (VALUES (599),(600),(601),(629),(630),(631),(632)) d(extra)
 CROSS JOIN (VALUES (599),(600),(601),(629),(630),(631),(660)) times(w)
 CROSS JOIN (VALUES (0),(1),(29),(30),(31),(120)) limits(lim)
), candidates AS (
 SELECT *, 'D1' AS id,600 AS t,'A' AS account,'USDT' AS currency FROM params
 UNION ALL
 SELECT *, 'D2',extra,if(scenario=2,'B','A'),if(scenario=3,'USDC','USDT') FROM params WHERE scenario<>0
), latest AS (
 SELECT * FROM candidates WHERE account='A' AND currency='USDT' AND t<w
 QUALIFY dense_rank() OVER (PARTITION BY scenario,extra,w,lim ORDER BY t DESC)=1
)
SELECT scenario,extra,w,lim,string_agg(id,'、' ORDER BY id),w-max(t),
       coalesce(w-max(t)<=lim,false)
FROM params LEFT JOIN latest USING (scenario,extra,w,lim)
GROUP BY scenario,extra,w,lim ORDER BY scenario,extra,w,lim
""").fetchall()
assert len(rows) == 1176
url = sys.argv[1]
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv('MUSEUM_TEST_CHROMIUM') or None)
    page = browser.new_page(viewport={'width':1600,'height':2200})
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(url, timeout=90000)
    lab = page.locator('#lab-m08')
    status = lab.locator('[role=status]')
    status.wait_for(timeout=6000)
    assert page.locator('script[src$="/rule.js"]').count()==1
    assert '30 分钟' in lab.locator('[data-withdrawal=W1]').inner_text()
    assert lab.locator('[data-withdrawal=W2] b').inner_text() == '未命中'
    assert status.inner_text() == '命中规则'
    actual = lab.evaluate("""(lab, rows) => {
      const $ = s => lab.querySelector(s)
      const mode = $('select')
      const [d1,w1,w2,d2] = lab.querySelectorAll('input[type=time]')
      function set(el, value) {
        if (el.value===String(value)) return
        el.value=value
        el.dispatchEvent(new Event('input'))
      }
      const hhmm = m => [Math.floor(m/60),m%60].map(x=>String(x).padStart(2,'0')).join(':')
      return rows.map(([scenario,extra,w,lim]) => {
        if (mode.selectedIndex!==scenario) {
          mode.selectedIndex=scenario
          mode.dispatchEvent(new Event('change'))
        }
        set(d2,hhmm(extra))
        set(w1,hhmm(w))
        set($('[type=number]'),lim)
        return [$('[data-withdrawal=W1] span').textContent,$('[data-withdrawal=W1] b').textContent,
                $('[role=status]').textContent,$('[data-threshold]').textContent]
      })
    }""", rows)
    for row, got in zip(rows,actual,strict=True):
        scenario,extra,w,lim,ids,minutes,hit = row
        detail = f'{ids} · {minutes} 分钟' if ids else '无前序充值'
        assert got == ['W1 ← '+detail, '命中' if hit else '未命中',
                       '命中规则' if hit else '未命中规则',str(lim)], (row,got)
    lab.get_by_text('重置').click()
    modes = lab.locator('select')
    modes.first.select_option('同账户同币种')
    assert '同刻排除' in lab.inner_text()
    assert 'D2 · 1 分钟' in lab.inner_text()
    modes.last.select_option('W2')
    assert 'D2 最近' in lab.inner_text()
    for theme in ['light','dark']:
        page.emulate_media(color_scheme=theme)
        lab.locator('svg.rl-'+theme).wait_for(state='visible')
        lab.evaluate("x => x.scrollIntoView({block:'center',behavior:'instant'})")
        page.wait_for_timeout(350)
        lab.screenshot(path='output/m08-'+theme+'.png')
    lab.locator('input[type=time]').last.fill('')
    assert status.inner_text().startswith('未知')
    assert '存在前序充值，最近一笔待定' in lab.inner_text()
    assert lab.locator('summary').filter(has_text='存在前序充值').locator('b').inner_text() == '真'
    modes.first.select_option('其他币种')
    assert status.inner_text() == '未命中规则'
    lab.locator('input[type=time]').first.fill('')
    assert status.inner_text().startswith('未知')
    lab.locator('input[type=number]').fill('121')
    assert status.inner_text() == '暂停判断'
    assert lab.locator('div.rl-history').is_hidden()
    lab.get_by_text('重置').click()
    assert status.inner_text()=='命中规则'
    for peer in ['m07','m10','m11']:
        assert page.locator('#lab-'+peer+' [role=status]').inner_text()=='命中规则'
    plain=browser.new_page(java_script_enabled=False)
    plain.goto(url, timeout=90000)
    assert plain.locator('#lab-m08 code').all_text_contents()==lab.locator('code').all_text_contents()
    assert 'D1/A/USDT/10:00' in plain.locator('body').inner_text()
    assert not errors, errors
    print('PASS M08: 1176 DuckDB comparisons, original W1/W2, ties, missing, invalid, reset, themes and no JS')
    browser.close()
