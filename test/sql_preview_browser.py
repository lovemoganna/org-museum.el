"""Offline smoke test for the temporary SQL preview and the shipped DuckDB runtime."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def preview(sql, **options):
    proc = subprocess.Popen([sys.executable, "-X", "utf8", str(ROOT / "tools/preview_table.py"), "--sql"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf8")
    try:
        proc.stdin.write(json.dumps(dict(sql=sql, language="duckdb", **options)))
        proc.stdin.close()
        url = proc.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:"), url
        yield url
    finally:
        proc.terminate()
        proc.wait(timeout=10)
        proc.stdout.close()


def check(browser, serve=preview, shots=None):
    cases = [
        ("select name,salary from demo_employees order by salary desc;", {}, "Bob"),
        ("SELECT count(*) FROM users", {"dataset": "fiat"}, "3"),
        ("CREATE TEMP TABLE demo_t(id INTEGER PRIMARY KEY); INSERT INTO demo_t VALUES (1); "
         "INSERT INTO demo_t VALUES (1);", {"expected": "duplicate-key"}, "符合预期"),
        ("SELECT * FROM read_parquet('fixtures/users.parquet')", {}, "Alice"),
        ("SELECT * FROM read_xlsx('fixtures/employees.xlsx')", {}, "Alice"),
        ("SELECT '</code><script>throw 42</script>'", {"run": "no"}, None),
    ]
    for i, (sql, options, wanted) in enumerate(cases):
        with serve(sql, **options) as url:
            page = browser.new_page(viewport={"width": 1360, "height": 850}, color_scheme="dark" if i == 2 else "light")
            errors, urls = [], []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda r: urls.append(r.url))
            page.on("response", lambda r: errors.append(r.status) if r.status >= 400 else None)
            page.on("requestfailed", lambda r: errors.append((r.url.removeprefix(url),r.failure)))
            response = page.goto(url)
            page.evaluate("document.fonts.ready")
            assert response.headers["cache-control"] == "no-store"
            assert "PRIVATE_NEIGHBOR" not in response.text()
            assert page.request.get(url + "/notes/private.org").status == 404
            assert page.request.get("http://" + urlsplit(url).netloc + "/labs/sql.js").status == 404
            pre = page.locator("pre.src")
            expect(pre.locator(".hljs-keyword").first).to_be_visible()
            assert abs(pre.bounding_box()["width"] - 980) <= 1
            assert not any(".wasm" in u or "datasets.json" in u for u in urls)
            if wanted:
                pre.locator(".code-run-btn").click()
                output = page.locator(".museum-query-output")
                expect(output.locator("[role=status]")).to_have_text(re.compile("^(DuckDB-Wasm ·|符合预期|未能运行)"), timeout=60000)
                assert wanted in output.inner_text(), output.inner_text()
                assert "未能运行" not in output.inner_text()
                if shots and i in (0, 2):
                    page.screenshot(path=str(shots / f"preview{i}.png"))
                if i == 0:
                    assert output.locator("td").all_text_contents() == ["Bob","7000","Charlie","6000","Alice","5000"]
                    assert "\n" in pre.locator("code").text_content()
                    pre.locator(".code-edit-btn").click()
                    draft = pre.locator("textarea")
                    draft.fill("select 41+1 as x;")
                    pre.locator(".code-format-btn").click()
                    expect(draft).to_have_value(re.compile(r"[\s\S]*\n"))
                    draft.press("Control+Enter")
                    expect(output.locator("td")).to_have_text("42", timeout=30000)
                    draft.fill("ATTACH 'not-allowed' AS demo")
                    draft.press("Control+Enter")
                    expect(output).to_contain_text("未能运行", timeout=30000)
            else:
                assert pre.locator(".code-run-btn").count() == 0
                assert pre.locator("code script").count() == 0
                assert "</code><script>" in pre.locator("code").text_content()
                assert "仅展示" in pre.inner_text()
            assert all(u == url or u.startswith(url + "/") for u in urls), urls
            assert not errors, (errors, [u.removeprefix(url) for u in urls])
            print(i, wanted or "display only", "passed", flush=True)
            page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("MUSEUM_TEST_CHROMIUM") or None)
        check(browser)
        browser.close()
