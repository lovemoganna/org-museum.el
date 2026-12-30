import {createDuckDB,ConsoleLogger,BROWSER_RUNTIME} from './node_modules/@duckdb/duckdb-wasm/dist/duckdb-browser-blocking.mjs';
self.startDuckDB = async function(url, eh = false) {
 const bundle = {mainModule:url,mainWorker:null};
 const db = await createDuckDB(eh ? {mvp:bundle,eh:bundle} : {mvp:bundle},new ConsoleLogger(),BROWSER_RUNTIME);
 await db.instantiate();
 db.open({allowUnsignedExtensions:false,query:{castDecimalToDouble:true}});
 return db.connect();
};
