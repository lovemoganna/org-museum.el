// Exercise the shipped browser bundle against the exact local Wasm, without network.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '../resources/labs');
const nodeProcess = process;
let answer;
global.self = global;
global.location = {href:'http://localhost/worker.js'};
global.postMessage = value => {answer=value;};
global.importScripts = filename => {
  assert.equal(filename, './duckdb.js');
  require(path.join(root, filename));
};
const extensions = [];
global.XMLHttpRequest = class {
  open(method, url) {
    assert.equal(method,'GET');
    assert.match(url, /^http:\/\/localhost\/extensions\/v1\.4\.3\/wasm_mvp\/(parquet|excel|json|icu)\.duckdb_extension\.wasm$/);
    this.path = new URL(url).pathname.slice(1);
  }
  send() {
    this.status = 200;
    this.response = Uint8Array.from(fs.readFileSync(path.join(root,this.path))).buffer;
    extensions.push(this.path);
  }
};
global.fetch = async url => {
  if (String(url) === 'http://localhost/datasets.json') return new Response(JSON.stringify({
    fiat:{users:['uid BIGINT,user_name VARCHAR',[[1,'Alice'],[2,'Bob']]],
      fiat_transactions:['uid VARCHAR',[['1']]],crypto_transactions:['uid VARCHAR',[['1']]],exchange_rates:['rate DOUBLE',[[1]]]}
  }));
  const wasm = url.url || String(url);
  assert.match(wasm,/^http:\/\/localhost\/duckdb-(mvp|eh)\.wasm$/);
  return new Response(fs.readFileSync(path.join(root,new URL(wasm).pathname.slice(1))),
                      {headers:{'Content-Type':'application/wasm'}});
};
require(path.join(root, 'worker.js'));
const data = {orders:[['A',1,100],['B',null,30]],tags:[['X',1],['Z',null]]};
async function run(sql,fixture={}) {
  answer = undefined;
  await self.onmessage({data:{sql,data:fixture}});
  return answer;
}

