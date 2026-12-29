"""Run on a local build. Delay the real WASM response beyond the SQL deadline."""
import os
import sys
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect


class SlowRuntime(SimpleHTTPRequestHandler):
    def __init__(self, *args):
        super().__init__(*args, directory=sys.argv[1])

    def do_GET(self):
        if urlsplit(self.path).path.endswith('/labs/duckdb-mvp.wasm'):
            time.sleep(6.5)
        super().do_GET()

    def log_message(self, *args):
        pass


def exercise(port):
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv('MUSEUM_TEST_CHROMIUM') or None)
        page = browser.new_page()
        base = f'http://127.0.0.1:{port}/'
        notes = page.request.get(base + 'museum-release.json').json()['notes']
        href, = [n['href'] for n in notes if '/sql-chunk-index/' in n['href']]
        page.goto(base + href + '#lab-sql-win-009', wait_until='domcontentloaded')
        root = page.locator('#lab-sql-win-009')
        root.locator('summary').press('Enter')
        start = time.monotonic()
        root.get_by_label('SQL 查询', exact=True).press('Control+Enter')
        feedback = root.locator('.lab-feedback')
        expect(feedback).to_contain_text('正在加载 DuckDB-Wasm')
        expect(feedback).to_contain_text('核对通过', timeout=20000)
        elapsed = time.monotonic() - start
        assert elapsed >= 6.5
        print(f'PASS delayed DuckDB-Wasm startup and actual query in {elapsed:.2f}s')
        browser.close()


if __name__ == '__main__':
    with ThreadingHTTPServer(('127.0.0.1', 0), SlowRuntime) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            exercise(server.server_port)
        finally:
            server.shutdown()
