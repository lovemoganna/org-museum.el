"""Serve one SQL block, table or declared lesson on a temporary loopback URL."""
import html
import json
import re
import secrets
import sys
import time
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from museum_pipeline import (window_panel, DATASETS, SQL_RUNTIME, Invalid, format_sql_batch, metadata, lab_anchor,
                             sample_database, sql_context, sql_dataset)

ASSETS = Path(__file__).resolve().parents[1] / "resources" / "labs"


def declared_lab(text):
    try:
        item = json.loads(text)
        anchor, value = item["anchor"], item["value"]
        if not all(isinstance(x, str) and x.splitlines() == [x] for x in (anchor, value)):
            raise Invalid("实验声明与 CUSTOM_ID 必须各占一行")
        # Send only the two fields that the publisher needs for this section.
        source = f"* Preview\n:PROPERTIES:\n:CUSTOM_ID: {anchor}\n:END:\n#+MUSEUM_LAB: {value}\n"
        return metadata(source)["_labs"][0]
    except (KeyError, IndexError, ValueError, TypeError, RecursionError):
        raise Invalid("实验校验失败，请核对当前标题的 CUSTOM_ID、实验声明及预期结果") from None


def render(text, nonce, route="", lab=None):
    if lab is None:
        meta = metadata(text)
        if len(meta.get("_tables", {})) != 1 or len(meta.get("_labs", [])) != 1:
            raise Invalid("请选择一个表格实验")
        lab = meta["_labs"][0]
    data = html.escape(json.dumps(lab, ensure_ascii=False, allow_nan=False))
    css = "\n".join((ASSETS / name).read_text(encoding="utf-8")
                    for name in ("labs.css", "general.css"))
    section = f'<section id="lab-{html.escape(lab_anchor(lab))}" data-museum-lab="{data}">实验未能加载，请检查浏览器脚本设置。</section>'
    if lab["v"] == 1:
        script = f'<script type="module" src="{route}/labs/ui.js"></script>'
    else:
        js = (ASSETS / "general.js").read_text(encoding="utf-8")
        script = f'<script type="module" nonce="{nonce}">' + js + """
const previewRoot = document.querySelector('[data-museum-lab]');
mount(previewRoot, JSON.parse(previewRoot.dataset.museumLab));
</script>"""
    return ("""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>当前实验 · Org Museum</title><style>
:root {color-scheme:light dark;--museum-text:CanvasText;--museum-surface:Canvas;
--museum-surface-muted:color-mix(in srgb,CanvasText 5%,Canvas);
--museum-border-soft:color-mix(in srgb,CanvasText 20%,Canvas);
--museum-control-border:color-mix(in srgb,CanvasText 45%,Canvas);
--museum-text-muted:color-mix(in srgb,CanvasText 72%,Canvas);
--museum-accent:light-dark(#00685d,#73daca);--museum-focus-ring:var(--museum-accent);
--museum-sans-font:system-ui,sans-serif;--museum-mono-font:monospace}
body {max-width:980px;margin:3rem auto;padding:0 1rem;font-family:var(--museum-sans-font)}
small {color:var(--museum-text-muted)}
""" + css + """</style><body class="museum-labs-page"><main id="content">
<small>Org Museum　/　当前实验预览　·　修改不会写回笔记　·　下次预览时失效，最长 10 分钟</small>
""" + section + '</main>' + script + '</body></html>').encode("utf-8")


ENGINE = ASSETS.parents[1]
SQL_FILES = {"labs/window.js", "labs/window.css", "org-museum.css", "org-museum-theme.js", "highlight.min.js",
             "highlight.monokai.min.css", "fonts/NotoSansCJKsc-VF-v2.004.woff2",
             "fonts/VictorMono-Roman-v1.564.woff2", "fonts/VictorMono-Italic-v1.564.woff2"}
SQL_FILES.update("labs/" + name for name in SQL_RUNTIME if name.endswith((".js", ".wasm")))
TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".wasm": "application/wasm", ".woff2": "font/woff2"}


