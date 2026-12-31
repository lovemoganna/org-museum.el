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
  'JSON TO_JSON FROM_JSON JSON_VALID JSON_TYPE JSON_KEYS JSON_EXTRACT JSON_EXTRACT_STRING JSON_TRANSFORM ' +
  'JSON_EACH JSON_TREE FULLKEY TYPE LATERAL TYPED INFO RAW_JSON JSON_SALARY SALARY_JSON_TYPE TIMEZONE TO_TIMESTAMP ' +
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
      if (/^generate_series\s*\(\s*date\s*'(\d{4}-\d\d)-\d\d'\s*,\s*date\s*'\1-\d\d'\s*,\s*interval\s*'1 day'\s*\)/i.test(call)) continue;
      if (!/^\w+\s*\(\s*-?\d{1,3}(?:\s*,\s*-?\d{1,3})?\s*\)/.test(call))
        fail('序列示例只接受一至两个三位以内的整数。', m.index);
    } else if (/^format$/i.test(m[1])) {
      if (!/^format\s*\(\s*'(?:[a-zA-Z0-9 _-]|\{\}){1,32}'\s*,/i.test(call))
        fail('FORMAT 只支持短文本和空占位符。', m.index);
    } else if (!/^\w+\s*\(\s*(?:'[^'\r\n]{0,64}'|id::varchar|dept)\s*,\s*\d{1,3}\s*,\s*'[^'\r\n]{1,8}'\s*\)/i.test(call)) {
      fail('填充示例需要短字符串和三位以内的整数长度。', m.index);
    }
  }
}

const sampleWords = new Set(`
HOUR MINUTE EXAMPLE MI RAW_CHECKIN PARSED_AT STRPTIME HOUR_START PARAMS NOW UID_TYPE SNAPSHOT_DATE ACCEPTED REMAINING ROLLED_BACK_SALARY COMMITTED_SALARY SIGNUP_DATE E REGEXP_FULL_MATCH TO_TIMESTAMP TIMEZONE
ACCOUNT_COUNT ALL_SHARE AMOUNTS APPROX_N APPROX_P90 AT_LEAST_TARGET AT_MOST_TARGET AVERAGE
BASE10_LOG BLOCKED_ID BOUNDARIES BUCKET BUCKET_START CD CHANGE_AMOUNT CHANGE_RATE
CHECKIN_DATE CLASSES CLASS_ID CLEAN_NAME CLOCK_TEXT CODE_OK COMPACT_NAME CONCAT_WS
CONTAINS_6000 CONTAINS_DIGITS CONTINUOUS_Q COVARIANCE CUMULATIVE_CHANGE CUSTOMERS CUSTOMER_ID DAILY
DATE_ADD DATE_PART DAYOFWEEK DAYS DEMO_DIRTY DEMO_EMPLOYEES DEMO_EVENTS DEMO_NESTED
DEMO_SALARY_HISTORY DEPT_EXTRACTED DEPT_LABEL DEPT_SHARE DEPT_TEXT DETAIL DIRECTION DISCRETE_P90
DISTANCE DISTINCT_SORTED DOCS DOMAIN DOMAIN_OK DOUBLED DOW EDITS
EMAIL EMPLOYEES EMPLOYEE_CODE ENDS_WITH EPOCH_MS EQUAL_TARGET EVENT_AT EVENT_ID
EVIDENCE_ID EXACT_N EXACT_P90 F FIAT_ORDER_ID FIAT_TRANSACTIONS G GAP_MINUTES
GROUPING_ID GROWTH_RATE H HALF_SALARY HAS_LI HIGHEST_PAID HIGH_SCORE_STUDENTS HIRES
HISTORICAL_SALARY HISTORY INCREASED INTENDED INTERPRETED_STAGE ISODOW ISO_DOW J
JARO_WINKLER_SIMILARITY KEYS_LIST KEY_TEXT LABEL LAST_DAY LAST_HOUR_SUM LAST_SALARY LAST_THREE_SUM
LATEST_SALARY LEFT_CLEAN LIST_CONCAT LIST_EXTRACT LN LOCAL_NAME LOG10 LOWERCASE
LOWEST_PAID LTRIM M MAGNITUDE MAIN MEDIAN_SALARY MONTH_END MONTH_START
MOST_COMMON_DEPT MOVING_AVG NATURAL_LOG NET_FLOW NEW_SESSION NOT_EQUAL NOT_IN ORDER_STAGE_HISTORY
P1 P2 PADDED_DEPT PARTS POP_SD POP_VAR POSITION PR
PRECHECK_AT PREFIX_OK PREVIOUS_AT PROBATION_END QUALIFYING QUANTILE_DISC RANDOM_SCORE RAW_NAME
RAW_SALARY RECORDED_AT RECORDS REDUCED RELATION RELATION_TYPE REMAINDER REPORT_MONTH
RIGHT_CLEAN RTRIM RULE_VERSION SAFE_EXCLUSION SALARY_EXTRACTED SAMPLE_SD SAMPLE_VAR SECOND
SESSION_NO SIMILARITY SIMPLE_RATE SOURCE_NODE SQUARED_DEVIATION STARTS_WITH STATUS STDDEV_POP
STUDENTS TARGET TARGET_NODE TRADE_COUNT TRADE_NODE TRANSACTIONS TRANSACTION_ID UID
UNDEFINED_RATE UNIX_MILLISECONDS UNIX_SECONDS UNPARENTHESIZED UPPERCASE USERS USER_COUNT USER_NODE
UTC_AGAIN UTC_AT UTC_CLOCK VALID_FROM VALID_TO VARIANCE VAR_POP WEIGHTED_RATE
WHOLE_UNITS CRYPTO_TRANSACTIONS CRYPTO_ORDER_ID EXCHANGE_RATES RATE
`.trim().split(/\s+/));

