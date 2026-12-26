// A fresh worker owns one query and one disposable database.
export function execute(sql, data) {
  return new Promise((resolve, reject) => {
    const worker = new Worker(new URL('./worker.js', import.meta.url));
    const timer = setTimeout(() => finish({error:'执行超过 5 秒，请简化查询。'}), 5000);
    function finish(result) {
      clearTimeout(timer);
      worker.terminate();
      if (result.error) reject(new Error(result.error));
      else resolve(result);
    }
    worker.onmessage = event => finish(event.data);
    worker.onerror = () => finish({error:'SQLite 加载失败，请检查本地资源。'});
    worker.postMessage({sql, data});
  });
}
