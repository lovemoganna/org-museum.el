"""Exercise the real deployed rule controls, generated SQL and isolated worker."""
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
import sys
import os
from threading import Thread
from playwright.sync_api import expect, sync_playwright


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main(root):
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(root))) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=os.getenv('MUSEUM_TEST_CHROMIUM') or None)
        page = browser.new_page(viewport={"width": 1500, "height": 1300})
        errors, workers = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("worker", lambda w: workers.append(w.url))
        for topic, keys in (("identity-fraud", ["withdrawal"]),
                            ("local-ontology-model-index", ["m07","m08","m10","m11"])):
            path = next((root/"pages/collected/knowledge"/topic).glob("*.html"))
            url = f"http://127.0.0.1:{server.server_port}/" + path.relative_to(root).as_posix()
            page.goto(url, wait_until="domcontentloaded")
            for key in keys:
                lab = page.locator("#lab-"+key)
                proof = lab.locator(".rl-proof")
                before = len(workers)
                proof.locator(":scope > summary").click(timeout=6000)
                rows = proof.locator(":scope > table tbody tr")
                rows.first.wait_for()
                assert not errors, errors
                count = rows.count()
                assert count >= 5 and before == len(workers)
                status = proof.locator(".rl-line span")
                button = proof.locator(".rl-line button")
                def verify():
                    button.click()
                    expect(status).to_have_text(f"{count}/{count} 组全部节点一致", timeout=60000)
                    assert rows.locator("td:last-child").all_text_contents() == ["一致"]*count
                    print(key, status.inner_text(), rows.first.inner_text(), flush=True)
                verify()
                assert not proof.locator(".museum-table-summary").count()
                rows.first.locator("summary").click()
                expect(rows.first).to_contain_text("规则树")
                expect(rows.first).to_contain_text("/ SQL")
                rows.first.locator("summary").click()
                if key == "withdrawal":
                    lab.locator("input[type=number]").first.fill("")
                    expect(rows.first.locator("td").nth(2)).to_have_text("—")
                    verify()
                    expect(rows.first.locator("td").nth(2)).to_have_text("未知")
                    lab.locator("input[type=number]").last.fill("20001")
                    assert "20001" in proof.locator("code").text_content()
                    assert "20001" in lab.locator("code.language-lisp").text_content()
                    button.click()
                    lab.locator("input[type=number]").first.fill("10")
                    expect(status).to_contain_text("待核验")
                    proof.screenshot(path="output/rule-sql-proof.png")
                if key == "m07":
                    proof.screenshot(path="output/rule-sql-window.png")
                    lab.locator("input[type=number]").last.fill("3")
                    expect(status).to_contain_text("待核验")
                    verify()
                    expect(rows.first.locator("td").nth(2)).to_have_text("假")
                if key == "m10":
                    lab.locator("select").first.select_option("1")
                    verify()
                    expect(rows.first.locator("td").nth(2)).to_have_text("假")
                assert not errors, errors
        browser.close()
        server.shutdown()


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