let loadedGroup;
async function seed(group, change) {
  if (loadedGroup === group) return;
  if (loadedGroup) throw Error('切换样例需要新的数据库。');
  const response = await fetch(new URL('datasets.json', self.location.href));
  if (!response.ok) throw Error('无法加载离线样例。');
  const groups = await response.json();
  if (!Object.hasOwn(groups, group)) throw Error('未知示例数据集。');
  if (change) {
    if (group !== 'employees' || !Number.isSafeInteger(change.id) ||
        typeof change.time !== 'string' || !/^(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d$/.test(change.time))
      throw Error('流水时间无效');
    const events = groups.employees.demo_events[1].filter(r => r[0] === change.id && r[1] === 1);
    if (events.length !== 1) throw Error('找不到唯一流水');
    events[0][2] = events[0][2].slice(0,11) + change.time;
  }
  for (const [name, [schema, rows]] of Object.entries(groups[group])) {
    const fields = schema.split(',');
    if (!/^[a-z_]+$/.test(name) ||
        !fields.every(f => /^[a-z_]+ (INTEGER|BIGINT|DOUBLE|VARCHAR|DATE|TIMESTAMP)$/.test(f)))
      throw Error('无效的示例表结构。');
    connection.query('CREATE TABLE ' + name + '(' + schema + ')');
    const insert = connection.prepare('INSERT INTO ' + name + ' VALUES (' +
      fields.map(() => '?').join(',') + ')');
    try { for (const row of rows) insert.query(...row); }
    finally { insert.close(); }
  }
  if (group === 'employees') connection.query(
    "CREATE VIEW demo_nested AS SELECT e.id,e.name,e.dept,e.salary,n.history::INTEGER[] AS salary_history," +
    "CASE WHEN n.bonus IS NULL THEN MAP(['base'],[e.salary]) ELSE MAP(['base','bonus'],[e.salary,n.bonus]) END AS compensation," +
    "struct_pack(dept:=e.dept,salary:=e.salary) AS employee_info FROM demo_employees e JOIN nested_values n USING(id)");
  loadedGroup = group;
}

// Fixed virtual filenames only. DuckDB's external access stays disabled.
// Sources are trusted Org samples, never URLs or file handles from an article.
const csvInputs = new Map([
  ['fixtures/users.csv', 'SELECT uid,user_name FROM users ORDER BY uid'],
  ['fixtures/employees.csv', 'SELECT id,name,dept,salary FROM demo_employees ORDER BY id'],
  ['fixtures/employees_dirty.csv', 'SELECT * FROM demo_dirty ORDER BY id'],
  ['fixtures/employees_bad.csv', "SELECT id,name,dept,salary::VARCHAR AS salary FROM demo_employees UNION ALL SELECT 4,'David','Tech','N/A'"],
  ...['08','09','10'].map(m => ['fixtures/salary_' + m + '.csv',
    'SELECT * FROM demo_salary_history WHERE month(pay_month)=' + m + ' ORDER BY id'])
]);
const csvOutputs = ['output/employees.csv','chunk_demo.csv','chunk_a.csv'];
const parquetPaths = ['fixtures/users.parquet','output/salary_history.parquet','chunk_demo.parquet'];
const excelPaths = ['fixtures/employees.xlsx','output/employees.xlsx','chunk_demo.xlsx'];
const jsonPaths = ['fixtures/employees.json','chunk_demo.json'];
const allowedPaths = ['chunk_*.csv', ...jsonPaths, ...csvInputs.keys(), ...csvOutputs, ...parquetPaths, ...excelPaths,
  'fixtures/salary_history.xlsx'].map(p => "'" + p + "'").join(',');
const sampleFiles = ['fixtures/salary_08.csv','fixtures/salary_09.csv','fixtures/salary_10.csv'];

function planFile(part, state) {
  const sql = part.sql;
  const glob = /^select\s+\*\s+from\s+glob\s*\(\s*'([^']+)'\s*\)$/i.exec(sql);
  if (glob && glob[1] === 'chunk_*.csv') {
    const outputs = [...state.outputs].filter(p => csvOutputs.includes(p) && p.startsWith('chunk_'));
    if (!outputs.length) throw Error('请先在本段生成 chunk_ 开头的 CSV 文件。');
    // Fixed virtual pattern, further restricted to files written by this block.
    return {label:'GLOB', query:"SELECT file FROM glob('chunk_*.csv') WHERE file IN (" +
      outputs.map(p => "'" + p + "'").join(',') + ") ORDER BY file"};
  }
  const load = /^load\s+(excel|parquet|json|icu)$/i.exec(sql);
  if (load) {
    // Report the engine's actual state, never execute LOAD from article text.
    const name = load[1].toLowerCase();
    return {label:'LOAD ' + name.toUpperCase(),
      query:"SELECT extension_name,loaded FROM duckdb_extensions() WHERE extension_name='" + name + "'"};
  }
  const copy = /^copy\s*\(\s*([\s\S]+?)\s*\)\s+to\s+'([^']+)'\s*\(\s*(format\s+(?:parquet|json)|format\s+xlsx(?:\s*,\s*header\s+true)?|(?:format\s+csv\s*,\s*)?header(?:\s+true)?)\s*\)$/i.exec(sql);
  if (copy) {
    const [,source,path,format] = copy;
    const parquet = /parquet/i.test(format);
    const excel = /xlsx/i.test(format);
    const json = /json/i.test(format);
    const outputs = json ? jsonPaths : parquet ? parquetPaths : excel ? excelPaths : csvOutputs;
    if (!outputs.includes(path) || path.startsWith('fixtures/'))
      throw Error('仅支持已登记的内存输出文件。');
    const local = /^select\s+\d{1,8}\s+as\s+id$/i.test(source);
    const salary = /^select\s+\*\s+from\s+demo_salary_history(?:\s+order\s+by\s+id\s*,\s*pay_month)?$/i.test(source);
    const employees = /^select\s+id\s*,\s*name\s*,\s*dept\s*,\s*salary\s+from\s+demo_employees(?:\s+order\s+by\s+id)?$/i.test(source);
    if (!(path.startsWith('chunk_') ? local : parquet ? salary : employees))
      throw Error('请使用与内存输出文件匹配的示例字段。');
    if (state.outputs.has(path)) throw Error('同一文件每次只能生成一次。');
    state.outputs.add(path);
    return {label:'COPY', path, source, parquet, excel, json, header:/header/i.test(format), group:local ? null : 'employees'};
  }
  if (/^select\s+\*\s+from\s+demo_reject_errors$/i.test(sql) && state.rejects)
    return {label:'SELECT', query:sql};
  const match = /^(?:(describe|summarize)\s+)?(select\s+[\s\S]*?\s+from\s+)read_(csv|parquet|xlsx|json)\s*\(\s*'([^']+)'([^()]*)\)([\s\S]*)$/i.exec(sql);
  if (!match) throw Error('文件实验仅支持已登记的 CSV、JSON、Parquet 和 Excel 样例。');
  const [,prefix,head,kind,path,options,tail] = match;
  const parquet = kind.toLowerCase() === 'parquet';
  const excel = kind.toLowerCase() === 'xlsx';
  const json = kind.toLowerCase() === 'json';
  const multi = path === 'fixtures/salary_*.csv';
  if (!(json ? jsonPaths.includes(path) : parquet ? parquetPaths.includes(path) : excel ? excelPaths.includes(path) : csvInputs.has(path) || multi || csvOutputs.includes(path)) ||
      (!path.startsWith('fixtures/') && !state.outputs.has(path)))
    throw Error('文件未登记或尚未在本段生成。');
  const opts = options.replace(/\s/g,'').toLowerCase();
  let args = '';
  let actual = path;
  if (excel) {
    if (path === 'fixtures/employees.xlsx') {
      const sheet = /^\s*(?:,\s*sheet\s*=\s*'(Employees|SalaryHistory)'\s*)?(?:,\s*range\s*=\s*'([A-D](?:[1-9]|10):[A-D](?:[1-9]|10))'\s*)?(?:,\s*header\s*=\s*(true|false)\s*)?(?:,\s*all_varchar\s*=\s*(true|false)\s*)?$/i.exec(options);
      if (!sheet) throw Error('Excel 示例支持 Employees、SalaryHistory、区域、表头及文本选项。');
      const history = sheet[1]?.toLowerCase() === 'salaryhistory';
      if (history) actual = 'fixtures/salary_history.xlsx';
      args = ",sheet='" + (history ? 'SalaryHistory' : 'Employees') + "'";
      if (sheet[2]) args += ",range='" + sheet[2].toUpperCase() + "'";
      if (sheet[3]) args += ',header=' + sheet[3];
      if (sheet[4]) args += ',all_varchar=' + sheet[4];
    } else if (opts === ',header=true' || opts === ',header=false') args = opts;
    else if (opts) throw Error('不支持此 Excel 回读选项。');
  } else if (json && opts) throw Error("JSON 示例仅支持默认读取选项。");
  else if (!parquet && opts) {
    if ([',header=true',',filename=true',',header=true,filename=true',',header=true,union_by_name=true'].includes(opts))
      args = opts;
    else if (path === 'fixtures/employees_dirty.csv' && opts === ",header=true,types={'employee_code':'varchar'}")
      args = ",header=true,types={'employee_code':'VARCHAR'}";
    else if (path === 'fixtures/employees_bad.csv' && opts === ",header=true,columns={'id':'integer','name':'varchar','dept':'varchar','salary':'integer'},store_rejects=true,rejects_table='demo_reject_errors',rejects_scan='demo_reject_scans'") {
      state.rejects = true;
      args = ",header=true,columns={'id':'INTEGER','name':'VARCHAR','dept':'VARCHAR','salary':'INTEGER'},store_rejects=true,rejects_table='demo_reject_errors',rejects_scan='demo_reject_scans'";
    } else throw Error('不支持此 CSV 读取选项。');
  } else if (opts) throw Error('不支持此 Parquet 读取选项。');
  const group = path.startsWith('fixtures/') ? (path.startsWith('fixtures/users.') ? 'fiat' : 'employees') : null;
  const marker = 'museum_file_input';
  checked(head + marker + tail, true, group, new Set([marker,'filename','code_type']));
  const files = multi ? "['" + sampleFiles.join("','") + "']" : "'" + actual + "'";
  const input = 'read_' + kind.toLowerCase() + '(' + files + args + ')';
  return {label:(prefix || 'SELECT').toUpperCase(), path:actual, parquet, excel, json, group,
    query:(prefix ? prefix + ' ' : '') + head + input + tail};
}

