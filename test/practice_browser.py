"""Exercise the on-demand library from an ordinary published note."""
import json
import os
import sys
from urllib.parse import urljoin
from playwright.sync_api import sync_playwright, expect


def json_resource(page, site, path):
    response = page.request.get(urljoin(site, path))
    if not response.ok:
        raise AssertionError(f"{path} returned HTTP {response.status}")
    return response.json()


def open_table_note(page, site, catalog):
    inline = {entry['href'].split('#')[0] for entry in catalog}
    notes = json_resource(page, site, 'museum-release.json')['notes']
    for note in notes:
        if note['status'] != 'published' or note['href'] in inline:
            continue
        url = urljoin(site, note['href'])
        if 'museum-table-scroll' not in page.request.get(url).text():
            continue
        page.goto(url, wait_until='domcontentloaded')
        expect(page.get_by_role('button', name='打开实验室')).to_be_visible()
        if page.locator('.museum-table-scroll > table thead tr').evaluate_all(
                "rows => rows.some(row => row.cells.length >= 2 && !row.closest('table').querySelector('[colspan],[rowspan]'))"):
            expect(page.get_by_text('用这张表自测',exact=True)).to_have_count(0)
            return
    raise AssertionError("No ordinary published article offers table practice")


def search_sample(panel, catalog, kind):
    # Use the first matching unit in catalog order, even with colliding short IDs.
    sample = next(entry for entry in catalog if entry['lab']['kind'] == kind
                  and (kind != 'process' or entry['lab']['data']['steps'][0][1]))
    search = panel.get_by_label('搜索实验')
    search.fill(sample['lab']['unit'])
    search.press('Enter')
    source = panel.get_by_role('link', name='查看原文')
    if not source.get_attribute('href').endswith('/' + sample['href']):
        search.fill(sample['lab']['question'])
        search.press('Enter')
    expect(panel.locator('.lab-body')).to_be_visible()
    assert json.loads(panel.locator('[data-museum-lab]').get_attribute('data-museum-lab')) == sample['lab']


def verify(site):
    site = site.rstrip('/') + '/'
    with sync_playwright() as p:
        proxy = os.getenv('HTTPS_PROXY') if site.startswith('https:') else None
        browser = p.chromium.launch(executable_path=os.environ['MUSEUM_TEST_CHROMIUM'],
                                    proxy={'server':proxy} if proxy else None)
        page = browser.new_page(viewport={'width':1440,'height':900})
        page.set_default_timeout(60000 if proxy else 6000)
        errors, assets = [], []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('request', lambda req: assets.append(req.url) if '/resources/labs/' in req.url else None)
        page.on('console', lambda msg: print(msg.text[:200]) if msg.type=='error' else None)
        catalog = json_resource(page, site, 'resources/labs/catalog.json')
        open_table_note(page, site, catalog)
        trigger = page.get_by_role('button',name='打开实验室')
        expect(trigger).to_be_visible()
        assert not assets
        trigger.click()
        panel=page.locator('dialog.museum-practice')
        select=panel.locator('select').first
        expect(panel.locator('.practice-table')).to_be_visible(timeout=60000)
        panel.get_by_role('button',name='核对原文').click()
        expect(panel.locator('[role=status]')).not_to_be_empty()
        if panel.get_by_text('下一行').is_enabled():
            panel.get_by_text('下一行').click()
            expect(panel.locator('[role=status]')).to_be_empty()
        options=select.locator('optgroup[label="其他文章的实验"] option')
        expect(options).to_have_count(len(catalog))
        for option, entry in zip(options.all(), catalog, strict=True):
            select.select_option(value=option.get_attribute('value'))
            expect(panel.locator('.lab-body')).to_be_visible(timeout=60000)
            assert json.loads(panel.locator('[data-museum-lab]').get_attribute('data-museum-lab')) == entry['lab']
            expect(panel.get_by_role('link', name='查看原文')).to_have_attribute('href', urljoin(site, entry['href']))
            assert panel.evaluate('(e)=>e.scrollWidth<=e.clientWidth+1')
            print('PASS',option.text_content().split(' · ')[0],flush=True)
        search_sample(panel, catalog, 'process')
        panel.get_by_role('button',name='自动执行').click()
        search_sample(panel, catalog, 'decision')
        expect(panel.locator('.gl-facts')).to_be_visible()
        search_sample(panel, catalog, 'process')
        expect(panel.get_by_role('button',name='下一步')).to_be_enabled()
        expect(panel.get_by_role('button',name='自动执行')).to_be_visible()
        page.keyboard.press('Escape')
        expect(panel).to_have_count(0)
        expect(trigger).to_be_focused()
        trigger.click()
        panel.get_by_role('button',name='核对原文').click()
        panel.get_by_role('button',name='稍后再练').click()
        panel.get_by_role('button',name='重练标记项（1）').click()
        expect(panel.locator('[role=status]')).to_be_empty()
        assert not errors,errors
        browser.close()

if __name__=='__main__':
    verify(sys.argv[1])
