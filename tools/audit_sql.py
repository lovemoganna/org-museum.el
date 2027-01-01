"""Offline developer audit. Supply a trusted site build and a trusted runtime directory."""
import argparse
import html
import json
import os
import re
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from collections import Counter
from playwright.sync_api import sync_playwright
from museum_pipeline import SQL_BLOCK, SQL_EXTENSIONS, sample_database


@contextmanager
def local_wasm(assets):
    # Avoid copying a large base64 payload over Playwright for each fresh worker.
    modules = {'/' + name: (assets / name).read_bytes()
               for name in ('duckdb-mvp.wasm', 'duckdb-eh.wasm')}

    class WasmHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path not in modules:
                self.send_error(404)
                return
            wasm = modules[self.path]
            self.send_response(200)
            self.send_header('Content-Type', 'application/wasm')
            self.send_header('Content-Length', str(len(wasm)))
            self.end_headers()
            self.wfile.write(wasm)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(('127.0.0.1', 0), WasmHandler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f'http://127.0.0.1:{server.server_port}/'
        finally:
            server.shutdown()
            thread.join()


def audit(site, assets):
    samples = []
    for page in sorted((site / 'pages').rglob('*.html')):
        text = page.read_text('utf8')
        for index, block in enumerate(SQL_BLOCK.finditer(text), 1):
            if 'data-museum-run="no"' in block[1]:
                continue
            binding = re.search(r'data-museum-dataset="(\w+)"', block[1])
            group = binding[1] if binding else None
            samples.append(dict(dataset=group, page=page.relative_to(site).as_posix(), block=index,
                                sql=html.unescape(block[3])))
            params = re.search(r'data-museum-vars="([^"]+)"', block[1])
            if params:
                values = dict(pair.split("=") for pair in params[1].split(","))
                if not all(re.fullmatch(r"-?[0-9]{1,9}(?:\.[0-9]{1,6})?", v) for v in values.values()):
                    raise ValueError("Invalid SQL parameter")
                samples[-1]["sql"] = re.sub(r"\$([A-Za-z_][A-Za-z_0-9]*)",
                                            lambda m: "(" + values[m[1]] + ")", samples[-1]["sql"])
            if 'data-museum-expect-error="duplicate-key"' in block[1]:
                samples[-1]['expectError'] = 'duplicate-key'
    return execute_samples(samples, assets)


def execute_samples(samples, assets, *, isolated=False, capture=False):
    with local_wasm(assets) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('MUSEUM_TEST_CHROMIUM') or None)
        page = browser.new_page()
        files = {origin + name: assets / name for name in ('worker.js', 'duckdb.js', 'sql.js', *SQL_EXTENSIONS)}
        def intercept(route):
            url = route.request.url
            if url == origin:
                route.fulfill(content_type='text/html', body='<title>Offline SQL audit</title>')
            elif url == origin + 'datasets.json':
                path = assets / 'datasets.json'
                route.fulfill(content_type='application/json', body=path.read_bytes() if path.exists()
                              else sample_database(assets.parents[1]))
            elif url in (origin + 'duckdb-mvp.wasm', origin + 'duckdb-eh.wasm'):
                route.continue_()
            elif url in files:
                route.fulfill(path=files[url])
            else:
                route.abort()
        page.route('**/*', intercept)
        page.goto(origin)
        results = page.evaluate("""async ([queries,isolated,capture]) => {
          const {preparation} = await import('/sql.js');
          let worker;
          function ask(payload, ms) {
            return new Promise((resolve,reject)=>{
              const timer=setTimeout(()=>{worker.terminate(); worker=null; reject(Error('timeout'));},ms);
              worker.onmessage=e=>{clearTimeout(timer);resolve(e.data)};
              worker.onerror=e=>{clearTimeout(timer);reject(Error(e.message))};
              worker.postMessage(payload);
            });
          }
          const rows=[];
          let previous;
          for (const {sql,dataset,index,expectError} of queries.sort((a,b)=>String(a.dataset).localeCompare(String(b.dataset)))) {
            const prepare = preparation(sql,null);
            const fresh = isolated || Object.keys(prepare).length > 1;
            if (fresh || previous !== dataset) { worker?.terminate(); worker=null; previous=dataset; }
            if(!worker) {
              worker=new Worker('/worker.js');
              const reply=await ask(prepare,60000);
              if (!reply.ready) throw Error(reply.error);
            }
            try {
              const data = dataset || expectError ? {museumDataset:dataset,expectError} : null;
              const r=await ask({sql,data},5000);
              if (r.expectedError) {
                rows[index] = {expectedError:r.expectedError};
              } else if (expectError && !r.error) {
                rows[index] = {error:'未触发预期错误'};
              } else if (!r.error && r.results) {
                rows[index] = {steps:r.results.map(s=>({label:s.label,count:s.rows?.length,columns:s.columns?.length}))};
              } else rows[index] = (r.error ? {error:r.error.split('\\n')[0],line:r.line} :
                        {count:r.rows.length,columns:r.columns.length});
              if (capture && !r.error && !r.expectedError) {
                rows[index].tables = (r.results || [r]).map(t=>({
                  columns:t.columns || [], rows:(t.rows || []).slice(0,50), count:t.rows?.length || 0
                }));
              }
              if (fresh || r.results || /\\b(?:create|read_csv|read_parquet|read_xlsx|copy)\\b/i.test(sql)) {worker.terminate();worker=null;}
            } catch(e) {
              if(e.message!=='timeout') throw e;
              rows[index] = {error:'timeout'};
            }
          }
          worker?.terminate();
          return rows;
        }""", [[dict(index=i, **item) for i,item in enumerate(samples)], isolated, capture])
        browser.close()
    return [dict(**s, **r) for s,r in zip(samples,results,strict=True)]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('site', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--assets', type=Path, default=Path(__file__).resolve().parents[1]/'resources/labs')
    args = parser.parse_args()
    rows = audit(args.site, args.assets)
    args.output.write_text(json.dumps(rows,ensure_ascii=False,indent=2),'utf8')
    print(len(rows),Counter(r.get('error','EXPECTED' if 'expectedError' in r else 'OK').split('：')[0][:45] for r in rows).most_common(15))