function runFile(step, files) {
  const {path,source,parquet,excel,json} = step;
  const paths = path === 'fixtures/salary_*.csv' ? sampleFiles : [path];
  for (const p of paths) {
    if (files.has(p)) continue;
    let select = source || csvInputs.get(p);
    let format = 'CSV, HEADER true';
    if (json) {
      select ||= csvInputs.get('fixtures/employees.csv');
      format = 'JSON';
    } else if (parquet) {
      select ||= csvInputs.get('fixtures/users.csv');
      format = 'PARQUET';
    } else if (excel) {
      format = 'XLSX';
      if (source) {
        if (step.header) format += ', HEADER true';
      } else {
        // DuckDB writes one sheet per COPY. Materialize only the requested
        // worksheet from the same Org rows, in its own in-memory workbook.
        const history = p === 'fixtures/salary_history.xlsx';
        select = history ? 'SELECT * FROM demo_salary_history ORDER BY id,pay_month'
                         : csvInputs.get('fixtures/employees.csv');
        format += ", HEADER true, SHEET '" + (history ? 'SalaryHistory' : 'Employees') + "'";
      }
    }
    if (!select) throw Error('本段未生成该文件。');
    connection.query("COPY (" + select + ") TO '" + p + "' (FORMAT " + format + ")");
    files.add(p);
  }
}

