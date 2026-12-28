"""Exercise the on-demand library from an ordinary published note."""
import os
import sys
from urllib.parse import urljoin
from playwright.sync_api import sync_playwright, expect

def verify(site):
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
        page.goto(urljoin(site,'pages/collected/ideas/personal-governance/d954f6ae-ad03-4c54-9341-c6c4e5cce689.html'),wait_until='domcontentloaded')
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
        options=select.locator('optgroup').last.locator('option')
        assert options.count()>=77
        for option in options.all():
            select.select_option(value=option.get_attribute('value'))
            expect(panel.locator('.lab-body')).to_be_visible(timeout=60000)
            assert panel.evaluate('(e)=>e.scrollWidth<=e.clientWidth+1')
            print('PASS',option.text_content().split(' · ')[0],flush=True)
        search=panel.get_by_label('搜索实验')
        search.fill('p05-release')
        search.press('Enter')
        panel.get_by_role('button',name='自动执行').click()
        search.fill('prompt-backtest')
        search.press('Enter')
        expect(panel.locator('.gl-facts')).to_be_visible()
        search.fill('p05-release')
        search.press('Enter')
        expect(panel.get_by_role('button',name='下一步')).to_be_enabled()
        expect(panel.get_by_role('button',name='自动执行')).to_be_visible()
        page.keyboard.press('Escape')
        expect(panel).to_have_count(0)
        expect(trigger).to_be_focused()
        page.get_by_text('用这张表自测',exact=True).first.click()
        panel.get_by_role('button',name='核对原文').click()
        panel.get_by_role('button',name='稍后再练').click()
        panel.get_by_role('button',name='重练标记项（1）').click()
        expect(panel.locator('[role=status]')).to_be_empty()
        assert not errors,errors
        browser.close()

if __name__=='__main__':
    verify(sys.argv[1])
