"""Isolated proof that an unseen rule can reuse a scope and its PlantUML layout."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import threading

from playwright.sync_api import sync_playwright


def run(root):
    engine = Path(__file__).resolve().parents[1]
    labs = root / "resources/labs"
    labs.mkdir(parents=True)
    (root / "tools").mkdir()
    for name in ("museum_pipeline.py", "rule_lab.py"):
        shutil.copy(engine / "tools" / name, root / "tools")
    for name in ("atoms.org", "atoms.sha256", "m10.org", "m10.wbs.json", "rule.js", "rule.css",
                 "style-ink-and-signal.puml", "withdrawal.org", "withdrawal.wbs.json"):
        shutil.copy(engine / "resources/labs" / name, labs)
    # Only the catalog entry and Org lesson change. No new code or diagram.
    with (labs / "atoms.org").open("a", encoding="utf8") as stream:
        stream.write("| lesson | event | 金额边界练习 | 500 |\n")
    text = (labs / "m10.org").read_text("utf8").replace("事件金额阈值", "金额边界练习")
    text = text.replace("金额 100", "金额 200").replace("100 改成 99", "200 改成 199")
    (labs / "lesson.org").write_text(text, encoding="utf8")
    program = r"""
    (let ((org-museum--preview-script (expand-file-name "tools/preview_table.py"))
          (org-museum-source-sync-python (getenv "TEST_PYTHON")))
      (with-temp-buffer
        (org-mode)
        (cl-letf (((symbol-function 'completing-read)
                   (lambda (_prompt choices &rest _)
                     (or (car (assoc "lesson · 金额边界练习" choices)) (error "Missing option")))))
          (call-interactively #'org-museum-rule))
        (write-region (point-min) (point-max) "article.org")))
    """
    subprocess.run([os.getenv("MUSEUM_EMACS", "emacs"), "-Q", "--batch", "-L", str(engine),
                    "-l", "org-museum-interactive", "--eval", program], check=True, cwd=root,
                   env=dict(os.environ, TEST_PYTHON=sys.executable), timeout=40)
    declaration = (root / "article.org").read_text("utf8")
    assert declaration.strip() == "#+MUSEUM_RULE: lesson"
    sys.path.insert(0, str(root / "tools"))
    import museum_pipeline as publisher
    rule = publisher.metadata(declaration)["_rules"][0][1]
    site = root / "site"
    assets = site / "resources/labs"
    assets.mkdir(parents=True)
    (site / "index.html").write_text('<html><head><meta charset="utf-8"></head>'
                                     '<body><p>MuseumRuleSlotV1lesson</p></body></html>', encoding="utf8")
    publisher.inject_rule(site, {"href":"index.html"}, assets, root, rule)
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(site))) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                page = browser.new_page()
                page.goto(f"http://127.0.0.1:{server.server_port}/")
                lab = page.locator("#lab-lesson")
                status = lab.locator("[role=status]")
                assert lab.locator("svg:visible [data-threshold]").text_content() == "200"
                for raw, expected in [("199","未命中规则"),("200","命中规则"),("","未知 · 证据不足")]:
                    lab.locator("[type=number]").first.fill(raw)
                    assert status.inner_text() == expected
                browser.close()
        finally:
            server.shutdown()
    assert not (labs / "lesson.wbs.json").exists()
    print("PASS: Org-only variant, Emacs selection, publisher binding, reused SVG, Chromium 199/200/unknown")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        run(Path(folder))