// Drive both deadlines deterministically, without downloading or sleeping.
async function testDeadlines() {
  const {execute} = await import('../resources/labs/sql.js');
  const original = {Worker:global.Worker, setTimeout:global.setTimeout, clearTimeout:global.clearTimeout};
  const timers = new Set();
  let worker;
  global.Worker = class {
    constructor() { worker = this; this.sent = []; }
    postMessage(message) { this.sent.push(message); }
    deliver(data) { this.onmessage({data}); }
    terminate() { this.terminated = true; }
  };
  global.setTimeout = (fn, ms) => {
    const timer = {fn,ms};
    timers.add(timer);
    return timer;
  };
  global.clearTimeout = timer => timers.delete(timer);
  function deadline(ms) {
    assert.equal(timers.size, 1);
    const [timer] = timers;
    assert.equal(timer.ms, ms);
    return timer;
  }
  try {
    const sql = 'SELECT id FROM orders';
    for (const [sample,flags] of [
      ["CREATE MACRO demo_double(x) AS x*2; SELECT demo_double(3)",{eh:true}],
      ["CREATE TABLE demo_t(id INTEGER PRIMARY KEY); INSERT INTO demo_t VALUES (1)",{eh:true}],
      ["SELECT 'macro' -- primary key",{}],
      ["SELECT 'excel JSON' -- read_parquet current_date",{}],
      ["SELECT json_valid('bad')",{json:true}],
      ["SELECT current_date",{icu:true}],
      ["SELECT to_json(now())",{json:true,icu:true}],
      ["SELECT * FROM read_xlsx('fixtures/employees.xlsx')",{excel:true}],
      ["SELECT * FROM read_parquet('fixtures/users.parquet')",{parquet:true}],
      ["LOAD parquet; LOAD excel",{parquet:true,excel:true}]
    ]) {
      const controller = new AbortController();
      const pending = execute(sample,null,null,controller.signal);
      assert.deepEqual(worker.sent,[{prepare:true,...flags}]);
      const originalWorker = worker;
      controller.abort();
      await assert.rejects(pending,/已停止/);
      assert.equal(worker, originalWorker);
    }
    let ready = 0;
    const slow = execute(sql, data, () => ++ready);
    assert.deepEqual(worker.sent, [{prepare:true}]);
    const first = worker;
    deadline(60000).fn();
    await Promise.resolve();
    assert.notEqual(first, worker);
    assert.ok(first.terminated);
    first.deliver({ready:true});
    assert.equal(ready,0);
    deadline(60000).fn();
    await assert.rejects(slow, /加载超过 60 秒/);
    worker.deliver({ready:true});
    assert.equal(ready, 0);
    assert.ok(worker.terminated);

    const hung = execute(sql, data, () => ++ready);
    deadline(60000);
    worker.deliver({ready:true});
    worker.deliver({ready:true});
    assert.equal(ready, 1);
    assert.deepEqual(worker.sent, [{prepare:true},{sql,data}]);
    deadline(5000).fn();
    await assert.rejects(hung, /执行超过 5 秒/);
    assert.ok(worker.terminated);

    const invalid = execute(sql, data);
    worker.deliver({ready:true});
    worker.deliver({ready:true});
    worker.deliver({error:'invalid',line:3});
    await assert.rejects(invalid, {message:'invalid',line:3});
    assert.equal(timers.size,0);
    assert.ok(worker.terminated);
  } finally {
    Object.assign(global, original);
  }
}
(async () => {
  global.process = undefined; // choose the browser environment in Emscripten
  try { await self.onmessage({data:{prepare:true,excel:true,parquet:true,json:true,icu:true}}); }
  finally { global.process = nodeProcess; }
  assert.deepEqual(answer, {ready:true});
  assert.deepEqual((await run('SELECT sign(-5),sign(0),sign(5);',null)).rows,[[-1,0,1]]);
  for (const q of ["SELECT * FROM 'https://example.invalid/test.csv'", "SELECT * FROM read_csv('a')",
    "SELECT 1; DELETE FROM orders", "INSTALL httpfs", "SELECT * FROM 'local.csv'"])
    assert.ok((await run(q,null)).error,q);
  const inline = sql => run(sql, null);
  assert.deepEqual((await inline("-- 示例\nSELECT 'a--b', 'don''t', 3; -- 完整行")).rows,
                   [['a--b', "don't", 3]]);
  assert.deepEqual((await inline("SELECT dept, SUM(salary) AS total FROM (VALUES ('A',1), ('A',2)) t(dept,salary) GROUP BY dept")).rows,
                   [['A',3]]);
  assert.deepEqual((await inline('SELECT * FROM range(1, 4)')).rows,[[1],[2],[3]]);
  assert.deepEqual((await inline('SELECT weighted_avg(x,w) FROM (VALUES (1,1),(4,2)) t(x,w)')).rows,[[3]]);
  for (const q of ['SELECT 1; -- comment\nDELETE FROM orders', 'SELECT /* test */ 1',
    'SELECT * FROM range(1000000)', 'SELECT generate_series(0,10000)',
    "SELECT lpad('7', 100000, '0')", "SELECT format('{:100000}', 1)",
    "-- example\nSELECT * FROM read_csv('https://example.invalid/data.csv')",
    "SELECT * INTO x FROM (VALUES(1))", "WITH RECURSIVE t AS (SELECT 1) SELECT * FROM t"])
    assert.ok((await inline(q)).error, q);
  console.log('inline: 4 query results and 9 boundary cases passed');
  const series = 'WITH RECURSIVE t(n) AS (VALUES(1) UNION ALL SELECT n+1 FROM t WHERE n < 3) SELECT * FROM t';
  const pivot = "WITH s(item,q,amt) AS (VALUES ('A','Q1',10),('A','Q2',20)) SELECT * FROM (PIVOT s ON q USING SUM(amt) GROUP BY item)";
  const copyChunk = "COPY (SELECT 1 AS id) TO 'chunk_a.csv' (HEADER); ";
  const setup = "CREATE OR REPLACE TEMP TABLE account AS SELECT * FROM (VALUES ('A',10)) t(account_id,balance)";
  assert.deepEqual((await inline(series)).rows, [[1],[2],[3]]);
  assert.equal((await inline(series.replace('VALUES(1)','SELECT 1').replace('< 3','< 150'))).rows.length,150);
  assert.deepEqual((await inline(pivot)).rows,[['A',10,20]]);
  assert.deepEqual((await inline(pivot.replace('Q2','Q1'))).rows,[['A',30]]);
  assert.deepEqual((await inline("SELECT 'NaN'::DOUBLE,isinf('Infinity'::DOUBLE)")).rows,[['NaN',true]]);
  assert.equal((await inline('DESCRIBE SELECT 42 AS x')).rows[0][1],'INTEGER');
  assert.equal((await inline('EXPLAIN SELECT 1')).rows[0][0],'physical_plan');
  for (const q of [series.replace('< 3','< 151'),series.replace('+1','+0'),series.replace('< 3','> 0'),
    pivot.replace('20','1+1'),pivot.replace("('A','Q2',20)",Array(15).fill("('A','Q2',20)").join(',')),
    copyChunk+"SELECT * FROM glob('CHUNK_*.CSV')",copyChunk+"SELECT * FROM glob('../*.csv')",
    "SELECT * FROM glob('chunk_*.csv')","SELECT 1/0,'isinf('",setup+' CROSS JOIN range(151)',
    "EXPLAIN SELECT * FROM read_csv('other.csv')","DESCRIBE SELECT * FROM information_schema.tables",
    "SELECT 1; CREATE INDEX demo_i ON orders(id)","SELECT 1; COMMENT ON TABLE orders IS 'demo'"])
    assert.ok((await inline(q)).error,q);
  assert.deepEqual((await inline(setup)).rows,[['A',10]]);
  assert.deepEqual((await inline(copyChunk+"SELECT * FROM glob('chunk_*.csv')")).results[1].rows,[['chunk_a.csv']]);
  const catalog = await inline("CREATE TABLE demo_meta(id INTEGER); CREATE INDEX demo_i ON demo_meta(id); " +
    "COMMENT ON TABLE demo_meta IS 'lesson'; SELECT index_name FROM duckdb_indexes() WHERE index_name='demo_i'; " +
    "SELECT comment FROM duckdb_tables() WHERE table_name='demo_meta'; " +
    "SELECT table_name FROM information_schema.tables WHERE table_name='demo_meta'");
  assert.deepEqual(catalog.results.slice(-3).map(r=>r.rows),[[['demo_i']],[['lesson']],[['demo_meta']]]);
  console.log('bounded recursion, pivot, previews, inspection, metadata, special numbers and virtual glob passed');
  const batch = await inline("SELECT 'a;b', 'it''s;ok'; -- ; ignored\n SELECT 2; ;");
  assert.deepEqual(batch.results.map(step => step.rows), [[['a;b',"it's;ok"]],[[2]]]);
  const tx = await inline("CREATE TEMP TABLE demo_tx (id INTEGER); BEGIN; INSERT INTO demo_tx VALUES (1); ROLLBACK; SELECT count(*) FROM demo_tx;");
  assert.deepEqual(tx.results.at(-1).rows, [[0]]);
  const restored = await inline("CREATE TABLE tmp_x (id INTEGER); BEGIN; DROP TABLE tmp_x; ROLLBACK; SELECT count(*) FROM tmp_x;");
  assert.deepEqual(restored.results.at(-1).rows, [[0]]);
  const partial = await inline("SELECT 42;\nSELECT id FROM orders;");
  assert.equal(partial.line, 2);
  assert.deepEqual(partial.results[0].rows, [[42]]);
  assert.equal((await inline("SELECT 1;\nSELECT 'bad")).line, 2);
  const blocked = await inline("CREATE TEMP TABLE demo_guard (id INTEGER);\nSELECT 1;\nDELETE FROM orders;");
  assert.equal(blocked.line, 3);
  assert.match(blocked.error, /第 3 条/);
  // The invalid last statement must have blocked creation of the table.
  assert.ok((await inline("CREATE TABLE demo_guard (id INTEGER); SELECT * FROM demo_guard")).results);
  for (const q of ["SELECT 1; SET enable_external_access=true", "SELECT 1; ATTACH 'test.db'",
    "SELECT 1; COPY orders TO 'a.csv'", "SELECT 1; SELECT * FROM read_csv('x')",
    "CREATE TABLE demo_q AS SELECT * FROM read_csv('x'); SELECT 1",
    "CREATE TABLE demo_q (id INTEGER); UPDATE demo_q SET id = read_csv('x')",
    "CREATE TABLE demo_employees (id INTEGER); SELECT 1",
    "CREATE TABLE demo_q (id INTEGER); BEGIN; SELECT 1", "SELECT 1;".repeat(13)])
    assert.ok((await inline(q)).error, q);
  console.log('batch: literals, rollback, preflight and isolation checks passed');
  const join = ' FROM orders AS o LEFT JOIN tags AS t ON o.k = t.k ORDER BY o.id';
  assert.deepEqual((await run('SELECT o.id, t.id' + join,data)).rows,[['A','X'],['B',null]]);
  assert.deepEqual(await run('SELECT id FROM orders WHERE 0;'), {columns:['id'],rows:[]});
  for (const sql of ['SELECT 1;SELECT 2','SELECT 1 -- comment','PRAGMA database_list',
    'SELECT load_extension(1)', 'SELECT * FROM accounts', 'SELECT 1 /* test */',
    'SELECT COALESCE(t.id,'+'9'.repeat(320)+')'+join, 'SELECT '+Array(17).fill(1).join(','),
    'SELECT 1 FROM '+Array(8).fill('orders').join(',')]) {
    assert.ok((await run(sql)).error, sql);
  }
  console.log('worker: 3 valid and 14 negative checks passed');
  assert.equal((await run("\nSELECT 'hello',\n  unsupported FROM orders")).line, 3);
  assert.equal((await run('SELECT id\r\nFROM orders\r\n-- comment')).line, 3);
  assert.equal((await run('SELECT id FROM accounts')).line, undefined);

  assert.match((await inline('CREATE SCHEMA' + ' '.repeat(3001) + 'analytics; CREATE TABLE analytics.t(i INTEGER)')).error,/过长/);
  const schema = await inline('CREATE SCHEMA analytics; CREATE TABLE analytics.t(i INTEGER)');
  assert.deepEqual(schema.results[1].rows,[['analytics','t','i','INTEGER']]);
  const mood = await inline("CREATE TYPE mood AS ENUM('yes','no'); CREATE TABLE people(id INTEGER,state mood)");
  assert.equal(mood.results[1].rows[1][1],"ENUM('yes', 'no')");
  for (const invalid of ['CREATE SCHEMA analytics; CREATE TABLE analytics.t AS SELECT 1',
    "CREATE TYPE mood AS ENUM('x','y'); ATTACH ':memory:' AS aux",
    "SELECT * FROM information_schema.columns", "SELECT * FROM information_schema.tables"])
    assert.ok((await inline(invalid)).error,invalid);
  const tables = await run("SELECT table_schema,table_name FROM information_schema.tables WHERE table_name IN ('users','fiat_transactions','crypto_transactions','exchange_rates') ORDER BY table_name",{museumDataset:'fiat'});
  assert.deepEqual(tables.rows.map(r=>r[1]),['crypto_transactions','exchange_rates','fiat_transactions','users']);
  const columns = await run("SELECT table_name,column_name,data_type FROM information_schema.columns WHERE table_schema='main' AND table_name IN ('users','fiat_transactions') AND column_name='uid'",{museumDataset:'fiat'});
  assert.deepEqual(columns.rows.sort(),[['fiat_transactions','uid','VARCHAR'],['users','uid','BIGINT']]);
  assert.ok((await run('SELECT * FROM information_schema.tables',{museumDataset:'fiat'})).error);
  const csv = await inline("SELECT * FROM read_csv('fixtures/users.csv')");
  assert.deepEqual(csv.rows,[[1,'Alice'],[2,'Bob']]);
  assert.equal(extensions.length,4);
  for (const name of ['excel','parquet','json','icu'])
    assert.deepEqual((await inline('LOAD '+name)).rows,[[name,true]]);
  const parquet = await inline("SELECT * FROM read_parquet('fixtures/users.parquet')");
  assert.deepEqual(parquet.rows,csv.rows);
  for (const ext of ['csv','parquet','xlsx']) {
    const out = await inline("COPY (SELECT 42 AS ID) TO 'chunk_demo."+ext+"' ("+
      (ext==='csv'?'HEADER':'FORMAT '+ext.toUpperCase()+ (ext==='xlsx'?', HEADER true':''))+"); SELECT * FROM read_"+ext+"('chunk_demo."+ext+"')");
    assert.deepEqual(out.results[1].rows,[[42]]);
  }
  for (const sql of [
    "LOAD httpfs; SELECT 1",
    "INSTALL excel; LOAD excel",
    "SELECT * FROM read_xlsx('https://example.invalid/users.xlsx')",
    "SELECT * FROM read_xlsx('fixtures/employees.xlsx',sheet='Other')",
    "SELECT * FROM read_csv('fixtures/../users.csv')",
    "SELECT * FROM read_parquet('https://example.invalid/users.parquet')",
    "SELECT * FROM read_csv('fixtures/users.csv', filename=true, sample_size=99)",
    "COPY (SELECT 1 AS id) TO 'other.csv' (HEADER)",
    "SELECT * FROM read_csv('chunk_demo.csv')",
    "SELECT * FROM read_csv('fixtures/users.csv') JOIN read_csv('secret.csv') USING(uid)",
    "SELECT * FROM read_parquet('fixtures/users.csv')"
  ]) assert.ok((await inline(sql)).error,sql);
  console.log('files: CSV, native Parquet and Excel, round trips, signed local extensions and path restrictions passed');
  assert.deepEqual((await inline("SELECT json_valid('bad'), json_extract('{\"a\":1}', '$.a')")).rows,[[false,'1']]);
  assert.deepEqual((await inline("COPY (SELECT 42 AS id) TO 'chunk_demo.json' (FORMAT JSON); SELECT * FROM read_json('chunk_demo.json')")).results[1].rows,[[42]]);
  assert.ok((await inline("SELECT * FROM read_json('https://example.invalid/users.json')")).error);
  assert.deepEqual((await inline("SELECT (TIMESTAMP '2026-10-01 09:00:00' AT TIME ZONE 'Asia/Shanghai') AT TIME ZONE 'UTC'")).rows,[['2026-10-01T01:00:00.000']]);
  assert.deepEqual((await inline("SELECT (TIMESTAMP '2026-07-01 12:00:00' AT TIME ZONE 'America/New_York') AT TIME ZONE 'UTC', (TIMESTAMP '2026-01-01 12:00:00' AT TIME ZONE 'America/New_York') AT TIME ZONE 'UTC'")).rows,[['2026-07-01T16:00:00.000','2026-01-01T17:00:00.000']]);
  console.log('JSON, ICU, daylight saving and offline file checks passed');
  const seq = await inline("CREATE SEQUENCE tmp_seq START 7; SELECT nextval('tmp_seq'); SELECT nextval('tmp_seq')");
  assert.deepEqual(seq.results.slice(1).map(t=>t.rows), [[[7]],[[8]]]);
  const stmt = "PREPARE q AS SELECT * FROM (VALUES (1,'Alice'),(2,'Bob')) t(id,name) WHERE id >= $1;";
  const prep = await inline(stmt+"EXECUTE q(2); EXECUTE q(3); DEALLOCATE q;");
  assert.deepEqual(prep.results[1].rows, [[2,'Bob']]);
  assert.deepEqual(prep.results[2].rows, []);
  for (const q of [
    "CREATE SEQUENCE test START 1; SELECT nextval('test')",
    "CREATE TEMP SEQUENCE tmp_other START 1; SELECT nextval('tmp_seq')",
    "CREATE MACRO demo_employees(x) AS x*2; SELECT 1",
    "CREATE MACRO demo_fn(x) AS x*2; DELETE FROM demo_fn",
    "CREATE MACRO demo_bad(x) AS read_csv(x); SELECT 1",
    "CREATE MACRO demo_t(d) AS TABLE SELECT * FROM read_csv('x') WHERE id=d; SELECT 1",
    "PREPARE q AS SELECT * FROM read_csv('x') WHERE id >= $1; EXECUTE q(1)",
    stmt+"EXECUTE q(1+2)",stmt+"DEALLOCATE q; EXECUTE q(1)","SELECT 1; EXECUTE q(1)"
  ]) assert.ok((await inline(q)).error,q);
  global.process = undefined;
  try { await self.onmessage({data:{prepare:true,eh:true}}); }
  finally { global.process = nodeProcess; }
  assert.deepEqual(answer, {ready:true});
  const scalar = await inline("CREATE MACRO demo_double(x) AS x*2; SELECT demo_double(3)");
  assert.deepEqual(scalar.results[1].rows, [[6]]);
  const tabular = await inline("CREATE TEMP MACRO get_dept(d) AS TABLE SELECT * FROM (VALUES ('Sales','Alice'),('Tech','Bob')) t(dept,name) WHERE dept=d; SELECT * FROM get_dept('Tech')");
  assert.deepEqual(tabular.results[1].rows, [['Tech','Bob']]);
  const example = (name,value) => 'CREATE TEMP TABLE '+name+'(id INTEGER PRIMARY KEY); INSERT INTO '+name+' VALUES (1); INSERT INTO '+name+' VALUES ('+value+');';
  const expected = {expectError:'duplicate-key'};
  const hit = await run(example('demo_hit',1),expected);
  assert.equal(hit.expectedError.index,3);
  assert.match(hit.expectedError.detail,/Duplicate key/);
  const changed = await run(example('demo_changed',2),expected);
  assert.equal(changed.expectedError,undefined);
  assert.equal(changed.results.length,3);
  assert.match((await inline(example('demo_plain',1))).error,/Duplicate key/);
  const unrelated = await run(example('demo_other','NULL'),expected);
  assert.ok(unrelated.error && !unrelated.expectedError);
  console.log('native macros, sequence, prepared query, primary key and counterexamples passed');
  await testDeadlines();
  console.log('worker: initialization, separate load/execution deadlines and error lines passed');
})().catch(error => {console.error(error);process.exitCode=1;});