def render_sql(text, nonce, route):
    try:
        data = json.loads(text)
    except ValueError:
        raise Invalid("无法读取 SQL 预览参数") from None
    if not isinstance(data, dict) or not isinstance(data.get("sql"), str):
        raise Invalid("请选择 SQL 源块")
    sql = data["sql"].strip()
    lang, group = data.get("language"), data.get("dataset")
    if (lang not in ("sql", "duckdb") or data.get("run") not in (None, "yes", "no")
            or data.get("expected") not in (None, "duplicate-key")
            or (group is not None and (not isinstance(group, str) or group not in DATASETS))):
        raise Invalid("请检查 SQL 源块起始行")
    disabled = data.get("run") == "no"
    if not sql or (not disabled and len(sql) > 12000):
        raise Invalid("SQL 不能为空，可运行块最多 12000 字符")
    group = None if disabled else group or sql_dataset(sql)
    attrs = ""
    if disabled:
        reason = sql_context(sql, False) or "仅展示"
        attrs = f' data-museum-run="no" data-museum-context="{html.escape(reason)}"'
    else:
        if data.get("vars"):
            spec = data["vars"]
            if not isinstance(spec, str) or len(spec.split(",")) > 8 or not all(
                    re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,31}=-?[0-9]{1,9}(?:\.[0-9]{1,6})?", v)
                    for v in spec.split(",")):
                raise Invalid("无效的 SQL 数值参数")
            attrs += f' data-museum-vars="{spec}"'
        if group:
            attrs += f' data-museum-dataset="{group}"'
        if data.get("expected"):
            attrs += ' data-museum-expect-error="duplicate-key"'
    try:
        shown = sql if len(sql) > 12000 else format_sql_batch([sql], ENGINE, timeout=3)[sql]
    except (OSError, subprocess.TimeoutExpired, Invalid, ValueError):
        raise Invalid("SQL 格式化失败，请检查 Node.js 和本地发布器") from None
    panel = assets = ""
    if data.get("previous") and not disabled:
        if group != "employees" or data.get("expected") or not isinstance(data["previous"], str):
            raise Invalid("请使用可运行的 employees 窗口查询")
        panel = window_panel([data["previous"], sql], json.loads(sample_database(ENGINE))["employees"]["demo_events"][1])
        assets = f'<link rel="stylesheet" href="{route}/labs/window.css"><script type="module" src="{route}/labs/window.js"></script>'
    hint = "仅展示" if disabled else "点击「运行」执行" + (f" · 示例数据 {group}" if group else "")
    if not disabled and data.get("expected"):
        hint += " · 预期主键冲突"
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SQL 本地预览 · Org Museum</title>{assets}
<link rel="stylesheet" href="{route}/highlight.monokai.min.css">
<link rel="stylesheet" href="{route}/org-museum.css">
<style>
body.preview {{display:flow-root;margin:0;padding:0;min-height:100vh}}
.preview #content.article-container {{display:block;max-width:980px!important;width:calc(100% - 48px);margin:8vh auto;padding:0;border:0;box-shadow:none;background:transparent}}
.preview header {{margin-bottom:1.5rem}}
.preview header h1 {{font-size:1.5rem;margin:0 0 .5rem}}
.preview header p {{font-size:.9rem;margin:0;color:var(--museum-text-muted)}}
</style></head><body class="preview"><main id="content" class="article-container">
<header><h1>SQL 本地预览</h1><p>{hint} · 修改不会写回笔记 · 下次预览时失效，最长 10 分钟</p></header>
<div class="org-src-container"><pre class="src src-{lang}"{attrs}><code class="language-sql">{html.escape(shown)}</code></pre></div>
{panel}</main><script src="{route}/highlight.min.js"></script>
<script src="{route}/org-museum-theme.js"></script>
<script nonce="{nonce}">
const pre = document.querySelector("pre.src"), code = pre.querySelector("code");
if (window.hljs) hljs.highlightElement(code);
window.orgMuseumPrepareCodeBlock(pre,code,"{lang}");
pre.museumSetCodeExpanded(true);
</script></body></html>""".encode("utf8")


def serve(text, sql=False, declared=False):
    nonce = secrets.token_urlsafe(24)
    route = "/" + secrets.token_urlsafe(24)
    lab = declared_lab(text) if declared else None
    page = render_sql(text, nonce, route) if sql else render(text, nonce, route, lab)
    files = SQL_FILES if sql else set()
    if lab and lab["v"] == 1:
        files = {"labs/ui.js", "labs/runtime.js", "labs/sql.js", "labs/worker.js",
                 "labs/duckdb.js", "labs/duckdb-mvp.wasm", "highlight.min.js"}
    policy = f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; frame-ancestors 'none'"
    if files:
        policy = (f"default-src 'none'; script-src 'self' 'nonce-{nonce}' 'wasm-unsafe-eval'; "
                  "style-src 'self' 'unsafe-inline'; font-src 'self'; worker-src 'self'; "
                  "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")

    class Preview(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                return self.send_error(403)
            path = self.path.partition("?")[0]
            if path == route:
                content, kind = page, "text/html; charset=utf-8"
            elif files and path.startswith(route + "/"):
                name = path[len(route) + 1:]
                if sql and name == "labs/datasets.json":
                    content, kind = sample_database(ENGINE), "application/json"
                elif name in files:
                    content = (ASSETS.parent / name).read_bytes()
                    kind = TYPES[Path(name).suffix]
                else:
                    return self.send_error(404)
            else:
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "private, max-age=600" if kind == "application/wasm" else "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", policy)
            self.end_headers()
            self.wfile.write(content)

    with ThreadingHTTPServer(("127.0.0.1", 0), Preview) as server:
        print(f"http://127.0.0.1:{server.server_port}{route}", flush=True)
        end = time.monotonic() + 600
        server.timeout = 1
        while time.monotonic() < end:
            server.handle_request()


if __name__ == "__main__":
    try:
        serve(sys.stdin.read(), sql=sys.argv[1:] == ["--sql"], declared=sys.argv[1:] == ["--lab"])
    except Invalid as exc:
        sys.exit(str(exc))
