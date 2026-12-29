"""CI smoke test. Run python test/lesson_browser.py http://127.0.0.1:8000/"""
import argparse
import os
from urllib.parse import urljoin

from playwright.sync_api import expect, sync_playwright


LESSONS = {
    'sql-agg-008': ('sql-chunk-index', 'variable'),
    'm04': ('local-ontology-model-index', 'relation'),
    'm14': ('local-ontology-model-index', 'decision'),
    'p05-release': ('plantuml-vibe-coding', 'process'),
}


def check_variable(area, note, reset):
    expect(note).to_contain_text('70 ÷ 4 = 17.50')
    expect(note.locator('strong')).to_have_text('达到阈值')
    value = area.locator('input[type=number]').first
    value.fill('7')
    expect(note).to_contain_text('67 ÷ 4 = 16.75')
    expect(note.locator('strong')).to_have_text('低于阈值')
    slider = area.locator('input[type=range]').first
    slider.press('ArrowRight')
    expect(value).to_have_value('8')
    expect(note.locator('strong')).to_have_text('达到阈值')
    value.fill('101')
    expect(note).to_contain_text('整数')
    reset.click()
    expect(value).to_have_value('10')
    expect(note).to_contain_text('17.50')


def check_relation(area, note, reset):
    expect(note).to_contain_text('符合约束')
    area.locator('input[type=checkbox]').check()
    expect(note).to_contain_text('A 超过')
    area.get_by_role('button', name='反向').first.click()
    expect(note).to_contain_text('2 个实体有出边')
    expect(note).to_contain_text('符合约束')
    area.locator('select').first.select_option('A')
    expect(note).to_contain_text('A 超过')
    reset.click()
    expect(note).to_contain_text('符合约束')
    expect(area.locator('input[type=checkbox]')).not_to_be_checked()


def check_decision(area, note, reset):
    expect(note).not_to_contain_text('证据缺口')
    area.get_by_role('button').first.click()
    expect(note).to_contain_text('与参考判断不同')
    expect(note).to_contain_text('证据缺口')
    expect(note).to_contain_text('适用条件')
    expect(area.get_by_role('button').last).to_be_disabled()
    reset.click()
    expect(note).not_to_contain_text('证据缺口')
    area.get_by_role('button').last.click()
    expect(note).to_contain_text('与参考判断一致')


def check_process(area, note, reset):
    step = area.get_by_role('button', name='下一步')
    play = area.get_by_role('button').last
    for _ in range(4):
        step.click()
    expect(note).to_contain_text('4 / 6')
    expect(step).to_be_disabled()
    area.locator('input[type=checkbox]').nth(4).check()
    play.click()
    expect(play).to_have_text('暂停')
    play.click()
    expect(step).to_be_enabled()
    expect(play).to_have_text('继续执行')
    play.click()
    expect(note).to_contain_text('6 / 6', timeout=10000)
    expect(play).to_be_disabled()
    reset.click()
    expect(note).to_contain_text('0 / 6')
    expect(area.locator('input[type=checkbox]').nth(4)).not_to_be_checked()


CHECKS = dict(variable=check_variable, relation=check_relation,
              decision=check_decision, process=check_process)


def check_code_run(page, site, notes):
    href, = [n['href'] for n in notes if '/sql-chunk-index/' in n['href']]
    requests = []
    def record(request):
        if '/labs/duckdb' in request.url or '/labs/formatter.js' in request.url:
            requests.append(request.url)
    page.on('request', record)
    page.goto(urljoin(site, href), wait_until='domcontentloaded')
    block = page.locator('pre.museum-runnable').filter(has_text='sign(-5)').first
    run = block.get_by_role('button', name='运行 SQL', exact=True)
    expect(run).to_be_visible()
    assert not requests, requests
    assert block.locator('button').all_text_contents()[-2:] == ['复制', '运行']
    assert not page.locator('pre:not(.museum-runnable) .code-run-btn').count()
    original = block.locator('code').text_content()
    assert original.strip() == 'SELECT\n  sign(-5),\n  sign(0),\n  sign(5);'
    expect(block.locator('code')).to_be_visible()
    edit = block.locator('.code-edit-btn')
    edit.click()
    draft = block.get_by_label('临时编辑 SQL')
    expect(draft).to_have_value(original)
    draft.fill('SELECT sign(9),sign(-2),sign(0);')
    block.locator('.code-format-btn').click()
    expect(draft).to_have_value('SELECT\n  sign(9),\n  sign(-2),\n  sign(0);')
    expect(block.locator('.sql-mirror .hljs-keyword').first).to_be_visible()
    assert not any('duckdb-mvp.wasm' in u for u in requests)
    draft.press('Control+Enter')
    preview = page.get_by_role('region', name='SQL 运行结果')
    expect(preview.locator('td')).to_have_text(['1', '-1', '0'], timeout=65000)
    draft.fill('SELECT 1;')
    expect(preview).to_have_count(0)
    edit.click()
    expect(draft).to_have_count(0)
    assert block.locator('code').text_content() == original
    run.evaluate('button => {button.click();button.click()}')
    output = page.get_by_role('region', name='SQL 运行结果')
    expect(output).to_contain_text('已停止运行')
    run.click()
    expect(output.locator('td')).to_have_text(['-1', '0', '1'], timeout=65000)
    expect(output).to_contain_text('DuckDB-Wasm · 1 行')
    assert any('duckdb-mvp.wasm' in u for u in requests)
    expect(output.locator('.museum-table-tools')).to_have_count(0)
    output.get_by_role('button', name='关闭结果').click()
    expect(output).to_have_count(0)
    assert block.locator('code').text_content() == original
    page.remove_listener('request', record)
    print('PASS inline SIGN, lazy DuckDB-Wasm, result and close', flush=True)



