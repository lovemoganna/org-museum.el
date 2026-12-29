import {createDuckDB,ConsoleLogger,BROWSER_RUNTIME} from './node_modules/@duckdb/duckdb-wasm/dist/duckdb-browser-blocking.mjs';
self.startDuckDB = async function(url) {
 const db = await createDuckDB({mvp:{mainModule:url,mainWorker:null}},new ConsoleLogger(),BROWSER_RUNTIME);
 await db.instantiate();
 db.open({allowUnsignedExtensions:false,query:{castDecimalToDouble:true}});
 return db.connect();
};