// Split only outside literal strings and line comments. Never pass a raw batch
// to DuckDB. Keep source lines so a failure points back into the editable block.
function statements(source) {
  if (source.length > 12000) throw Error('代码块不能超过 12000 个字符。');
  const input = uncomment(source);
  const parts = [];
  let start = 0;
  function add(end) {
    const text = input.slice(start, end);
    if (text.trim()) {
      const line = input.slice(0, start + text.search(/\S/)).split(/\r\n?|\n/).length;
      parts.push({sql:text.trim(), line, index:parts.length + 1});
    }
    start = end + 1;
  }
  for (const token of input.matchAll(/'(?:''|[^'\r\n])*'|;|'/g)) {
    if (token[0] === "'") {
      const line = input.slice(0, token.index).split(/\r\n?|\n/).length;
      throw Object.assign(Error('第 ' + (parts.length+1) + ' 条 · 请检查字符串引号，不支持跨行字符串。'), {line});
    }
    if (token[0] === ';') add(token.index);
  }
  add(input.length);
  if (!parts.length || parts.length > 12) throw Error('每次可运行 1 至 12 条语句。');
  return parts;
}

// Self-contained definitions share the lifetime of this worker only.
// Never extend the global function vocabulary with user-generated identifiers.
function definition(sql, state, group) {
  const macro = /^create\s+(?:temp(?:orary)?\s+)?macro\s+(add_tax|bonus_calc|get_dept|filter_by_min_sal|(?:demo|tmp)_[a-z_]{1,32})\s*\(\s*([a-z]{1,8})\s*\)\s+as\s+([\s\S]+)$/i.exec(sql);
  if (macro) {
    const [,name,arg,body] = macro;
    const parameter = arg.toLowerCase();
    const table = /^table\s+(select\s+\*\s+from\s+\(\s*values\b[\s\S]+)$/i.exec(body);
    if (table) {
      if (!/^(d|ms|p|x|n)$/.test(parameter) ||
          /\bwhere\s+(?:dept|salary|id)\s*(?:=|>=|<=|>|<)\s*([a-z]+)$/i.exec(table[1])?.[1].toLowerCase() !== parameter)
        throw Error('表宏仅支持对 VALUES 样例按一个参数筛选。');
      checked(table[1], true, group, new Set([parameter]));
    } else {
      const numeric = /^([a-z]+)\s*[*+/-]\s*\d{1,6}(?:\.\d{1,6})?$/i.exec(body);
      if (!numeric || numeric[1].toLowerCase() !== parameter)
        throw Error('标量宏仅支持一个参数和一个数字的四则运算。');
    }
    const key = name.toLowerCase();
    if (state.names.has(key) || state.macros.has(key) || /^demo_(employees|events|dirty|salary_history|nested)$/.test(key))
      throw Error('请为宏使用独立的名称。');
    state.macros.add(key);
    return {label:'CREATE MACRO',command:'CREATE TEMP MACRO ' + name + '(' + arg + ') AS ' + body};
  }
  const seq = /^create\s+(?:temp(?:orary)?\s+)?sequence\s+(id_seq|(?:demo|tmp)_[a-z_]{1,32})\s+start\s+(\d{1,8})$/i.exec(sql);
  if (seq) {
    state.sequences.add(seq[1].toLowerCase());
    return {label:'CREATE SEQUENCE',command:'CREATE TEMP SEQUENCE ' + seq[1] + ' START ' + seq[2]};
  }
  const prepare = /^prepare\s+(q|stmt)\s+as\s+(select\b[^$]*\bwhere\s+(?:id|salary)\s*(?:>=|<=|=|>|<)\s*)\$1$/i.exec(sql);
  if (prepare) {
    const name = prepare[1].toLowerCase();
    if (state.prepared.has(name)) throw Error('预编译语句已存在。');
    checked(prepare[2] + '1', true, group, state.names);
    state.prepared.add(name);
    return {label:'PREPARE', command:'PREPARE ' + name + ' AS SELECT * FROM (' + prepare[2] + '$1) AS museum_result LIMIT 151'};
  }
  const execute = /^execute\s+(q|stmt)\s*\(\s*-?\d{1,8}\s*\)$/i.exec(sql);
  const release = /^deallocate\s+(q|stmt)$/i.exec(sql);
  if (execute || release) {
    const name = (execute || release)[1].toLowerCase();
    if (!state.prepared.has(name)) throw Error('请先在本段 PREPARE 对应的查询。');
    if (execute) return {label:'EXECUTE', execute:sql};
    state.prepared.delete(name);
    return {label:'DEALLOCATE',command:sql};
  }
  throw Error('请使用单参数宏、START 序列或带一个整数参数的预编译示例。');
}

// Only objects declared earlier in this same block can be modified. No schema
// paths, quoted identifiers, persistent objects, settings or external adapters.
// Only admit an increasing integer series, with a statically bounded result.
function series(sql) {
  const match = /^with\s+recursive\s+t\s*\(\s*n\s*\)\s+as\s*\(\s*(?:select\s+(\d{1,4})|values\s*\(\s*(\d{1,4})\s*\))\s+union\s+all\s+select\s+n\s*\+\s*1\s+from\s+t\s+where\s+n\s*<\s*(\d{1,4})\s*\)\s*select\s+(?:n|\*)\s+from\s+t(?:\s+order\s+by\s+n)?$/i.exec(sql.trim());
  return match && Number(match[3]) - Number(match[1] || match[2]) < 150;
}

// Dynamic PIVOT is safe here because each literal row contributes at most one column.
function literalPivot(sql) {
  const m = /^with\s+s\s*\(\s*item\s*,\s*q\s*,\s*amt\s*\)\s+as\s*\(\s*values\s*([\s\S]+?)\s*\)\s*select\s+\*\s+from\s*\(\s*pivot\s+s\s+on\s+q\s+using\s+sum\s*\(\s*amt\s*\)\s+group\s+by\s+item\s*\)$/i.exec(sql.trim());
  if (!m) return false;
  const rows = m[1].split(/\)\s*,\s*\(/);
  return rows.length <= 15 && rows.every((row,i) =>
    /^\(\s*'[a-z0-9_]{1,16}'\s*,\s*'[a-z0-9_]{1,16}'\s*,\s*-?\d{1,8}\s*\)$/i.test(
      (i ? '(' : '') + row + (i + 1 < rows.length ? ')' : '')));
}

// Catalog lessons are confined to the disposable database. No ATTACH, USE or SET.
function catalogLesson(parts, group) {
  if (parts.some(part => part.sql.length > 3000)) return;
  if (parts.length === 1 && group === 'fiat') {
    const sql = parts[0].sql;
    if (/^select\s+table_schema\s*,\s*table_name\s+from\s+information_schema\.tables\s+where\s+table_name\s+in\s*\(\s*'users'\s*,\s*'fiat_transactions'\s*,\s*'crypto_transactions'\s*,\s*'exchange_rates'\s*\)\s+order\s+by\s+table_name$/i.test(sql) ||
        /^select\s+table_name\s*,\s*column_name\s*,\s*data_type\s+from\s+information_schema\.columns\s+where\s+table_schema\s*=\s*'main'\s+and\s+table_name\s+in\s*\(\s*'users'\s*,\s*'fiat_transactions'\s*\)\s+and\s+column_name\s*=\s*'uid'$/i.test(sql))
      return [{query:sql}];
  }
  if (group || parts.length !== 2) return;
  const [{sql:first}, {sql:second}] = parts;
  if (/^create\s+schema\s+analytics$/i.test(first) &&
      /^create\s+table\s+analytics\.t\s*\(\s*i\s+integer\s*\)$/i.test(second))
    return [{label:'CREATE SCHEMA',command:first}, {label:'CREATE TABLE · 结构预览',command:second,
      query:"SELECT table_schema,table_name,column_name,data_type FROM information_schema.columns WHERE table_schema='analytics' AND table_name='t'"}];
  if (/^create\s+type\s+mood\s+as\s+enum\s*\(\s*'[a-z_]{1,24}'(?:\s*,\s*'[a-z_]{1,24}'){1,7}\s*\)$/i.test(first) &&
      /^create\s+table\s+people\s*\(\s*id\s+integer\s*,\s*state\s+mood\s*\)$/i.test(second))
    return [{label:'CREATE TYPE',command:first}, {label:'CREATE TABLE · 结构预览',command:second,
      query:'DESCRIBE SELECT * FROM people'}];
}

function scriptStep(part, state, group) {
  const {sql} = part;
  const core = sql.replace(/'(?:''|[^'\r\n]){0,128}'/g, "'?'").toLowerCase();
  const inspect = /^(describe|explain)\s+(select\b[\s\S]+)$/i.exec(sql);
  if (inspect) {
    const query = checked(inspect[2], true, group, state.names);
    const label = inspect[1].toUpperCase();
    return label === 'EXPLAIN' ? {label, execute:'EXPLAIN ' + query} : {label, query:'DESCRIBE ' + query};
  }
  if (sql.length <= 3000) {
    const index = /^create\s+index\s+(demo_[a-z_]{1,32}|idx_demo_id)\s+on\s+([a-z_]+)\s*\(\s*id\s*\)$/i.exec(sql);
    const comment = /^comment\s+on\s+table\s+([a-z_]+)\s+is\s+'[^'\r\n]{1,80}'$/i.exec(sql);
    if (index || comment) {
      if (!state.names.has((index ? index[2] : comment[1]).toLowerCase()))
        throw Error('只能操作本段创建的临时表。');
      return {label:index ? 'CREATE INDEX' : 'COMMENT',command:sql};
    }
    const meta = /^select\s+(table_name|comment|index_name)\s+from\s+(information_schema\.tables|duckdb_tables\(\)|duckdb_indexes\(\))\s+where\s+(table_name|index_name)\s*=\s*'([a-z_]+)'$/i.exec(sql);
    if (meta && state.names.size && /^(table_name information_schema\.tables table_name|comment duckdb_tables\(\) table_name|index_name duckdb_indexes\(\) index_name)$/.test(meta.slice(1,4).join(' ').toLowerCase()))
      return {label:'SELECT',query:sql+" AND " + (meta[2].includes('.') ? "table_catalog='temp'" : "database_name='temp'")};
  }
  const verb = core.split(/\s+/)[0];
  if (/^(select|with|values|pivot|unpivot)\b/.test(core)) {
    const names = new Set([...state.names, ...state.macros]);
    if (/\bnextval\b/.test(core)) {
      const masked = sql.replace(/'(?:''|[^'\r\n])*'/g, s => ' '.repeat(s.length));
      for (const ref of masked.matchAll(/\bnextval\b/gi)) {
        const call = /^nextval\s*\(\s*'([a-z_]+)'\s*\)/i.exec(sql.slice(ref.index));
        if (!call || !state.sequences.has(call[1].toLowerCase()))
          throw Error('NEXTVAL 只能引用本段创建的序列。');
      }
      names.add('nextval');
    }
    return {query:checked(sql, true, group, names), label:verb.toUpperCase()};
  }
  if (sql.length <= 3000 && /^(?:create\s+(?:temp(?:orary)?\s+)?(?:macro|sequence)|prepare|execute|deallocate)\b/.test(core)) {
    if (state.transaction) throw Error('请在事务之外定义和调用教学对象。');
    return definition(sql,state,group);
  }
  const setup = /^create\s+or\s+replace\s+temp\s+(table|view)\s+(account|transactions|demo_employees|demo_salary_history|demo_events|demo_dirty|demo_nested)\s+as\s+(select\b[\s\S]+)$/i.exec(sql);
  if (setup && !group && sql.length <= 3000) {
    const name = setup[2].toLowerCase();
    if (state.names.has(name) || state.transaction) throw Error('请在事务外使用独立的样例名称。');
    const shape = setup[3].replace(/'(?:''|[^'])*'/g,"''");
    const literal = /^select\s+\*\s+from\s+\(\s*values\s+([\s\S]+)\)\s+(?:as\s+)?t\s*\([a-z_,\s]+\)$/i.exec(shape);
    const nested = name === 'demo_nested' && state.names.has('demo_employees') &&
      /^select\s+[\w.,\s:()=]+\s+from\s+demo_employees\s+e\s+join\s+\(\s*values\s+([\s\S]+)\)\s+n\s*\([a-z_,\s]+\)\s+using\s*\(\s*id\s*\)$/i.exec(shape);
    const rows = (literal || nested)?.[1];
    if (!rows || /[^\d.,\s'()[\]-]/.test(rows.replace(/\b(?:date|timestamp|null|map)\b/gi,'')) ||
        (shape.match(/\bselect\b/gi) || []).length !== 1 ||
        (shape.match(/\b(?:from|join|union|range|generate_series|unnest)\b/gi) || []).length !== (literal ? 1 : 2))
      throw Error('临时样例需要用 VALUES 构造数据。');
    const body = checked(setup[3],true,null,new Set([...state.names,'transaction_id','event_at','event_id','change_amount','raw_name','raw_salary','raw_checkin','employee_code','email','e']));
    state.names.add(name);
    return {label:'CREATE TEMP ' + setup[1].toUpperCase(),command:'CREATE TEMP ' + setup[1] + ' ' + name + ' AS ' + body,query:'SELECT * FROM ' + name};
  }
  if (sql.length > 3000 || /[^\w\s.,:()=<>!+*/%'-]|--|\/\*|\d{100}/.test(core.replaceAll("'?'", ' ')) ||
      core.replaceAll("'?'", ' ').includes("'"))
    throw Error('脚本包含不支持的符号或过长的语句。');
  if (/^create\s+table\s+orders\s*\(\s*order_id\s+varchar\s+primary\s+key\s*,\s*customer_id\s+varchar\s+not\s+null\s*,\s*placed_at\s+timestamp\s+not\s+null\s*,\s*status\s+varchar\s+not\s+null\s*\)$/i.test(sql) && !group && !state.names.has('orders')) {
    state.names.add('orders');
    return {label:'CREATE TABLE',command:sql.replace(/^create/i,'CREATE TEMP'), query:'SELECT * FROM orders'};
  }
  const create = /^create\s+(?:temp(?:orary)?\s+)?(table|view)\s+([a-z_]\w*)\b/.exec(core);
  if (create) {
    const [,kind,name] = create;
    if (!/^(?:demo_[a-z_]{1,32}|idx_demo|t|v|tt|tv|tmp_[a-z_]{1,32})$/.test(name) ||
        state.names.has(name) || state.macros.has(name) || /^demo_(employees|events|dirty|salary_history|nested)$/.test(name))
      throw Error('请为本段临时表或视图使用独立的 demo_ 或 tmp_ 名称。');
    const body = sql.slice(create[0].length).trim();
    const as = /^as\s+([\s\S]+)$/i.exec(body);
    if (as) checked(as[1], true, group, state.names);
    else if (kind !== 'table' || !/^\([\w\s(),>=]+\)$/.test(body) ||
             body.match(/\w+/g)?.some(w => !/^(id|x|name|v|salary|dept|employee_code|snapshot_date|amount|integer|varchar|date|primary|key|not|null|unique|check|0)$/i.test(w)))
      throw Error('只支持简单的临时表定义或 AS 查询。');
    state.names.add(name);
    return {command:'CREATE TEMP ' + kind + ' ' + name + ' ' + body, label:'CREATE ' + kind.toUpperCase()};
  }
  if (/^(begin(?:\s+transaction)?|commit|rollback)$/.test(core)) {
    if (Boolean(state.transaction) === (verb === 'begin'))
      throw Error('请成对使用 BEGIN 和 COMMIT 或 ROLLBACK。');
    if (verb === 'rollback') state.names = state.transaction;
    state.transaction = verb === 'begin' ? new Set(state.names) : null;
    return {command:sql, label:verb.toUpperCase()};
  }
  const target = /^(insert\s+into|update|delete\s+from|truncate(?:\s+table)?|drop\s+table|alter\s+table|describe|merge\s+into)\s+([a-z_]\w*)\b(?!\s*\.)/.exec(core);
  if (!target || !state.names.has(target[2]))
    throw Error('仅支持查询和本段创建的临时表操作，不能访问文件、挂载数据库或加载扩展。');
  const rest = core.slice(target[0].length).trim();
  if (verb === 'describe' && !rest) return {query:sql, label:'DESCRIBE'};
  if (verb === 'drop' && !rest) state.names.delete(target[2]);
  // DML is a separate, narrower vocabulary than the SELECT allowlist.
  const allowed = /^(id|v|salary|dept|name|employee_code|snapshot_date|amount|active|boolean|true|integer|default|add|column|drop|set|where|values|null|on|conflict|do|update|excluded|as|t|s|using|when|matched|then|not|insert|select|date|from|demo_employees|lpad|varchar)$/;
  if (verb === 'describe' || (['drop','truncate'].includes(verb) && rest) ||
      (rest.match(/[a-z_]\w*/g) || []).some(w => !allowed.test(w)) ||
      /\bfrom\b(?!\s+demo_employees\b)/.test(rest) ||
      (/\bselect\b/.test(rest) && !['insert','merge'].includes(verb)))
    throw Error('此临时表操作超出示例范围。');
  boundedExamples(sql, sql.replace(/'(?:''|[^'\r\n])*'/g, v => ' '.repeat(v.length)),
                  message => { throw Error(message); });
  return {command:sql, label:verb.toUpperCase()};
}