def check_sql(page, site, notes):
    for unit, slug in [('sql-win-009', 'sql-chunk-index'),
                       ('sql-join-002', 'sql-chunk-index'),
                       ('m03', 'local-ontology-model-index')]:
        href, = [n['href'] for n in notes if '/' + slug + '/' in n['href']]
        page.goto(urljoin(site, href) + '#lab-' + unit, wait_until='domcontentloaded')
        root = page.locator('#lab-' + unit)
        root.locator('summary').press('Enter')
        query = root.get_by_label('SQL 查询', exact=True)
        paint = root.locator('.lab-syntax').first
        expect(paint.locator('.hljs-keyword').first).to_be_visible()
        assert paint.text_content() == query.input_value()
        assert paint.evaluate("""el => getComputedStyle(el).color !==
            getComputedStyle(el.querySelector('.hljs-keyword')).color""")
        run = root.get_by_role('button', name='执行 SQL', exact=True)
        feedback = root.locator('.lab-feedback')
        run.press('Enter')
        expect(feedback).to_contain_text('核对通过', timeout=12000)
        if unit == 'sql-win-009':
            root.get_by_role('button', name='比较两种写法').press('Enter')
            other = root.get_by_label('对照 SQL', exact=True)
            expect(other).to_be_visible()
            mirror = root.locator('.lab-syntax').last
            expect(mirror.locator('.hljs-keyword').first).to_be_visible()
            assert mirror.text_content() == other.input_value()
            run.press('Enter')
            expect(feedback).to_contain_text('A 与 B 的列名、行序和值相同', timeout=12000)
            expect(root.locator('.lab-diff')).to_have_count(0)
            other.fill("SELECT id,\n  wrong_field\nFROM scores")
            other.press('Control+Enter')
            expect(feedback).to_contain_text('B · 第 2 行', timeout=12000)
            expect(root.locator('.lab-line-error')).to_have_attribute('data-line', '2')
            other.press('Control+Home')
            expect(root.locator('.lab-editor').last.locator('.lab-current')).to_have_attribute('data-line', '1')
            other.fill('SELECT id FROM scores ORDER BY id')
            expect(root.locator('.lab-line-error')).to_have_count(0)
            expect(mirror).to_have_text(other.input_value())
            expect(root.locator('.lab-actual table')).to_have_count(0)
            run.press('Enter')
            expect(feedback).to_contain_text('A 与 B 的结果不同', timeout=12000)
            expect(root.locator('.lab-actual table')).to_have_count(2)
            expect(root.locator('.lab-actual').last).to_contain_text('B · DuckDB-Wasm 实际结果')
            expect(root.locator('.lab-actual').first.locator('th.lab-diff')).to_have_count(4)
            expect(root.locator('.lab-actual').last.locator('th.lab-diff')).to_have_count(0)
            other.fill("-- <img src=x>\n" + "SELECT '中文', 10 FROM scores ORDER BY id\n" * 24)
            expect(mirror.locator('img')).to_have_count(0)
            assert mirror.text_content() == other.input_value()
            other.press('Control+End')
            page.wait_for_function("""() => {
                const input = document.querySelector('#lab-sql-win-009 textarea[aria-label="对照 SQL"]');
                const mirror = input.previousElementSibling;
                return input.scrollTop > 0 && input.scrollTop === mirror.scrollTop &&
                       input.scrollHeight === mirror.scrollHeight;
            }""", timeout=5000)
        print('PASS', unit, 'DuckDB-Wasm', flush=True)


