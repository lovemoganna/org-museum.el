"""Check a real build of the identity-fraud article with a custom 21000 threshold."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
import os
import sys
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from rule_sql_browser import Quiet


def verify(site):
    page_path = next((site/"pages/collected/knowledge/identity-fraud").glob("*.html"))
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(site))) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/" + page_path.relative_to(site).as_posix()
        browser = pw.chromium.launch(executable_path=os.getenv("MUSEUM_TEST_CHROMIUM") or None)
        for js in [False, True]:
            page = browser.new_page(java_script_enabled=js, viewport={"width":1500,"height":1250})
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.goto(url)
            lab = page.locator("#lab-withdrawal")
            expect(lab).to_have_count(1)
            for lang in ("lisp","plantuml"):
                code = lab.locator("code.language-"+lang)
                expect(code).to_contain_text("21000")
                if js:
                    expect(code.locator("span").first).to_be_attached()
            assert lab.locator("svg [data-threshold]").all_text_contents() == ["21000"]*2
            assert "#+begin_src lisp :museum interactive" in page.content()
            assert "MuseumRuleSlotV1withdrawal" not in page.content()
            if js:
                amount = lab.locator("input[type=number]").first
                for value, result in [("20999","未命中规则"),("21000","命中规则"),("","未知 · 证据不足")]:
                    amount.fill(value)
                    expect(lab.locator("[role=status]")).to_have_text(result)
                proof = lab.locator(".rl-proof")
                proof.locator(":scope > summary").click()
                proof.locator(".rl-line button").click()
                expect(proof.locator(".rl-line span")).to_have_text("13/13 组全部节点一致",timeout=90000)
                expect(proof.locator("code.language-sql")).to_contain_text("21000")
                proof.screenshot(path="output/inline-proof.png")
                lab.locator("input[type=number]").last.fill("23000")
                expect(lab.locator("code.language-plantuml")).to_contain_text("23000")
                lab.get_by_text("重置",exact=True).click()
                expect(lab.locator("code.language-plantuml")).to_contain_text("21000")
            assert not errors, errors
            page.close()
            print("PASS inline withdrawal, JS =",js,flush=True)
        browser.close()
        server.shutdown()


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve())