function atStep(error, part, multiple) {
  if (!multiple && !error.line) return error;
  const line = part.line + (error.line || 1) - 1;
  const detail = String(error.message || error);
  const message = detail.includes('_setThrew') ?
    '离线 DuckDB 无法执行该查询，请检查表名、函数和日期时区支持。' : detail;
  return Object.assign(Error((multiple ? '第 ' + part.index + ' 条 · ' : '') + message), {line});
}

function checked(query, inline, group, names = new Set()) {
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
    if (series(sql) || literalPivot(sql)) return sql;
    if (/\bpivot\b/i.test(core) && !/\bin\s*\(/i.test(core))
      throw Error('请用 IN 指定 PIVOT 输出列，避免自动探测。');
    if (/\binto\b/i.test(core) && (!/\bunpivot\b/i.test(core) || /\binto\b(?!\s+name\b)/i.test(core)))
      throw Error('不支持写入。');
    if (/\bwith\s+recursive\b/i.test(core))
      throw Error('递归仅支持 t(n) 每次加 1、以 n < 整数终止，最多 150 行。');
    if (!group && !names.size && (/\bfrom\s+(demo_\w+|main\b|users\b|students\b|customers\b|transactions\b|order_stage_history\b)/i.test(core)
        || (/^\s*select\b/i.test(core) && /\bfrom\s+account\b/i.test(core))))
      throw Error('本段依赖尚未装载的示例表，请使用含 VALUES 的独立查询。');
  }
  if (!(inline ? /^\s*(select|with|values|pivot|unpivot)\b/i : /^\s*select\b/i).test(core))
    fail('只支持独立只读查询，不能建表、写入或访问文件。', Math.max(0, core.search(/\S/)));
  if (inline) boundedExamples(sql, core, fail);
  const invalid = (inline ? core.replace(/[{}]/g, ' ').replace(/\|\|/g, '  ') : core).search(/[^\w\s.,:()[\]=<>!+*/%-]|--|\/\*/);
  if (invalid >= 0) fail(inline ? '不支持该符号或块注释，请使用单条查询。' : '仅支持单条只读查询，不能包含注释或其他语句。', invalid);
  const selects = (core.match(/\bselect\b/gi) || []).length;
  // Allow the four simple projections of a symmetric bag difference.
  const difference = inline && selects === 7 &&
    (core.match(/\bselect\s+\*\s+from\s+(?:actual|expected)\b/gi) || []).length === 4 &&
    (core.match(/\bexcept\s+all\b/gi) || []).length === 2;
  if (selects > 4 && !difference) throw Error('查询最多可包含 4 个 SELECT。');
  for (const match of core.matchAll(/[a-z_]\w*/gi))
    if (!names.has(match[0].toLowerCase()) && !words.has(match[0].toUpperCase()) && !(group && sampleWords.has(match[0].toUpperCase())) && !(inline && examples.has(match[0].toUpperCase()))) fail('实验不支持该名称或函数：' + match[0], match.index);
  return sql;
}

