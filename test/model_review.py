"""Review the current Org buffer against an isolated export. Never write to the checkout."""
import functools
import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE / "tools"))
import museum_pipeline as pipeline

ARTICLE = Path("notes/knowledge/local-ontology-model-index") / (pipeline.MODEL_INDEX + ".org")


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def candidate(text):
    meta = pipeline.metadata(text)
    if meta.get("WIKI_ID") != pipeline.MODEL_INDEX:
        raise pipeline.Invalid("请在局部本体模型库中运行")
    pending = pipeline.model_reviews(text, meta)
    lines = text.splitlines(keepends=True)
    for row in sorted(pending, key=lambda r: r["slot"], reverse=True):
        i = row["slot"]
        lines[i:i + int(row["old"] is not None)] = [row["stamp"] + "\n"]
    result = "".join(lines)
    pipeline.check_model_reviews(result, pipeline.metadata(result))
    return result, pending


def review(root, emacs, text):
    proposed, pending = candidate(text)
    env = dict(os.environ, PYTHONUTF8="1", PYTHONUNBUFFERED="1")
    env.pop("PYTHONOPTIMIZE", None)
    with tempfile.TemporaryDirectory(prefix="museum-review-") as tmp:
        clone, site = Path(tmp) / "notes-repo", Path(tmp) / "site"
        # Only this buffer and the committed snapshot of other notes are reviewed.
        subprocess.run(["git", "clone", "--quiet", "--local", str(root), str(clone)],
                       check=True, timeout=180)
        source = clone / ARTICLE
        if source.is_symlink() or not source.resolve().is_relative_to(clone) or not source.is_file():
            raise pipeline.Invalid("模型库源文件路径无效")
        source.write_bytes(proposed.encode())
        # Reject wrong static answers before spending time exporting the site.
        env["MUSEUM_ONTOLOGY_ORG"] = str(source)
        subprocess.run([sys.executable, str(ENGINE / "test/test_ontology_static.py"), "-v"],
                       cwd=tmp, env=env, check=True, timeout=120)
        print("正在隔离目录导出模型库…", flush=True)
        pipeline.build(clone, ENGINE, site, emacs)
        handler = functools.partial(QuietHandler, directory=str(site))
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                path = ARTICLE.relative_to("notes").with_suffix(".html").as_posix()
                url = f"http://127.0.0.1:{server.server_port}/pages/collected/{path}"
                subprocess.run([sys.executable, str(ENGINE / "test/ontology_audit.py"), url, str(source)],
                               cwd=tmp, env=env, check=True, timeout=1200)
            finally:
                server.shutdown()
                thread.join()
        if candidate(text) != (proposed, pending):
            raise pipeline.Invalid("核验期间规则发生变化，请重新运行")
    return pending


if __name__ == "__main__":
    try:
        result = review(Path(sys.argv[1]).resolve(), sys.argv[2], sys.stdin.read())
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
    print("MUSEUM-REVIEW " + json.dumps(result, ensure_ascii=False))
