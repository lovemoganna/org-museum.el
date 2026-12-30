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
            if len(requests) <= 2:
                release.wait(45)
        if path.endswith('/labs/worker.js'):
            workers.append(self.path)
        super().do_GET()

    def log_message(self, *args):
        pass


if __name__ == '__main__':
    root = Path(sys.argv[1]).resolve()
    page_path = next((root / 'pages/collected/programming/duckdb-basic-aggregation').glob('*.html'))
    requests, workers, release = [], [], Event()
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
        finally:
            release.set()
            browser.close()
            server.shutdown()
