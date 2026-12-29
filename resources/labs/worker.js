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

// Names used by the standalone lessons. Keep functions and identifiers explicit:
// allowing arbitrary words would also admit file and catalog functions.
for (const name of (
  'COLUMNS CUBE ENCODE ENUM GROUPING INCLUDE ISINF ISOYEAR LAMBDA LIST_FILTER LIST_TRANSFORM ' +
  'MAP MAP_KEYS MAP_VALUES PREFIX RANGE ROLLUP SAMPLE SETS STRUCT_EXTRACT STRUCT_PACK SUFFIX ' +
  'UNION_TAG UNION_VALUE UNPIVOT UUID VAR_SAMP VERSION WEEK WEIGHTED_AVG WINDOW YEARWEEK ZONE ' +
  'BIT CURRENT_TIMESTAMP HOURS MINUTES QUARTER SECONDS UNION_BY_NAME GENERATE_SERIES LPAD RPAD FORMAT ' +
  'ACCOUNT ACCOUNT_ID ACTUAL ASSET AS_OF AVG_SAL AVG_SALARY BALANCE_RATIO BONUS BONUS_RATE ' +
  'BOUNDARY_COUNT CALENDAR_YEAR CHANGED CHECKIN_AT CHECKIN_TIME CITY COMPENSATION COMPLETE_MONTHS ' +
  'RANK_NO PIVOT INTO CTE CURRENCY_CODE DATA_TYPE DEPT DEPT_CODE DEPT_TYPE DIFF DOWN ELAPSED EMPLOYEE EMPLOYEE_ID ' +
  'EMPLOYEE_INFO EMPLOYEE_JSON EMPLOYEE_UUID END_AT ENGINE_VERSION EVEN_ROUND EXPECTED FINITE ' +
  'FIRST_SALARY GRAIN_OK GRP HEAD_COUNT HIGH_PAY HIRE_DATE INFINITE ISO_WEEK ISO_YEAR ISO_YEARWEEK ' +
  'MAX_SAL MIN_SAL NAME_BLOB NAME_TYPE NEW_SALARY NEXT_SAL NOT_A_NUMBER NUM OLD_SALARY PAIR PASS ' +
  'PAY_MONTH PERMISSION PERMISSION_BITS PREV_SAL PROBATION_PERIOD Q1 Q2 QUALIFIED QUALIFIED_AVG ' +
  'QUALIFIED_COUNT QUALIFIED_TOTAL REGULAR_DATE ROUNDED_DOWN RUN_SUM SALARY SALARY_DECIMAL ' +
  'SALARY_FILLED SALARY_HISTORY SALARY_INT SALARY_LEVEL SALARY_MISSING SALARY_TYPE SALARY_VALUE ' +
  'SEQ STANDARD_ROUND START_AT TENURE TODAY TOTAL_BALANCE TOTAL_SALARY TRADES TRANSACTION_TIME ' +
  'TRUNCATED TWO_PLACES TXT U UP USER_NAME VALID_JSON VALUE_TYPE W WIN'
).split(' ')) examples.add(name);

// Only strip line comments outside SQL strings. The checked string is also the
// one submitted to DuckDB. Preserve line offsets for editor diagnostics.
function uncomment(source) {
  return source.replace(/'(?:''|[^'\r\n])*'|--[^\r\n]*/g, token =>
    token.startsWith('--') ? '' : token);
}

function boundedExamples(sql, core, fail) {
  for (const m of core.matchAll(/\b(range|generate_series|lpad|rpad|format)\s*\(/gi)) {
    const call = sql.slice(m.index);
    if (/^(range|generate_series)$/i.test(m[1])) {
      if (!/^\w+\s*\(\s*-?\d{1,3}(?:\s*,\s*-?\d{1,3})?\s*\)/.test(call))
        fail('序列示例只接受一至两个三位以内的整数。', m.index);
    } else if (/^format$/i.test(m[1])) {
      if (!/^format\s*\(\s*'(?:[a-zA-Z0-9 _-]|\{\}){1,32}'\s*,/i.test(call))
        fail('FORMAT 只支持短文本和空占位符。', m.index);
    } else if (!/^\w+\s*\(\s*'[^'\r\n]{0,64}'\s*,\s*\d{1,3}\s*,\s*'[^'\r\n]{1,8}'\s*\)/.test(call)) {
      fail('填充示例需要短字符串和三位以内的整数长度。', m.index);
    }
  }
}

function checked(query, inline) {
  if (query.length > 12000) throw Error('代码块过长，请只保留一条查询。');
  if (inline) query = uncomment(query);
  const sql = query.trimEnd().replace(/;$/, '');
  if (sql.trimStart().length > 3000) throw Error('查询不能超过 3000 个字符。');
  // Keep newlines, including leading blank lines, aligned with the textarea.
  const core = sql.replace(/'(?:[^'\r\n]{0,128})'/g, s => ' '.repeat(s.length));
  if (sql.length > 3000 || /\d{100}/.test(core)) throw Error('请缩短查询或数字。');
  function fail(message, index) {
    const line = core.slice(0, index).split(/\r\n?|\n/).length;
    throw Object.assign(Error(message), {line});
  }
  if (inline) {
    if (core.includes(';')) fail('一次只能运行一条查询，请选择其中一条。', core.indexOf(';'));
    if (/\b(read_\w+|parquet_scan|csv_scan|information_schema)\b/i.test(core))
      throw Error('示例依赖文件或数据库目录，浏览器只使用独立的内存数据。');
    if (/\bpivot\b/i.test(core) && !/\bin\s*\(/i.test(core))
      throw Error('请用 IN 指定 PIVOT 输出列，避免自动探测。');
    if (/\b(?:json(?:_\w+)?|to_json)\b/i.test(core))
      throw Error('当前离线引擎没有启用 JSON 扩展。');
    if (/\binto\b/i.test(core) && (!/\bunpivot\b/i.test(core) || /\binto\b(?!\s+name\b)/i.test(core)))
      throw Error('不支持写入。');
    if (/\bwith\s+recursive\b/i.test(core))
      throw Error('浏览器只支持非递归查询。');
    if (/\bfrom\s+(demo_\w+|main\b|users\b|students\b|customers\b|transactions\b|order_stage_history\b)/i.test(core)
        || (/^\s*select\b/i.test(core) && /\bfrom\s+account\b/i.test(core)))
      throw Error('本段依赖尚未装载的示例表，请使用含 VALUES 的独立查询。');
  }
  if (!(inline ? /^\s*(select|with|values|pivot|unpivot)\b/i : /^\s*select\b/i).test(core))
    fail('只支持独立只读查询，不能建表、写入或访问文件。', Math.max(0, core.search(/\S/)));
  if (inline) boundedExamples(sql, core, fail);
  const invalid = (inline ? core.replace(/[{}]/g, ' ') : core).search(/[^\w\s.,:()[\]=<>!+*/%-]|--|\/\*/);
  if (invalid >= 0) fail(inline ? '不支持该符号或块注释，请使用单条查询。' : '仅支持单条只读查询，不能包含注释或其他语句。', invalid);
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
    const detail = String(error.message || error);
    const message = {error: detail.includes('_setThrew')
      ? '离线 DuckDB 无法执行该查询，请检查表名、函数和日期时区支持。' : detail};
    if (error.line) message.line = error.line;
    self.postMessage(message);
  }
};
