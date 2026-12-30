// A fresh worker owns one code block and one disposable database.
export function preparation(sql, data) {
  const prepare = {prepare:true};
  if (!data || data.museumDataset || data.expectError) {
    const code = sql.replace(/'(?:''|[^'])*'|--[^\r\n]*/g, ' ');
    if (/\b(?:read_parquet|parquet)\b/i.test(code)) prepare.parquet = true;
    if (/\b(?:read_xlsx|xlsx|excel)\b/i.test(code)) prepare.excel = true;
    if (/\b(?:read_json|json(?:_\w+)?|from_json|to_json)\b/i.test(code)) prepare.json = true;
    if (/\b(?:icu|current_date|current_timestamp|now|timestamptz|timezone|to_timestamp|at\s+time\s+zone)\b/i.test(code)) prepare.icu = true;
    // Only the exception-handling build preserves native binder/constraint
    // errors. Extension binaries are pinned to the MVP build.
    if (Object.keys(prepare).length === 1 && /\b(?:macro|primary\s+key)\b/i.test(code))
      prepare.eh = true;
  }
  return prepare;
}

export async function execute(sql, data, onReady, signal, progress) {
  const prepare = preparation(sql, data);
  const extensions = Object.keys(prepare).slice(1).filter(k => k !== 'eh').map(k => k.toUpperCase());
  const loading = '正在加载 DuckDB-Wasm' + (extensions.length ? '（' + extensions.join(' / ') + '）' : '') + '…';
  progress?.(loading);
  try {
    return await attempt(sql, data, onReady, signal, prepare);
  } catch (error) {
    // Never replay a query, even if its result was lost.
    if (!error.startup || signal?.aborted) throw error;
    progress?.('首次加载失败，正在重试 · ' + loading);
    return attempt(sql, data, onReady, signal, prepare);
  }
}

function attempt(sql, data, onReady, signal, prepare) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(signal.reason);
    const worker = new Worker(new URL('./worker.js?duckdb=5', import.meta.url));
    let running = false, done = false;
    let timer = setTimeout(() => finish({error:'DuckDB-Wasm 加载超过 60 秒，请检查网络后重试。'}), 60000);
    function cancel() { finish({error:'已停止运行'}); }
    signal?.addEventListener('abort', cancel);
    function finish(result) {
      if (done) return;
      done = true;
      signal?.removeEventListener('abort', cancel);
      clearTimeout(timer);
      worker.terminate();
      if (result.error) {
        const error = new Error(result.error);
        error.startup = !running;
        if (Number.isInteger(result.line) && result.line > 0) error.line = result.line;
        if (result.results) error.results = result.results;
        reject(error);
      } else resolve(result);
    }
    worker.onmessage = event => {
      if (done) return;
      if (!event.data.ready) return finish(event.data);
      if (running) return;
      running = true;
      clearTimeout(timer);
      timer = setTimeout(() => finish({error:'执行超过 5 秒，请简化查询。'}), 5000);
      try {
        onReady?.();
        worker.postMessage({sql, data});
      } catch (error) { finish({error:String(error.message || error)}); }
    };
    worker.onerror = () => finish({error:running ? 'DuckDB-Wasm 执行失败，请重试。' : 'DuckDB-Wasm 加载失败，请检查网络后重试。'});
    worker.postMessage(prepare);
  });
}
