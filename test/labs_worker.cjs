// Exercise the shipped worker entry with local SQLite, without a network adapter.
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '../resources/labs');
let answer;
global.self = {postMessage: value => { answer = value; }};
global.importScripts = filename => {
  assert.equal(filename, './sql-wasm-inline.js');
  global.initSqlJs = require(path.join(root, filename));
};
require(path.join(root, 'worker.js'));
const data = {orders:[['A',1,100],['B',null,30]],tags:[['X',1],['Z',null]]};
async function run(sql) {
  answer = undefined;
  await self.onmessage({data:{sql,data}});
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
    let ready = 0;
    const slow = execute(sql, data, () => ++ready);
    assert.deepEqual(worker.sent, [{prepare:true}]);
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
    worker.deliver({error:'invalid',line:3});
    await assert.rejects(invalid, {message:'invalid',line:3});
    assert.equal(timers.size,0);
    assert.ok(worker.terminated);
  } finally {
    Object.assign(global, original);
  }
}
(async () => {
  await self.onmessage({data:{prepare:true}});
  assert.deepEqual(answer, {ready:true});
  const join = ' FROM orders AS o LEFT JOIN tags AS t ON o.k = t.k ORDER BY o.id';
  assert.deepEqual((await run('SELECT o.id, t.id' + join)).rows,[['A','X'],['B',null]]);
  assert.deepEqual(await run('SELECT id FROM orders WHERE 0;'), {columns:['id'],rows:[]});
  for (const sql of ['SELECT 1;SELECT 2','SELECT 1 -- comment','PRAGMA database_list',
    'SELECT load_extension(1)', 'SELECT * FROM accounts', 'SELECT 1 /* test */',
    'SELECT COALESCE(t.id,'+'9'.repeat(320)+')'+join, 'SELECT '+Array(17).fill(1).join(','),
    'SELECT 1 FROM '+Array(8).fill('orders').join(',')]) {
    assert.ok((await run(sql)).error, sql);
  }
  console.log('worker: 2 valid and 9 negative checks passed');
  assert.equal((await run("\nSELECT 'hello',\n  unsupported FROM orders")).line, 3);
  assert.equal((await run('SELECT id\r\nFROM orders\r\n-- comment')).line, 3);
  assert.equal((await run('SELECT id FROM accounts')).line, undefined);
  await testDeadlines();
  console.log('worker: initialization, separate load/execution deadlines and error lines passed');
})().catch(error => {console.error(error);process.exitCode=1;});
