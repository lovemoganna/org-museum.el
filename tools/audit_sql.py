"""Offline developer audit. Supply a trusted site build and a trusted runtime directory."""
import argparse
import html
import json
import os
from pathlib import Path
from collections import Counter
from playwright.sync_api import sync_playwright
from museum_pipeline import SQL_BLOCK


def audit(site, assets):
    samples = []
    for page in sorted((site / 'pages').rglob('*.html')):
        text = page.read_text('utf8')
        for index, block in enumerate(SQL_BLOCK.finditer(text), 1):
            samples.append(dict(page=page.relative_to(site).as_posix(), block=index,
                                sql=html.unescape(block[3])))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('MUSEUM_TEST_CHROMIUM') or None)
        page = browser.new_page()
        origin = 'http://127.0.0.1/'
        files = {origin + name: assets / name for name in ('worker.js', 'duckdb.js', 'duckdb-mvp.wasm')}
        def intercept(route):
            url = route.request.url
            if url == origin:
                route.fulfill(content_type='text/html', body='<title>Offline SQL audit</title>')
            elif url in files:
                route.fulfill(path=files[url])
            else:
                route.abort()
        page.route('**/*', intercept)
        page.goto(origin)
        results = page.evaluate("""async queries => {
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
          for (const sql of queries) {
            if(!worker) {
              worker=new Worker('/worker.js');
              const reply=await ask({prepare:true},60000);
              if (!reply.ready) throw Error(reply.error);
            }
            try {
              const r=await ask({sql,data:null},5000);
              rows.push(r.error ? {error:r.error.split('\\n')[0],line:r.line} :
                        {count:r.rows.length,columns:r.columns.length});
            } catch(e) {
              if(e.message!=='timeout') throw e;
              rows.push({error:'timeout'});
            }
          }
          worker?.terminate();
          return rows;
        }""", [item['sql'] for item in samples])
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
    print(len(rows),Counter(r.get('error','OK').split('：')[0][:45] for r in rows).most_common(15))
