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
    fiat:{users:['uid BIGINT,user_name VARCHAR',[[1,'Alice'],[2,'Bob']]]}
  }));
  assert.equal(url.url || String(url), 'http://localhost/duckdb-mvp.wasm');
  return new Response(fs.readFileSync(path.join(root,'duckdb-mvp.wasm')),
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
  await testDeadlines();
  console.log('worker: initialization, separate load/execution deadlines and error lines passed');
})().catch(error => {console.error(error);process.exitCode=1;});
