"""Compare the exported M11 UI with an independent DuckDB as-of query."""
from itertools import product
import os
import sys

import duckdb
from playwright.sync_api import sync_playwright

url = sys.argv[1]
rows = duckdb.sql("""
WITH events(id, d, status) AS (VALUES
  ('A',1,'open'),('B',1,'open'),('B',2,'closed'),('B',9,'reopened')),
snapshot AS (
  SELECT id, d, status, obs, policy
  FROM events CROSS JOIN range(1,32) t(obs) CROSS JOIN range(4) p(policy)
  WHERE d<=obs AND (status!='reopened' OR policy!=0)
  QUALIFY row_number() OVER(PARTITION BY id, obs, policy ORDER BY d DESC)=1
), clocks AS (
  SELECT *, CASE WHEN status='closed' OR (status='reopened' AND policy=1) THEN NULL
    WHEN status='reopened' AND policy=2 THEN d ELSE 1 END AS start_day
  FROM snapshot
)
SELECT id, obs, policy, threshold, status, obs-start_day AS age,
       status!='closed' AND obs-start_day>threshold AS hit
FROM clocks CROSS JOIN (VALUES (0),(7),(30)) v(threshold)
ORDER BY threshold,policy,obs,id
""").fetchall()
assert len(rows) == 744

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv('MUSEUM_TEST_CHROMIUM') or None)
    page = browser.new_page(viewport={'width':1600, 'height':2100})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    lab = page.locator('#lab-m11')
    peer = page.locator('#lab-m10')
    status = lab.locator('[role=status]')
    status.wait_for(timeout=6000)
    assert page.locator('script[src$="/rule.js"]').count() == 1
    assert page.locator('link[href$="/rule.css"]').count() == 1
    assert status.inner_text() == "命中规则"
    assert "9 天" in lab.locator('[data-case=A]').inner_text()
    assert "排除" in lab.locator('[data-case=B]').inner_text()
    peer.locator('input[type=number]').last.fill('101')
    assert peer.locator('[role=status]').inner_text() == '未命中规则'
    assert status.inner_text() == '命中规则'
    actual = lab.evaluate("""(lab, rows) => {
      const $ = s => lab.querySelector(s)
      const [chosen, policy] = lab.querySelectorAll('select')
      const day = $('[aria-label="十二月观察日"]')
      const threshold = $('[type=number]')
      function set(el, key, value, event) {
        if (el[key] === value) return
        el[key] = value
        el.dispatchEvent(new Event(event))
      }
      return rows.map(([id, obs, mode, limit]) => {
        set(threshold, 'value', String(limit), 'input')
        set(policy,'selectedIndex', mode, 'change')
        set(day,'value',String(obs),'input')
        set(chosen,'value',id,'change')
        return [$('[role=status]').textContent, $('[data-case='+id+'] b').textContent,
                $('[data-node=pending] b').textContent, $('[data-node=days] b').textContent,
                $('.rule-tree > span').textContent, $('[data-threshold]').textContent]
      })
    }""", rows)
    assert len(actual) == len(rows)
    for row, got in zip(rows, actual):
        case, obs, mode, limit, state, age, hit = row
        closed = state == 'closed'
        assert got[0] == {True:'命中规则', False:'未命中规则', None:'未知 · 证据不足'}[hit], (row, got)
        assert got[1] == ('排除' if closed else {True:'超时',False:'未超时',None:'未知'}[hit]), (row, got)
        assert got[2] == ('假' if closed else '真'), (row, got)
        assert got[3] == ('不适用' if closed else {True:'真',False:'假',None:'未知'}[hit]), (row, got)
        if age is not None:
            assert f'已过 {age} 天' in got[4], (row, got)
        assert got[5] == str(limit)
    lab.locator('input[type=number]').fill('-1')
    assert status.inner_text() == '暂停判断'
    lab.locator('[aria-label="十二月观察日"]').press('Home')
    assert '12 月 1 日' in lab.locator('.rl-panel').inner_text()
    assert lab.locator('div.rl-history').is_hidden()
    lab.locator('input[type=number]').fill('7')
    assert '未超时' in lab.locator('[data-case=B]').inner_text()
    lab.get_by_role('button',name='重置').click()
    assert status.inner_text() == '命中规则'
    assert peer.locator('input[type=number]').last.input_value() == '101'
    lab.locator('select').first.select_option("B")
    lab.locator('select').last.select_option("从重开算")
    assert "已过 1 天" in lab.inner_text()
    for theme in ['light','dark']:
        page.emulate_media(color_scheme=theme)
        lab.locator('svg.rl-'+theme).wait_for(state='visible')
        lab.evaluate("x => x.scrollIntoView({block:'center',behavior:'instant'})")
        page.wait_for_timeout(350)
        lab.screenshot(path='output/m11-'+theme+'.png')
    plain = browser.new_page(java_script_enabled=False)
    plain.goto(url)
    assert plain.locator('#lab-m11 .rl-history li').count()==2
    assert plain.locator('#lab-m11 code').all_text_contents() == lab.locator('code').all_text_contents()
    assert not errors, errors
    print('PASS M11: 744 cases vs DuckDB, two independent labs, invalid, reset, themes and no JS')
    browser.close()
