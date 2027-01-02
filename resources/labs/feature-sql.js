// Emit a single, bounded VALUES query. No row, event or fact is preselected
// by the UI's JavaScript feature calculator; DuckDB derives all feature values.
function check(ok, label) {
  if (!ok) throw Error('特征核验输入无效：' + label)
}
function integer(n, lo, hi) {
  check(Number.isSafeInteger(n) && n >= lo && n <= hi, lo + '–' + hi + ' 整数')
  return n
}
function values(rows) {
  return rows.map(row => '(' + row.join(', ') + ')').join(',\n    ')
}
function windowQuery({rows, start, end}) {
  check(Array.isArray(rows) && rows.length <= 16, '窗口交易最多 16 笔')
  integer(start, 0, 1439)
  integer(end, start + 1, 1440)
  const input = rows.map(row => {
    check(Array.isArray(row) && row.length === 2, '每笔交易须有时刻和金额')
    const [time, amount] = row
    return [integer(time, 0, 1439), amount === null ? 'NULL' : integer(amount, -50000, 50000)]
  })
  // A sentinel outside the day permits an empty VALUES source.
  return `SELECT
  CASE WHEN COUNT(*) = COUNT(amount)
       THEN COALESCE(SUM(amount) FILTER (WHERE amount > 0), 0) END AS amount,
  CASE WHEN COUNT(*) = COUNT(amount)
       THEN COUNT(*) FILTER (WHERE amount > 0) END AS n
FROM (VALUES
    ${values(input.length ? input : [[-1, 0]])}
) AS t(ts, amount)
WHERE ts >= ${start} AND ts < ${end};`
}
function eventRows(rows, optional) {
  check(Array.isArray(rows) && (optional || rows.length) && rows.length <= 16, '事件条数')
  const token = x => {
    if (optional && x === null) return 'NULL'
    check(typeof x === 'string' && /^[A-Z]{1,8}$/.test(x), '账户或币种')
    return "'" + x + "'"
  }
  return rows.map(({time, account, currency}, index) => [
    index + 1, time === null ? 'NULL' : integer(time, 0, 1439), token(account), token(currency)
  ])
}
function sequenceQuery({deposits, withdrawals}) {
  const d = eventRows(deposits, true)
  const w = eventRows(withdrawals, false)
  // Always supply typed string columns, even if every added deposit is
  // excluded by an unknown account or currency. ID zero cannot match.
  d.push([0, 'NULL', "''", "''"])
  return `WITH t AS (
  SELECT a.id, a.ts,
    MAX(b.ts) FILTER (WHERE b.ts < a.ts) AS prev,
    COUNT(b.id) > COUNT(b.ts) AS k
  FROM (VALUES
    ${values(w)}
  ) AS a(id, ts, account, currency)
  LEFT JOIN (VALUES
    ${values(d)}
  ) AS b(id, ts, account, currency)
    ON a.account = b.account AND a.currency = b.currency AND b.id > 0
  GROUP BY a.id, a.ts
)
SELECT CASE WHEN ts IS NULL THEN NULL
            WHEN prev IS NOT NULL THEN TRUE
            WHEN k THEN NULL ELSE FALSE END,
       CASE WHEN NOT k THEN ts - prev END AS minutes
FROM t ORDER BY id;`
}
function timelineQuery({cases, day, policy}) {
  integer(day, 1, 31)
  const mode = ['原始记录', '起点未定', '从重开算', '从首次开启算'].indexOf(policy)
  check(mode >= 0, '重开情境')
  check(cases && typeof cases === 'object' && !Array.isArray(cases), '案件集')
  const groups = Object.values(cases)
  check(groups.length > 0 && groups.length <= 6, '案件条数')
  const rows = groups.flatMap((events, i) => {
    check(Array.isArray(events) && events.length > 0 && events.length <= 3, '案件事件条数')
    return events.map((entry, j) => {
      check(Array.isArray(entry) && entry.length === 2, '每个案件事件须有日期和状态')
      const [date, state] = entry
      check(state === ['开启', '结案', '假设重开'][j], '案件状态顺序')
      return [i+1, integer(date, j ? events[j-1][0]+1 : 1, 31), j]
    })
  })
  return `WITH t AS (
  SELECT id, MAX(k) AS v, MIN(ts) AS x, MAX(ts) AS y
  FROM (SELECT id,
          CASE WHEN ts <= ${day} AND (k < 2 OR ${mode} > 0) THEN ts END AS ts,
          CASE WHEN ts <= ${day} AND (k < 2 OR ${mode} > 0) THEN k END AS k
        FROM (VALUES
    ${values(rows)}
        ) AS a(id, ts, k)) AS b
  GROUP BY id
)
SELECT v <> 1,
       CASE WHEN v = 0 OR (v = 2 AND ${mode} = 3) THEN ${day} - x
            WHEN v = 2 AND ${mode} = 2 THEN ${day} - y END
FROM t ORDER BY id;`
}

export function featureQuery(key, data) {
  if (key === 'm07') return windowQuery(data)
  if (key === 'm08') return sequenceQuery(data)
  if (key === 'm11') return timelineQuery(data)
  throw Error('未登记的特征查询')
}
