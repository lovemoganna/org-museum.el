"""Real authoring round trip for one SQL :var block. Requires Emacs and Playwright."""
import json
import os
from pathlib import Path
import subprocess
import sys
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from museum_pipeline import changed_sql, Invalid

if __name__ == "__main__":
    emacs = os.getenv("EMACS", "emacs")
    sql = "SELECT name, salary+$raise AS increased FROM demo_employees ORDER BY id;"
    note = "#+begin_src sql :var raise=500 :exports code\n" + sql + "\n#+end_src\n"
    row, = changed_sql([("C01", "", note)], emacs)
    assert "salary+(500)" in row["sql"]
    for bad in ["(error)", "foo", "1e20", "1 :var raise=2", "'0'"]:
        try:
            changed_sql([("C01", "", note.replace("raise=500", "raise="+bad))], emacs)
        except Invalid:
            continue
        raise AssertionError(bad)
    with subprocess.Popen([sys.executable, "-X", "utf8", "tools/preview_table.py", "--sql"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=ROOT) as proc:
        try:
            proc.stdin.write(json.dumps(dict(sql=sql, language="sql", vars="raise=500")).encode())
            proc.stdin.close()
            url = proc.stdout.readline().decode().strip()
            with sync_playwright() as pw:
                b = pw.chromium.launch(executable_path=os.getenv("MUSEUM_TEST_CHROMIUM") or None)
                p = b.new_page()
                p.goto(url)
                field = p.locator(".museum-sql-vars input")
                assert field.input_value() == "500"
                run = p.locator(".code-run-btn")
                alice = p.locator(".museum-query-output tr").filter(has_text="Alice").first
                run.click()
                assert "5500" in alice.inner_text(timeout=60000)
                field.fill("600")
                assert not alice.count()
                field.press("Enter")
                assert "5600" in alice.inner_text(timeout=60000)
                field.fill("5; DROP TABLE t")
                run.click()
                p.locator(".museum-query-output").get_by_text("请输入数字", exact=False).wait_for(timeout=3000)
                p.get_by_text("重置参数").click()
                assert field.input_value() == "500"
                b.close()
                print("PASS :var 500 -> Alice 5500, 600 -> 5600, blocked invalid, reset")
        finally:
            proc.terminate()