def check_transfer(page, site, notes):
    for slug, unit in [('name-screening', 'screening-case-01'),
                       ('customer-identification-program', 'cip-workflow'),
                       ('aml-due-diligence', 'aml-case-02')]:
        href, = [n['href'] for n in notes if '/' + slug + '/' in n['href']]
        page.goto(urljoin(site, href) + '#lab-' + unit, wait_until='domcontentloaded')
        root = page.locator('#lab-' + unit)
        area = root.locator('.gl-area')
        note = root.locator('.lab-note')
        expect(area).to_be_visible()
        assert page.locator('.article-container').evaluate('e=>e.clientWidth') == 980
        if slug == 'name-screening':
            expect(note).not_to_contain_text('参考判断')
            area.get_by_text('已排除同一人', exact=True).click()
            expect(note).to_contain_text('与参考判断一致')
            note.get_by_role('button').click()
            expect(area).to_contain_text('尚未核实')
            expect(note).not_to_contain_text('参考判断')
            area.get_by_text('仍无法确认或排除', exact=True).click()
            expect(note).to_contain_text('与参考判断一致')
            note.get_by_role('button').click()
            expect(area).to_contain_text('情境一')
            reader = page.context.browser.new_page(java_script_enabled=False)
            reader.goto(page.url, wait_until='domcontentloaded')
            answers = reader.locator('#lab-' + unit + ' details')
            expect(answers).to_have_count(2)
            for index, answer in enumerate(['已排除同一人', '仍无法确认或排除']):
                answers.nth(index).locator('summary').click()
                expect(answers.nth(index)).to_contain_text(answer)
            reader.close()
        elif slug == 'customer-identification-program':
            step = area.get_by_role('button', name='下一步')
            step.click()
            expect(note).to_contain_text('1 / 4')
            expect(step).to_be_disabled()
            area.locator('input[type=checkbox]').nth(1).check()
            for _ in range(3):
                step.click()
            expect(note).to_contain_text('4 / 4')
        else:
            expect(note).to_contain_text('符合约束')
            area.locator('input[type=checkbox]').check()
            expect(note).to_contain_text('A 超过')
            area.locator('input[type=checkbox]').uncheck()
            expect(note).to_contain_text('符合约束')
        root.get_by_role('button', name='重置').click()
        print('PASS', unit, flush=True)


def test_pages(page, site):
    response = page.request.get(urljoin(site, 'museum-release.json'))
    if not response.ok:
        raise RuntimeError('Cannot retrieve release manifest')
    notes = response.json()['notes']
    ordinary, = [n['href'] for n in notes if '/ai-prompt-collaboration/' in n['href']]
    archived = 'pages/AI/skills/pr-closure-meta-prompt.html'
    for scripts in [True, False]:
        reader = page.context.browser.new_page(java_script_enabled=scripts,
                                               viewport={"width": 1440, "height": 900})
        assets = []
        reader.on("request", lambda req: assets.append(req.url) if "/resources/labs/" in req.url else None)
        for href in [ordinary, archived]:
            reader.goto(urljoin(site, href), wait_until="domcontentloaded")
            width = reader.locator(".article-container").evaluate("e=>e.clientWidth")
            if width != 980 or assets:
                raise AssertionError((href, scripts, width, assets))
        if not scripts:
            model, = [n['href'] for n in notes if '/local-ontology-model-index/' in n['href']]
            reader.goto(urljoin(site, model) + '#lab-m14', wait_until="domcontentloaded")
            expect(reader.locator('#lab-m14 summary')).to_be_visible()
            reader.locator('#lab-m14 summary').click()
            expect(reader.locator('#lab-m14')).to_contain_text('暂缓确认')
        reader.close()
        print("PASS ordinary + legacy, scripts", scripts, flush=True)
    for unit, (slug, kind) in LESSONS.items():
        href, = [n['href'] for n in notes if '/' + slug + '/' in n['href']]
        root = page.locator(f'#lab-{unit}[data-kind="{kind}"]')
        page.set_viewport_size({'width': 1440, 'height': 900})
        page.goto(urljoin(site, href) + '#lab-' + unit, wait_until='domcontentloaded')
        expect(root).to_be_visible()
        width = page.locator('.article-container').evaluate('el => el.clientWidth')
        if width != 980:
            raise AssertionError((unit, 'desktop', width))
        page.set_viewport_size({'width': 320, 'height': 830})
        CHECKS[kind](root.locator('.gl-area'), root.locator('.lab-note'),
                     root.get_by_role('button', name='重置'))
        dims = root.evaluate('el => [el.clientWidth,el.scrollWidth,document.documentElement.scrollWidth]')
        if dims[0] != dims[1] or dims[2] > 320:
            raise AssertionError((unit, 'overflow', dims))
        print('PASS', unit, kind, 'desktop', width, 'narrow', dims, flush=True)
    page.set_viewport_size({'width': 1440, 'height': 900})
    check_code_run(page, site, notes)
    check_sql(page, site, notes)
    if any('/name-screening/' in n['href'] for n in notes):
        check_transfer(page, site, notes)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('site')
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=os.getenv('MUSEUM_TEST_CHROMIUM') or None)
        try:
            test_pages(browser.new_page(), args.site.rstrip('/') + '/')
        finally:
            browser.close()
