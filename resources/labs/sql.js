// A fresh worker owns one code block and one disposable database.
export function execute(sql, data, onReady, signal) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(signal.reason);
    const worker = new Worker(new URL('./worker.js?duckdb=2', import.meta.url));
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
    // Don't send the query until the WASM runtime has finished initializing.
    const prepare = {prepare:true};
    if (!data || data.museumDataset) {
      const code = sql.replace(/'(?:''|[^'])*'|--[^\r\n]*/g, ' ');
      if (/\b(?:read_parquet|parquet)\b/i.test(code)) prepare.parquet = true;
      if (/\b(?:read_xlsx|xlsx|excel)\b/i.test(code)) prepare.excel = true;
    }
    worker.postMessage(prepare);
  });
}
