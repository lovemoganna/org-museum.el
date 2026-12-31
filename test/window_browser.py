"""Exercise the two original window queries via the local preview or a built article."""
import sys
import re
from pathlib import Path
from contextlib import nullcontext
from sql_preview_browser import preview, expect, sync_playwright


def verify(page, url, shot=None):
    errors, requests = [], []
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("request",lambda r:requests.append(r.url))
    page.goto(url,wait_until="domcontentloaded",timeout=60000)
    panel = page.locator(".window-lab")
    expect(panel).to_have_count(1)
    assert not any(".wasm" in u for u in requests)
    panel.locator("summary").click()
    field = panel.locator("input[type=time]")
    def totals(a,b):
        try:
            expect(panel.locator("tfoot td")).to_have_text([str(a),str(b)],timeout=28000)
        except Exception:
            print(panel.inner_text(),errors,flush=True)
            raise
    totals(150,200)
    for value,a,b in [("09:59:59",150,200),("10:00:00",150,150),("10:20:00",150,150),("08:20:00",150,200)]:
        field.fill(value)
        expect(panel.locator("tbody .wf-changing td").first).to_have_text(value,timeout=15000)
        totals(a,b)
        print(value,a,b,flush=True)
        if shot and value=="09:59:59":
            panel.screenshot(path=shot)
        if value=="10:20:00":
            panel.locator("select").select_option("103")
            totals(250,250)
            expect(panel.locator("tbody tr").nth(3).locator("td").last).to_contain_text("计入")
            panel.locator("select").select_option("105")
    panel.locator("select").select_option("104")
    panel.get_by_role("button",name="恰在起点").click()
    totals(150,150)
    expect(panel.locator("select")).to_have_value("105")
    field.fill("11:00:01")
    expect(panel.locator("tfoot")).to_have_count(0)
    field.fill("")
    expect(panel.locator(".wf-note")).to_contain_text("请填写")
    for label in ["恰在起点","起点前 1 秒","恰在起点"]:
        panel.get_by_role("button",name=label).click()
    totals(150,150)
    panel.get_by_role("button",name="重置").click()
    totals(150,200)
    assert any(".wasm" in u for u in requests)
    if "/pages/" in url:
        prior = page.locator("pre.src-sql").nth(9)
        prior.locator(".code-run-btn").click()
        expect(page.locator(".museum-query-output")).to_contain_text("200",timeout=30000)
        page.evaluate("document.documentElement.dataset.theme='dark'")
        if shot:
            panel.screenshot(path=shot.replace(".png","-dark.png"))
        static=page.context.browser.new_page(java_script_enabled=False)
        static.goto(url,wait_until="domcontentloaded")
        expect(static.locator("pre.src-sql")).to_have_count(15)
        expect(static.locator("pre.src-sql").nth(9)).to_contain_text("last_hour_sum")
        static.close()
        print("static and independent run passed",flush=True)
    assert not errors,errors
    print("PASS",flush=True)


if __name__=="__main__":
    path=sys.argv[1]
    if path.startswith("http"):
        service=nullcontext(path)
    else:
        text=Path(path).read_text(encoding="utf8")
        q=re.findall(r"(?is)#\+begin_src sql[^\n]*\n(.*?)#\+end_src",text)
        service=preview(q[9],previous=q[8])
    with service as url, sync_playwright() as pw:
        browser=pw.chromium.launch(channel="chrome")
        try:
            verify(browser.new_page(viewport={"width":1400,"height":920}),url,sys.argv[2] if len(sys.argv)>2 else None)
        finally:
            browser.close()
