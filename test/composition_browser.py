"""Check the six EXAMPLES inserted as Org blocks after the identity-fraud rule."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
import os
import sys
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from rule_sql_browser import Quiet
from test_composed_rule import EXAMPLES, lab


def verify(site):
    path = next((site/"pages/collected/knowledge/identity-fraud").glob("*.html"))
    with ThreadingHTTPServer(("127.0.0.1",0),partial(Quiet,directory=str(site))) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever,daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/"+path.relative_to(site).as_posix()
        browser = pw.chromium.launch(executable_path=os.getenv("MUSEUM_TEST_CHROMIUM") or None)
        plain = browser.new_page(java_script_enabled=False)
        plain.goto(url)
        expect(plain.locator('[id^="lab-custom_"] .rule-tree')).to_have_count(6)
        expect(plain.locator('[id^="lab-custom_"] svg')).to_have_count(12)
        plain.close()
        page = browser.new_page(viewport={"width":1500,"height":1280})
        errors = []
        page.on("pageerror",lambda err:errors.append(str(err)))
        page.goto(url)
        outcomes = ["未命中规则","命中规则","未知 · 证据不足"]
        # Hand-derived from the source notes. M11's inverse tests NOT propagation.
        cases = [[(30,1),(31,0)],[(99,0),(100,1)],[(7,0),(8,1),(9,1)],[(7,1),(8,0)]]
        for i,expr in enumerate(EXAMPLES):
            rule = lab.inline_rule(expr)
            box = page.locator("#lab-"+rule["key"])
            status = box.locator("[role=status]")
            nums = box.locator("input[type=number]")
            flags = box.locator("select")
            if i < 4:
                for n,hit in cases[i]+[("",2)]:
                    nums.first.fill(str(n))
                    expect(status).to_have_text(outcomes[hit])
                flags.first.select_option("1")
                expect(nums.first).to_be_disabled()
                expect(status).to_have_text(outcomes[0])
            elif i == 4:
                flags.nth(1).select_option("1")
                flags.nth(2).select_option("2")
                expect(status).to_have_text(outcomes[2])
                flags.first.select_option("1")
                expect(status).to_have_text(outcomes[0])
                flags.first.select_option("0")
                flags.nth(1).select_option("0")
                expect(status).to_have_text(outcomes[1])
                box.locator("figure").screenshot(path="output/combo-wbs.png")
            else:
                nums.first.fill("49")
                nums.nth(2).fill("1")
                expect(status).to_have_text(outcomes[0])
                nums.last.fill("1")
                expect(status).to_have_text(outcomes[1])
                expect(box.locator("code.language-plantuml")).to_contain_text("窗口流入笔数 >= 1")
                assert box.locator("svg [data-count-target]").all_text_contents() == ["1","1"]
            proof=box.locator(".rl-proof")
            proof.locator(":scope > summary").click()
            proof.locator(".rl-line button").click()
            rows=proof.locator(":scope > table tbody tr")
            total=rows.count()
            assert total >= 5
            expect(proof.locator(".rl-line span")).to_have_text(f"{total}/{total} 组全部节点一致",timeout=60000)
            print(rule["title"],total,flush=True)
            box.get_by_text("重置",exact=True).click()
            expect(box.locator("code.language-lisp")).to_contain_text(rule["title"])
        assert not errors,errors
        browser.close()
        server.shutdown()


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve())