function scalar(value, type, special) {
  if (value == null) return null;
  if (typeof value === 'bigint')
    return Number.isSafeInteger(Number(value)) ? Number(value) : String(value);
  if (typeof value === 'number' && !Number.isFinite(value)) {
    if (special) return String(value);
    throw Error('计算结果超出有限数范围。');
  }
  if (type.typeId === 8 || type.typeId === 10)
    return new Date(Number(value)).toISOString().slice(0, type.typeId === 8 ? 10 : type.timezone ? 24 : 23);
  if (typeof value === 'object') return String(value);
  return value;
}

let connection;
self.onmessage = async ({data:{prepare,sql,data,parquet,excel,json,icu,eh}}) => {
  try {
    if (prepare) {
      importScripts('./duckdb.js');
      const useEH = eh === true && !parquet && !excel && !json && !icu;
      if (useEH && typeof WebAssembly.Exception !== 'function')
        throw Error('此示例需要支持 WebAssembly 异常处理的浏览器。');
      const binary = useEH ? 'duckdb-eh.wasm' : 'duckdb-mvp.wasm';
      connection = await self.startDuckDB(new URL(binary, self.location.href).href, useEH);
      connection.query('SET autoinstall_known_extensions=false');
      connection.query('SET autoload_known_extensions=false');
      if (excel === true || parquet === true || json === true || icu === true) {
        const repo = new URL('./extensions', self.location.href);
        if (!['http:', 'https:'].includes(repo.protocol)) throw Error('扩展需要通过站点加载。');
        connection.query("SET custom_extension_repository='" + repo.href.replaceAll("'", "''") + "'");
        for (const name of [parquet === true && 'parquet', excel === true && 'excel',
                            json === true && 'json', icu === true && 'icu'].filter(Boolean)) {
          try { connection.query('LOAD ' + name); }
          catch { throw Error('站内 DuckDB ' + name + ' 扩展加载失败，请刷新重试。'); }
        }
      }
      if (icu === true) connection.query("SET TimeZone='UTC'");
      for (const option of ["allowed_paths=[" + allowedPaths + "]",'enable_external_access=false',"memory_limit='96MB'",'lock_configuration=true'])
        connection.query('SET ' + option);
      self.postMessage({ready:true});
      return;
    }
    let group = data?.museumDataset;
    const inline = data == null || !!group || data?.expectError === 'duplicate-key';
    const parts = inline ? statements(sql) : [{sql,line:1,index:1}];
    const multiple = parts.length > 1;
    const state = {names:new Set(), macros:new Set(), sequences:new Set(), prepared:new Set(), transaction:false, outputs:new Set()};
    const hasFiles = inline && parts.some(p => /\b(?:read_csv|read_parquet|read_xlsx|read_json|copy|load)\b/i.test(p.sql.replace(/'(?:''|[^'])*'/g,'')));
    const plan = (inline && catalogLesson(parts, group)) || parts.map(part => {
      try {
        if (hasFiles && (/\b(?:read_csv|read_parquet|read_xlsx|read_json|copy|load|glob|demo_reject_errors)\b/i.test(part.sql.replace(/'(?:''|[^'])*'/g,'')))) {
          const step = planFile(part,state);
          if (step.group && group && step.group !== group) throw Error('同一代码块只能使用一组样例。');
          group ||= step.group;
          return step;
        }
        if (!multiple && inline && /^(?:describe|explain|create\s+(?:or\s+replace\s+temp\s+(?:table|view)|table\s+orders\b))\s*/i.test(part.sql)) {
          const step = scriptStep(part,state,group);
          if (!step.query && !step.execute) throw Error('请提供可预览的查询。');
          return step;
        }
        return multiple ? scriptStep(part, state, group) : {query:checked(part.sql, inline, group)};
      } catch (e) { throw atStep(e, part, multiple); }
    });
    if (state.transaction) throw Error('请用 COMMIT 或 ROLLBACK 结束事务。');
    if (group) await seed(group, data?.windowEvent);
    for (const [name, schema] of Object.entries(schemas)) {
      if (!data || !Object.hasOwn(data, name)) continue;
      connection.query('CREATE TABLE ' + name + '(' + schema + ')');
      const insert = connection.prepare('INSERT INTO ' + name + ' VALUES (' +
        schema.split(',').map(() => '?').join(',') + ')');
      try { for (const row of data[name]) insert.query(...row); }
      finally { insert.close(); }
    }
    const results = [];
    const files = new Set();
    for (const [i,step] of plan.entries()) {
      const {query, command, label} = step;
      try {
        if (step.path) runFile(step, files);
        if (command) connection.query(command);
        const table = step.execute ? resultTable(connection.query(step.execute)) : query ? readTable(query) : step.source ? {columns:['内存文件'],rows:[[step.path]]} : {};
        results.push(multiple ? {index:i+1, line:parts[i].line, label, ...table} : table);
      } catch (e) {
        if (data?.expectError === 'duplicate-key' && i === plan.length - 1 && label === 'INSERT' &&
            /^Constraint Error: Duplicate key .+ violates primary key constraint\./.test(e.message)) {
          self.postMessage({results, expectedError:{index:i+1, line:parts[i].line, detail:e.message}});
          return;
        }
        const failure = atStep(e, parts[i], multiple);
        if (results.length) failure.results = results;
        throw failure;
      }
    }
    const reply = multiple ? {results} : results[0];
    // Trusted diagnostics only. No SQL fragments or identifiers from the client.
    if (data?.windowEvent && group === 'employees' && multiple) {
      reply.frames = readTable(`SELECT event_id,
        string_agg(CAST(event_id AS VARCHAR), ',') OVER
          (ORDER BY event_at, event_id ROWS BETWEEN 2 PRECEDING AND CURRENT ROW),
        string_agg(CAST(event_id AS VARCHAR), ',') OVER
          (ORDER BY event_at RANGE BETWEEN INTERVAL '1 hour' PRECEDING AND CURRENT ROW)
        FROM demo_events WHERE id=1 ORDER BY event_at,event_id`).rows;
    }
    if (files.size) {
      const formats = [];
      if (plan.some(s => s.path && !s.parquet && !s.excel && !s.json)) formats.push('CSV');
      if (plan.some(s => s.parquet)) formats.push('Parquet');
      if (plan.some(s => s.json)) formats.push('JSON');
      if (plan.some(s => s.excel)) formats.push('Excel');
      reply.fileMode = '内存样例 ' + formats.join(' / ');
    }
    self.postMessage(reply);
  } catch (error) {
    const detail = String(error.message || error);
    const message = {error: detail.includes('_setThrew')
      ? '离线 DuckDB 无法执行该查询，请检查表名、函数和日期时区支持。' : detail};
    if (error.line) message.line = error.line;
    if (error.results) message.results = error.results;
    self.postMessage(message);
  }
};

function readTable(query) {
  const result = connection.query('SELECT * FROM (' + query + ') AS museum_result LIMIT 151');
  return resultTable(result, /\b(?:isinf|isnan|isfinite)\s*\(/i.test(query.replace(/'(?:''|[^'])*'/g,'')));
}

function resultTable(result, special = false) {
  const fields = result.schema.fields;
  if (fields.length > 16) throw Error('请将结果限制在 16 列内。');
  if (result.numRows > 150) throw Error('结果超过 150 行，请添加 LIMIT。');
  const vectors = fields.map((_,i) => result.getChildAt(i));
  const rows = Array.from({length:result.numRows}, (_,i) =>
    vectors.map((v,j) => scalar(v.get(i), fields[j].type, special)));
  return {columns:fields.map(f => f.name), rows};
}
