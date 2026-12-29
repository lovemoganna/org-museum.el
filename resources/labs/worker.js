'use strict';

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

// Extra vocabulary for self-contained article examples. No catalog, file or network functions.
const examples = new Set(('SIGN ABS AGE ANTI APPROX_COUNT_DISTINCT APPROX_QUANTILE ARG_MAX ARG_MIN ASOF AT ' +
  'BOOLEAN BIGINT SMALLINT TINYINT CAST CEIL CONCAT CONTAINS CORR COVAR_POP CROSS CUME_DIST CURRENT CURRENT_DATE ' +
  'DATE DATE_DIFF DATE_SUB DATE_TRUNC DAY DECIMAL DOUBLE EPOCH EXCEPT EXISTS EXTRACT FALSE FILTER FIRST_VALUE ' +
  'FLOOR FOLLOWING FOR FULL GREATEST IF ILIKE INTEGER INTERSECT INTERVAL ISFINITE ISNAN LAG LAST_VALUE LEAD ' +
  'LEAST LEN LENGTH LEVENSHTEIN LIST LIST_AVG LIST_CONTAINS LIST_DISTINCT LIST_SORT LIST_SUM LOG LOWER MAX ' +
  'MEDIAN MOD MODE MONTH NOW NTILE NULLIF PERCENT_RANK POWER PRECEDING QUALIFY QUANTILE_CONT RANDOM ' +
  'REGEXP_EXTRACT REGEXP_MATCHES REGEXP_REPLACE REPLACE RIGHT ROUND_EVEN ROW ROWS SEMI SPLIT_PART SQRT ' +
  'STDDEV_SAMP STRFTIME STRING_AGG STRING_SPLIT STRPOS STRPTIME SUBSTRING TIME TIMESTAMP TIMESTAMPTZ ' +
  'TIME_BUCKET TRIM TRUE TRUNC TRY_CAST TRY_STRPTIME TYPEOF UNBOUNDED UNION UNNEST UPPER VALUES VARCHAR ' +
  'WITH YEAR C D L N NAME KEY P PREV Q TS TX V VALUE Z').split(' '));

function checked(query, inline) {
  const sql = query.trimEnd().replace(/;$/, '');
  if (sql.trimStart().length > 3000) throw Error('查询不能超过 3000 个字符。');
  // Keep newlines, including leading blank lines, aligned with the textarea.
  const core = sql.replace(/'(?:[^'\r\n]{0,128})'/g, '0');
  if (sql.length > 3000 || /\d{100}/.test(core)) throw Error('请缩短查询或数字。');
  function fail(message, index) {
    const line = core.slice(0, index).split(/\r\n?|\n/).length;
    throw Object.assign(Error(message), {line});
  }
  if (!(inline ? /^\s*(select|with|values)\b/i : /^\s*select\b/i).test(core))
    fail('只支持独立只读查询，不能建表、写入或访问文件。', Math.max(0, core.search(/\S/)));
  const invalid = core.search(/[^\w\s.,:()[\]=<>!+*/%-]|--|\/\*/);
  if (invalid >= 0) fail('仅支持单条只读查询，不能包含注释或其他语句。', invalid);
  if ((core.match(/\bselect\b/gi) || []).length > 4) throw Error('查询最多可包含 4 个 SELECT。');
  for (const match of core.matchAll(/[a-z_]\w*/gi))
    if (!words.has(match[0].toUpperCase()) && !(inline && examples.has(match[0].toUpperCase()))) fail('实验不支持该名称或函数：' + match[0], match.index);
  return sql;
}

function scalar(value, type) {
  if (value == null) return null;
  if (typeof value === 'bigint')
    return Number.isSafeInteger(Number(value)) ? Number(value) : String(value);
  if (typeof value === 'number' && !Number.isFinite(value)) throw Error('计算结果超出有限数范围。');
  if (type.typeId === 8 || type.typeId === 10)
    return new Date(Number(value)).toISOString().slice(0, type.typeId === 8 ? 10 : 23);
  if (typeof value === 'object') return String(value);
  return value;
}

let connection;
self.onmessage = async ({data:{prepare,sql,data}}) => {
  try {
    if (prepare) {
      importScripts('./duckdb.js');
      connection = await self.startDuckDB(new URL('duckdb-mvp.wasm', self.location.href).href);
      for (const option of ['autoinstall_known_extensions=false','autoload_known_extensions=false',
               'enable_external_access=false',"memory_limit='96MB'",'lock_configuration=true'])
        connection.query('SET ' + option);
      self.postMessage({ready:true});
      return;
    }
    const query = checked(sql, data == null);
    for (const [name, schema] of Object.entries(schemas)) {
      if (!data || !Object.hasOwn(data, name)) continue;
      connection.query('CREATE TABLE ' + name + '(' + schema + ')');
      const insert = connection.prepare('INSERT INTO ' + name + ' VALUES (' +
        schema.split(',').map(() => '?').join(',') + ')');
      try { for (const row of data[name]) insert.query(...row); }
      finally { insert.close(); }
    }
    const result = connection.query('SELECT * FROM (' + query + ') AS museum_result LIMIT 151');
    const fields = result.schema.fields;
    if (fields.length > 16) throw Error('请将结果限制在 16 列内。');
    if (result.numRows > 150) throw Error('结果超过 150 行，请添加 LIMIT。');
    const vectors = fields.map((_,i) => result.getChildAt(i));
    const rows = Array.from({length:result.numRows}, (_,i) =>
      vectors.map((v,j) => scalar(v.get(i), fields[j].type)));
    self.postMessage({columns:fields.map(f => f.name), rows});
  } catch (error) {
    const message = {error:String(error.message || error)};
    if (error.line) message.line = error.line;
    self.postMessage(message);
  }
};
