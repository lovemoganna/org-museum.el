"""Run against a locally served full build. Requires playwright and duckdb."""
from itertools import product
from pathlib import Path
import sys
import duckdb
from playwright.sync_api import sync_playwright

url = sys.argv[1]
db = duckdb.connect()
cases = []
for device, amount, ip, address in product([True, False, None], [19999, 20000, 20001, None], [True, False, None], [True, False, None]):
    expected = db.execute("""SELECT d, a >= 20000, i, b, i OR b, d AND a>=20000 AND (i OR b)
        FROM (VALUES (?, ?, ?, ?)) t(d,a,i,b)""", [device, amount, ip, address]).fetchone()
    cases.append([[device, amount, ip, address], list(expected)])

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width": 1600, "height": 2040})
    errors = []
    page.on('pageerror', lambda err: errors.append(str(err)))
    page.goto(url)
    lab = page.locator('section.rule-lab')
    status = lab.locator('[role=status]')
    status.wait_for(timeout=6000)
    assert status.inner_text() == '命中规则'
    assert '提币地址首次使用满足' in lab.inner_text()
    assert lab.locator('code.language-lisp .hljs-keyword').count() >= 6
    assert lab.locator('code.language-plantuml .hljs-meta').count() >= 6
    assert lab.locator('svg.rl-light').is_visible()
    original = lab.locator('pre').all_text_contents()
    nodes = lab.locator('[data-node]').evaluate_all("""els => els.map(e => [e.dataset.node, e.parentElement.closest('[data-node]')?.dataset.node])""")
    lab.evaluate("x => x.scrollIntoView({block:'center',behavior:'instant'})")
    lab.screenshot(path='output/experiment.png')
    page.emulate_media(color_scheme='dark')
    page.wait_for_timeout(350)
    assert page.locator('html').get_attribute('data-theme') == 'dark'
    lab.screenshot(path='output/experiment-dark.png')
    lab.locator('select').nth(2).select_option('1')
    assert status.inner_text() == '未命中规则'
    assert 'OR 真→假' in lab.inner_text()
    assert '新IP登录不满足' in lab.inner_text()
    assert lab.locator('pre').all_text_contents() == original
    lab.locator('select').nth(1).select_option('0')
    assert status.inner_text() == '命中规则'
    lab.locator('select').nth(1).select_option('2')
    assert status.inner_text().startswith('未知')
    lab.locator('select').first.select_option('1')
    assert status.inner_text() == '未命中规则'
    nums = lab.locator('[type=number]')
    nums.first.fill('-1')
    lab.locator('select').first.select_option('0')
    assert status.inner_text() == '暂停判断'
    nums.last.fill('')
    nums.first.fill('38000')
    assert status.inner_text() == '暂停判断'
    nums.last.fill('38001')
    assert status.inner_text() == '未命中规则'
    assert lab.locator('.rl-dark [data-threshold]').text_content() == '38001'
    for text in lab.locator('pre').all_text_contents():
        assert '38001' in text
    lab.locator('button').first.click()
    assert status.inner_text() == '命中规则' and nums.last.input_value() == '20000'
    lab.locator('[data-node="ip"] summary').click()
    assert lab.locator('[data-node="ip"] small').is_visible()
    lab.locator('input[type=range]').first.press('Home')
    assert nums.first.input_value() == '0' and status.inner_text() == '未命中规则'
    lab.locator('button').first.click()
    # Exercise actual rendered controls, including each intermediate truth value.
    actual = lab.evaluate("""(section, inputs) => {
      const selects = [...section.querySelectorAll('select')]
      const amount = section.querySelector('[type=number]')
      return inputs.map(([d,a,i,b]) => {
        ;[d,i,b].forEach((x,k) => {
          selects[k].selectedIndex = [true,false,null].indexOf(x)
          selects[k].dispatchEvent(new Event('change'))
        })
        amount.value = a ?? ''
        amount.dispatchEvent(new Event('input'))
        const read = n => ({'真':true,'假':false,'未知':null})[section.querySelector('[data-node^="'+n+'"] > summary b').textContent]
        return ['device','amount','ip','address','OR','AND'].map(read)
      })
    }""", [x for x, _ in cases])
    for (inputs, expected), got in zip(cases, actual):
        assert got == expected, (inputs, got, expected)
    assert len(actual) == 108
    plain = browser.new_page(java_script_enabled=False)
    plain.goto(url)
    tree = plain.locator('.rule-tree')
    assert tree.locator('li').count() == 6
    assert plain.locator('.rule-lab pre').all_text_contents() == original
    assert tree.locator('li').evaluate_all("""els => els.map(e => [e.dataset.node, e.parentElement.closest('[data-node]')?.dataset.node])""") == nodes
    assert '新IP登录 true' in plain.locator('.rule-lab pre').first.inner_text()
    Path('output/rule.puml').write_text(plain.locator('.rule-lab pre').last.text_content(), encoding='utf8')
    assert not errors, errors
    print('PASS 108 DuckDB cases x 6 displayed nodes, invalid edits, threshold, slider, reset, disclosure, no JS')
    browser.close()
