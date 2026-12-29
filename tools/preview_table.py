"""Serve one validated Org table experiment on a temporary loopback URL."""
import html
import json
import secrets
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from museum_pipeline import Invalid, metadata

ASSETS = Path(__file__).resolve().parents[1] / "resources" / "labs"


def render(text, nonce):
    meta = metadata(text)
    if len(meta.get("_tables", {})) != 1 or len(meta.get("_labs", [])) != 1:
        raise Invalid("请选择一个表格实验")
    data = html.escape(json.dumps(meta["_labs"][0], ensure_ascii=False))
    css = "\n".join((ASSETS / name).read_text(encoding="utf-8")
                    for name in ("labs.css", "general.css"))
    js = (ASSETS / "general.js").read_text(encoding="utf-8")
    section = f'<section data-museum-lab="{data}">实验未能加载，请检查浏览器脚本设置。</section>'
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
<small>Org Museum　/　当前实验预览　·　网页修改不会写回笔记</small>
""" + section + f'</main><script type="module" nonce="{nonce}">' + js + """
const previewRoot = document.querySelector('[data-museum-lab]');
mount(previewRoot, JSON.parse(previewRoot.dataset.museumLab));
</script></body></html>""").encode("utf-8")


def serve(text):
    nonce = secrets.token_urlsafe(24)
    page = render(text, nonce)
    route = "/" + secrets.token_urlsafe(24)

    class Preview(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path != route:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(page)

    with ThreadingHTTPServer(("127.0.0.1", 0), Preview) as server:
        print(f"http://127.0.0.1:{server.server_port}{route}", flush=True)
        end = time.monotonic() + 600
        server.timeout = 1
        while time.monotonic() < end:
            server.handle_request()


if __name__ == "__main__":
    try:
        serve(sys.stdin.read())
    except Invalid as exc:
        sys.exit(str(exc))
