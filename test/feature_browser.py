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
        path = next((root/"pages/collected/knowledge/local-ontology-model-index").glob("*.html"))
        url = f"http://127.0.0.1:{server.server_port}/" + path.relative_to(root).as_posix()
        page.goto(url)
        lab = page.locator("#lab-m07")
        sim = lab.locator(".rl-simulation")
        sim.locator("summary").click()
        metrics = sim.locator(".rl-metrics tbody tr")
        expect(metrics).to_have_count(3)
        expect(sim.locator(".rl-samples tbody tr")).to_have_count(8)
        assert metrics.first.locator("td").all_text_contents() == [
            "A AND B","37.5%","66.7%","20.0%","33.3%","1 / 1","45"], metrics.first.inner_text()
        assert metrics.locator("td:last-child").all_text_contents() == ["45","75","0"]
        sim.screenshot(path="output/feature-simulation.png")
        duration = sim.locator("input")
        duration.fill("30")
        expect(metrics.first.locator("td:last-child")).to_have_text("90")
        duration.fill("0")
        expect(metrics).to_have_count(0)
        duration.fill("15")
        width = lab.locator('input[aria-label="窗口长度（分钟）"]')
        width.fill("1")
        expect(metrics.first.locator("td:last-child")).to_have_text("0")
        width.fill("60")
        expect(metrics.first.locator("td:last-child")).to_have_text("45")
        play = lab.locator(".rl-playback button")
        origin = lab.locator(".rl-playback input")
        play.click()
        expect(origin).not_to_have_value("10:00")
        play.click()
        origin.fill("10:00")
        assert not workers
        def verify(key):
            proof = page.locator("#lab-"+key+" .rl-proof")
            if not proof.get_attribute("open") == "":
                proof.locator(":scope > summary").click()
            proof.locator(".rl-line button").click()
            expect(proof.locator(".rl-line span")).to_contain_text("组全部节点一致",timeout=90000)
            rows = proof.locator(".rl-features tbody tr")
            assert rows.count() >= 2
            values = []
            for row in rows.all():
                cells = row.locator("td").all_text_contents()
                assert cells[2] == cells[3] and cells[4] == "一致", cells
                values.append(cells[2])
            print(key, values, flush=True)
            return values
        lab.locator(".rl-transaction input[type=time]").first.fill("10:00")
        assert verify("m07") == ["60","3"]
        lab.locator(".rl-proof").screenshot(path="output/feature-proof.png")
        lab.locator(".rl-transaction input[type=number]").first.fill("")
        expect(lab.locator(".rl-features tbody tr")).to_have_count(0)
        expect(sim.locator(".rl-samples")).to_contain_text("未知")
        assert verify("m07") == ["未知","未知"]
        page.locator("#lab-m08 input[type=time]").first.fill("")
        page.locator("#lab-m08 select").last.select_option(label="W2")
        assert verify("m08") == ["未知"] * 4
        days = page.locator("#lab-m11 .rl-event-day")
        days.first.fill("10")
        expect(page.locator("#lab-m11 .rl-proof")).to_be_hidden()
        days.first.fill("2")
        days.nth(1).fill("12")
        assert verify("m11") == ["真","9","假","未知"]
        page.route("**/feature-sql.js", lambda route: route.fulfill(
            body="export function featureQuery(){return 'SELECT 999,999'}",content_type="text/javascript"))
        page.goto(url)
        proof = lab.locator(".rl-proof")
        proof.locator(":scope > summary").click()
        proof.locator(".rl-line button").click()
        expect(proof.locator(".rl-line span")).to_contain_text("已停止规则核验",timeout=60000)
        assert not errors, errors
        browser.close()
        server.shutdown()


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
