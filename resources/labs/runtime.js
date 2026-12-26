// The independent model never reads or runs SQL. The SQL pane can test its predictions.
const byId = (a, b) => (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0);

function rank({ scores }, direction) {
  if (!['ASC', 'DESC'].includes(direction)) throw new Error('请选择升序或降序。');
  const sign = direction === 'ASC' ? 1 : -1;
  const sorted = scores.slice().sort((a, b) => sign * (a[1] - b[1]) || byId(a, b));
  let ordinal = 0;
  let dense = 0;
  const rows = sorted.map(([id, score], i) => {
    if (i === 0 || score !== sorted[i - 1][1]) {
      ordinal = i + 1;
      dense += 1;
    }
    return [id, score, i + 1, ordinal, dense];
  });
  const order = 'score ' + direction;
  return {
    columns: ['id', 'score', 'row_number', 'rank', 'dense_rank'],
    rows,
    sql: `SELECT id, score,
  ROW_NUMBER() OVER (ORDER BY ${order}, id ASC) AS row_number,
  RANK() OVER (ORDER BY ${order}) AS rank,
  DENSE_RANK() OVER (ORDER BY ${order}) AS dense_rank
FROM scores
ORDER BY ${order}, id ASC`
  };
}

function join({ orders, tags }, type) {
  if (!['LEFT', 'INNER'].includes(type)) throw new Error('请选择左连接或内连接。');
  const sortedTags = tags.slice().sort(byId);
  const rows = [];
  for (const [id, key, amount] of orders.slice().sort(byId)) {
    const matches = sortedTags.filter(([, k]) => key !== null && key === k);
    for (const [tag] of matches) rows.push([id, amount, tag]);
    if (matches.length === 0 && type === 'LEFT') rows.push([id, amount, null]);
  }
  return {
    columns: ['order_id', 'amount', 'tag_id'],
    rows,
    sql: `SELECT o.id AS order_id, o.amount, t.id AS tag_id
FROM orders AS o
${type} JOIN tags AS t ON o.k = t.k
ORDER BY o.id, t.id`
  };
}

function mean({ accounts }, rule) {
  if (rule !== 'GT') throw new Error('请使用严格大于同币种均值的规则。');
  const groups = new Map();
  for (const [, currency, balance] of accounts) {
    const group = groups.get(currency) || { sum: 0, count: 0 };
    group.sum += balance;
    group.count += 1;
    groups.set(currency, group);
  }
  const rows = accounts.slice().sort(byId).map(([id, currency, balance]) => {
    const { sum, count } = groups.get(currency);
    // Keep the predicate exact even when the displayed group mean is rounded.
    return [id, currency, balance, sum / count, Number(balance * count > sum)];
  });
  return {
    columns: ['id', 'currency', 'balance', 'avg_balance', 'above'],
    rows,
    sql: `SELECT id, currency, balance, avg_balance,
  CASE WHEN balance > avg_balance THEN 1 ELSE 0 END AS above
FROM (
  SELECT id, currency, balance,
    AVG(balance) OVER (PARTITION BY currency) AS avg_balance
  FROM accounts
) AS grouped
ORDER BY id`
  };
}

export function compute(kind, data, rule) {
  switch (kind) {
    case 'rank': return rank(data, rule);
    case 'join': return join(data, rule);
    case 'mean': return mean(data, rule);
    default: throw new Error('不支持的实验类型。');
  }
}
