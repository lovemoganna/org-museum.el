'use strict';
importScripts('./sql-wasm-inline.js');
const schemas = {
  scores:'id TEXT,score INTEGER', orders:'id TEXT,k INTEGER,amount INTEGER',
  tags:'id TEXT,k INTEGER', accounts:'id TEXT,currency TEXT,balance INTEGER'
};
// Only numeric expressions, the lesson vocabulary and short string constants.
// No filesystem adapters, extension loading, remote tables or user functions.
const words = new Set(('SELECT DISTINCT ALL AS FROM WHERE AND OR NOT NULL IS IN BETWEEN LIKE ' +
  'ORDER BY GROUP HAVING LIMIT OFFSET DESC ASC NULLS FIRST LAST ' +
  'LEFT OUTER INNER JOIN ON USING CASE WHEN THEN ELSE END ' +
  'OVER PARTITION ROW_NUMBER RANK DENSE_RANK COALESCE COUNT SUM AVG MIN MAX ROUND ABS ' +
  'SCORES ORDERS TAGS ACCOUNTS ID K AMOUNT SCORE CURRENCY BALANCE ' +
  'ORDER_ID TAG_ID AVG_BALANCE ABOVE GROUPED TOTAL RN R DR O T A B S X Y').split(' '));

function checked(query) {
  const sql = query.trimEnd().replace(/;$/, '');
  if (sql.trimStart().length > 3000) throw Error('查询不能超过 3000 个字符。');
  // Keep newlines, including leading blank lines, aligned with the textarea.
  const core = sql.replace(/'[A-Za-z0-9 _-]{0,32}'/g, '0');
  function fail(message, index) {
    const line = core.slice(0, index).split(/\r\n?|\n/).length;
    throw Object.assign(Error(message), {line});
  }
  if (!/^\s*select\b/i.test(core)) fail('请用 SELECT 开始查询。', Math.max(0, core.search(/\S/)));
  const invalid = core.search(/[^\w\s.,()=<>!+*/%-]|--|\/\*/);
  if (invalid >= 0) fail('仅支持单条 SELECT，不能包含注释或其他语句。', invalid);
  if ((core.match(/\bselect\b/gi) || []).length > 4) throw Error('查询最多可包含 4 个 SELECT。');
  for (const match of core.matchAll(/[a-z_]\w*/gi))
    if (!words.has(match[0].toUpperCase())) fail('实验不支持该名称或函数：' + match[0], match.index);
  return sql;
}

let engine;
self.onmessage = async ({data:{prepare,sql,data}}) => {
  if (!engine) {
    try { engine = await initSqlJs(); }
    catch { self.postMessage({error:'SQLite 初始化失败，请重新加载页面。'}); return; }
  }
  if (prepare) { self.postMessage({ready:true}); return; }
  let db, stmt;
  try {
    const query = checked(sql);
    db = new engine.Database();
    for (const [name, schema] of Object.entries(schemas)) {
      if (!Object.hasOwn(data, name)) continue;
      db.run('CREATE TABLE ' + name + '(' + schema + ')');
      for (const row of data[name])
        db.run('INSERT INTO ' + name + ' VALUES (' + row.map(() => '?').join(',') + ')', row);
    }
    db.run('PRAGMA query_only = ON');
    stmt = db.prepare(query);
    const columns = stmt.getColumnNames(), rows = [];
    if (columns.length > 16) throw Error('请将结果限制在 16 列内。');
    while (stmt.step()) {
      if (rows.length >= 150) throw Error('结果超过 150 行，请添加 LIMIT。');
      const row = stmt.get();
      if (row.some(value => typeof value === 'number' && !Number.isFinite(value)))
        throw Error('计算结果超出有限数范围。');
      rows.push(row);
    }
    self.postMessage({columns, rows});
  } catch (error) {
    const message = {error:String(error.message || error)};
    if (error.line) message.line = error.line;
    self.postMessage(message);
  } finally {
    stmt?.free();
    db?.close();
  }
};
