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
(async () => {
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
})().catch(error => {console.error(error);process.exitCode=1;});
