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
  const sql = query.trim().replace(/;$/, '');
  const core = sql.replace(/'[A-Za-z0-9 _-]{0,32}'/g, '0');
  if (sql.length > 3000 || !/^select\b/i.test(core) ||
      /[^\w\s.,()=<>!+*/%-]|--|\/\*/.test(core) ||
      (core.match(/\bselect\b/gi) || []).length > 4)
    throw Error('仅支持单条 SELECT，不能包含注释或其他语句。');
  for (const [word] of core.matchAll(/[a-z_]\w*/gi))
    if (!words.has(word.toUpperCase())) throw Error('实验不支持该名称或函数：' + word);
  return sql;
}

self.onmessage = async ({data:{sql,data}}) => {
  let db, stmt;
  try {
    const query = checked(sql);
    const SQL = await initSqlJs();
    db = new SQL.Database();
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
    self.postMessage({error:String(error.message || error)});
  } finally {
    stmt?.free();
    db?.close();
  }
};
