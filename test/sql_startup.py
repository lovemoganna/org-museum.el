"""Run against a built site. Interrupt and stall the real inline loader."""
import os
from pathlib import Path
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


class Server(SimpleHTTPRequestHandler):
    def __init__(self, *args):
        super().__init__(*args, directory=str(root))

    def do_GET(self):
        path = urlsplit(self.path).path
        if path.endswith('/labs/sql.js'):
            requests.append(self.path)
            if late:
                if len(requests) == 1:
                    first.wait(45)
                else:
                    first.set()
                    release.wait(45)
            elif len(requests) <= 2:
                release.wait(45)
        if path.endswith('/labs/worker.js'):
            workers.append(self.path)
        super().do_GET()

    def log_message(self, *args):
        pass


if __name__ == '__main__':
    root = Path(sys.argv[1]).resolve()
    page_path = next((root / 'pages/collected/programming/duckdb-basic-aggregation').glob('*.html'))
    requests, workers, release, first, late = [], [], Event(), Event(), False
    with ThreadingHTTPServer(('127.0.0.1', 0), Server) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=os.getenv('MUSEUM_TEST_CHROMIUM') or None)
        try:
            page = browser.new_page()
            url = f'http://127.0.0.1:{server.server_port}/' + page_path.relative_to(root).as_posix()
            page.goto(url, wait_until='domcontentloaded')
            block = page.locator('pre.museum-runnable').first
            run = block.locator('.code-run-btn')
            status = block.locator('xpath=following-sibling::*[1]').locator('[role=status]')
            with page.expect_request('**/labs/sql.js*'):
                run.click()
            run.click()
            expect(run).to_have_text('运行', timeout=1500)
            expect(status).to_have_text('已停止运行')
            assert not workers
            run.click()
            expect(status).to_contain_text('DuckDB-Wasm ·', timeout=60000)
            release.set()
            page.wait_for_timeout(500)
            assert len(set(requests)) == 3 and len(workers) == 1, (requests, workers)
            print('PASS cancelled import, stalled import, new URL retry, one worker', status.inner_text())

            # Simulate a slow but healthy initial import while the retry stalls.
            page.close()
            late = True
            release.clear()
            requests.clear()
            workers.clear()
            page = browser.new_page()
            page.goto(url, wait_until='domcontentloaded')
            block = page.locator('pre.museum-runnable').first
            run = block.locator('.code-run-btn')
            status = block.locator('xpath=following-sibling::*[1]').locator('[role=status]')
            assert not requests and not workers
            with page.expect_request('**/labs/sql.js*attempt=*', timeout=20000):
                run.click()
            expect(status).to_contain_text('DuckDB-Wasm ·', timeout=20000)
            assert len(requests) == 2 and len(workers) == 1
            release.set()
            page.wait_for_timeout(500)
            assert len(workers) == 1
            print('PASS late first response wins while retry stalls; no query replay')

            # Two blocks share the pending module. Stopping one cannot cancel
            # the other or start an extra worker.
            page.close()
            requests.clear()
            workers.clear()
            first.clear()
            page = browser.new_page()
            page.goto(url, wait_until='domcontentloaded')
            blocks = page.locator('pre.museum-runnable')
            first_run = blocks.first.locator('.code-run-btn')
            second_run = blocks.nth(1).locator('.code-run-btn')
            with page.expect_request('**/labs/sql.js*'):
                first_run.click()
            second_run.click()
            first_run.click()
            first.set()
            expect(blocks.first.locator('xpath=following-sibling::*[1]')).to_contain_text('已停止运行')
            result = blocks.nth(1).locator('xpath=following-sibling::*[1]')
            expect(result).to_contain_text('DuckDB-Wasm ·', timeout=30000)
            assert len(requests) == len(workers) == 1, (requests, workers)
            print('PASS shared request, independent cancellation')
        finally:
            first.set()
            release.set()
            browser.close()
            server.shutdown()
