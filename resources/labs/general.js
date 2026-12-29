// V2 registry. All rules are fixed here. Lesson data only provides values and text.
const titles = {
  average: 'SQL 均值推演',
  summary: '列统计',
  ranking: '并列排名',
  group: '分组统计',
  matching: '连接推演',
  condition: '条件判断',
  balance: '余额核对',
  shared: '共享设备',
  variable: '变量实验',
  relation: '关系探索',
  process: '过程模拟',
  decision: '决策训练'
};

function sharedEvidence({links}) {
  const accounts = new Map();
  for (const [account, device] of links) {
    if (!accounts.has(account)) accounts.set(account, new Set());
    accounts.get(account).add(device);
  }
  const ids = [...accounts.keys()].sort();
  const result = [];
  for (const [i, a] of ids.entries()) {
    for (const b of ids.slice(i + 1)) {
      const devices = [...accounts.get(a)].filter(id => accounts.get(b).has(id)).sort();
      if (devices.length) result.push({pair:[a, b], devices});
    }
  }
  return result;
}

function outgoing({edges}) {
  const counts = new Map();
  for (const [id] of edges) counts.set(id, (counts.get(id) || 0) + 1);
  return counts;
}

export function compute(kind, data) {
  switch (kind) {
    case 'group': {
      const groups = new Map();
      for (const [key, value] of data.rows) {
        if (!groups.has(key)) groups.set(key, [key, 0, null]);
        if (value === null) continue;
        const group = groups.get(key);
        group[1]++;
        group[2] = (group[2] ?? 0) + value;
      }
      return [...groups.values()];
    }
    case 'matching':
      return data.rows.flatMap(([key, value], i) => {
        const matches = [];
        data.right.forEach(([other], j) => {
          if (key !== null && key === other) matches.push([i+1, j+1, value]);
        });
        return matches.length || data.inner ? matches : [[i+1, null, value]];
      });
    case 'condition':
      return data.values.map(x => x === null ? null :
        (data.strict ? x > data.threshold : x >= data.threshold));
    case 'summary': {
      const nums = data.values.filter(x => x !== null);
      return nums.length ? [nums.length, nums.reduce((a,b) => a+b,0), Math.min(...nums), Math.max(...nums)]
        : [0, null, null, null];
    }
    case 'ranking': {
      return data.values.map((x,i) => {
        if (x === null) return null;
        const ahead = data.values.filter(v => v !== null && (data.ascending ? v < x : v > x));
        const rank = 1 + ahead.length;
        return [rank + data.values.slice(0,i).filter(v => v === x).length, rank, 1 + new Set(ahead).size];
      });
    }
    case 'average': {
      const values = data.values.filter(x => x !== null);
      return [values.reduce((a,b) => a + b, 0), values.length];
    }
    case 'balance': {
      const end = data.entries.reduce((n, [, x, included]) => included ? n+x : n, data.opening);
      return [end, end - data.closing];
    }
    case 'shared':
      return sharedEvidence(data).map(row => row.pair);
    case 'variable': {
      const points = data.terms.reduce((n, [, x, w]) => n + x * w, 0);
      const weight = data.terms.reduce((n, [, , w]) => n + w, 0);
      return [points, weight, points >= data.threshold * weight];
    }
    case 'relation': {
      const counts = outgoing(data);
      return [counts.size, data.unique ? [...counts.values()].filter(n => n > 1).length : 0];
    }
    case 'process': {
      const blocked = data.steps.findIndex(([, ok]) => !ok);
      return [blocked < 0 ? data.steps.length : blocked, blocked < 0];
    }
    case 'decision':
      return data.options[data.answer];
    default:
      throw new Error('该实验尚未注册');
  }
}

function create(tag, cls, ...children) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  el.append(...children);
  return el;
}

const div = (cls, ...children) => create('div', cls, ...children);
const strong = value => create('strong', '', String(value));

function control(label, action, primary = false) {
  const el = create('button', primary ? 'lab-primary' : '', label);
  el.type = 'button';
  el.onclick = action;
  return el;
}

function toggle(label, value, update) {
  const input = create('input');
  input.type = 'checkbox';
  input.checked = value;
  input.onchange = () => update(input.checked);
  return create('label', 'gl-toggle', input, label);
}

function integerInput(label, value, change) {
  const field = create('input');
  Object.assign(field, {type:'number', min:'-1000000', max:'1000000', step:'1', required:true, value});
  field.setAttribute('aria-label', label);
  field.oninput = () => change(field.valueAsNumber);
  return field;
}

function labTable(caption, headers, rows) {
  const row = (items, tag) => create('tr', '', ...items.map(x => create(tag, '', x ?? 'NULL')));
  const table = create('table', '', create('caption', '', caption),
    create('thead', '', row(headers, 'th')), create('tbody', '', ...rows.map(r => row(r, 'td'))));
  // The article copy toolbar counts headers and omits editable input values.
  table.dataset.museumTableCopy = '1';
  return table;
}

function tableLab(kind, data, area, note) {
  const result = div('gl-result');
  const inputs = div('gl-samples');
  function chooser(label, choices, update) {
    const select = create('select', '', ...choices.map(([text, value]) => new Option(text, value)));
    select.onchange = () => { update(select.value); render(); };
    return create('label', 'gl-actions', label, select);
  }
  function keyInput(label, row) {
    const field = create('input');
    Object.assign(field, {type:'text', required:true, maxLength:32, value:row[0] ?? 'NULL'});
    field.setAttribute('aria-label', label);
    field.oninput = () => {
      const key = field.value.trim();
      field.setCustomValidity(key ? '' : '请输入键或 NULL');
      row[0] = key.toUpperCase() === 'NULL' ? null : key;
      render();
    };
    return field;
  }
  function amount(i, row, index) {
    const label = '第 ' + (i+1) + ' 行数值';
    const field = integerInput(label, row[index] ?? 0, value => {row[index] = value; render();});
    field.disabled = row[index] === null;
    const nullable = toggle('NULL', field.disabled, checked => {
      field.disabled = checked;
      row[index] = checked ? null : field.valueAsNumber;
      render();
    });
    nullable.querySelector('input').setAttribute('aria-label', label + '设为 NULL');
    return [field, nullable];
  }
  if (kind === 'condition') {
    area.append(div('gl-actions', chooser('比较规则', [['≥ 大于等于','>='],['> 大于','>']],
      value => {data.strict = value === '>';}),
      create('label','gl-actions','阈值',integerInput('阈值',data.threshold,
        n => {data.threshold = n; render();}))));
    inputs.append(labTable('输入值', ['原行','数值','空值'],
      data.values.map((_,i) => [i+1,...amount(i,data.values,i)])));
  } else {
    const join = kind === 'matching';
    inputs.append(labTable(join ? '左表' : '输入记录', ['原行',join ? '连接键' : '分组键','数值','空值'],
      data.rows.map((row,i) => [i+1,keyInput((join ? '左表' : '分组') + '第 ' + (i+1) + ' 行键',row),...amount(i,row,1)])));
    if (join) {
      area.append(chooser('连接方式', [['LEFT JOIN','LEFT'],['INNER JOIN','INNER']],
        value => {data.inner = value === 'INNER';}));
      inputs.append(labTable('右表', ['原行','连接键','标签'],
        data.right.map((row,i) => [i+1,keyInput('右表第 ' + (i+1) + ' 行键',row),row[1]])));
    }
  }
  const grid = div('gl-data-grid', inputs, result);
  if (kind === 'matching') grid.classList.add('gl-join-grid');
  area.append(grid);
  function render() {
    const bad = area.querySelector(':invalid');
    if (bad) {
      result.replaceChildren();
      note.textContent = bad.getAttribute('aria-label') +
        (bad.type === 'text' ? '不能为空，请输入键或 NULL。' : '须为 ±1000000 内的整数。');
      return;
    }
    const rows = compute(kind, data);
    if (kind === 'group') {
      result.replaceChildren(labTable('各组结果', ['分组键','非空数','合计','均值'],
        rows.map(([key,n,sum]) => [key,n,sum,n ? Number((sum/n).toFixed(2)) : null])));
      note.textContent = data.rows.length + ' 行分成 ' + rows.length +
        ' 组。相同键归为一组，NULL 键也归为一组。空值不参与计算，均值最多保留两位小数。';
    } else if (kind === 'matching') {
      const sum = list => list.reduce((n,v) => v === null ? n : (n ?? 0) + v, null) ?? 'NULL';
      result.replaceChildren(labTable('连接结果', ['左表行','右表行','标签','数值'],
        rows.map(([i,j,value]) => [i,j,j === null ? null : data.right[j-1][1],value])));
      const matched = rows.filter(row => row[1] !== null);
      const unique = new Set(matched.map(row => row[0])).size;
      note.replaceChildren(strong('结果 ' + rows.length + ' 行，合计 ' + sum(rows.map(row => row[2]))),
        '（左表合计 ' + sum(data.rows.map(row => row[1])) + '）。左表未匹配 ' + (data.rows.length-unique) +
        ' 行，' + (data.inner ? '不保留' : '保留并补 NULL') + '。重复匹配额外展开 ' +
        (matched.length-unique) + ' 行。键填 NULL 时不匹配。');
    } else {
      const yes = rows.filter(x => x === true).length;
      const unknown = rows.filter(x => x === null).length;
      result.replaceChildren(labTable('判断结果', ['原行','条件','判断'],
        rows.map((pass,i) => [i+1, (data.values[i] ?? 'NULL') + (data.strict ? ' > ' : ' ≥ ') +
          data.threshold, pass === null ? '未知' : pass ? '满足' : '不满足'])));
      note.textContent = '满足 ' + yes + ' 行，不满足 ' + (rows.length-yes-unknown) +
        ' 行，未知 ' + unknown + ' 行。NULL 与阈值比较的结果是未知。';
    }
  }
  render();
}

function numericLab(data, area, note, kind) {
  const mean = Array.isArray(data.values);
  const ranks = [];
  const stats = [];
  function render() {
    const bad = area.querySelector(':invalid');
    if (bad) {
      for (const output of [...stats, ...ranks.flat()]) output.textContent = '—';
      note.textContent = bad.getAttribute('aria-label') + '需要 −1000000 至 1000000 的整数。';
      return;
    }
    if (kind === 'summary') {
      const values = compute(kind, data);
      values.forEach((value,i) => {stats[i].textContent = value ?? 'NULL';});
      note.textContent = values[0] ? '共 ' + data.values.length + ' 行。NULL 不参与统计，0 是有效值。'
        : '没有非空值，计数为 0，其余结果为 NULL。';
    } else if (kind === 'ranking') {
      compute(kind, data).forEach((row,i) => ranks[i].forEach((el,j) => {
        el.textContent = row?.[j] ?? '—';
      }));
      note.textContent = (data.ascending ? '升序' : '降序') +
        '计算，保留原行顺序。并列时序号按原行号先后分配，排名跳号，密集排名连续。NULL 不参与。';
    } else if (mean) {
      const [sum, n] = compute('average', data);
      const value = sum / n;
      const display = Number(value.toFixed(2));
      note.replaceChildren('非空 ' + n + ' / ' + data.values.length + ' 行 · ',
        strong(n ? 'AVG = ' + sum + ' ÷ ' + n + (display === value ? ' = ' : ' ≈ ') + display
          : 'AVG = NULL'), n ? '。NULL 不参与分母，0 参与。' : '。没有非空值。');
    } else {
      const [end, diff] = compute('balance', data);
      const changes = data.entries.filter(row => row[2]).map(([,x]) => (x<0?' − ':' + ') + Math.abs(x));
      note.replaceChildren(data.opening + changes.join('') + ' = ' + end + '，期末记录 ' + data.closing + '。 ',
        strong('差额 ' + (diff > 0 ? '+' : '') + diff + (diff ? ' · 不一致' : ' · 一致')));
    }
  }
  const grid = div('gl-amounts');
  if (kind === 'summary') {
    area.append(div('gl-stats', ...['非空行数','合计','最小值','最大值'].map(label => {
      const value = strong('—');
      stats.push(value);
      return div('',label,value);
    })));
  }
  if (kind === 'ranking') {
    const direction = control('降序 ↓', () => {
      data.ascending = !data.ascending;
      direction.textContent = data.ascending ? '升序 ↑' : '降序 ↓';
      render();
    });
    area.append(div('gl-actions', '排序方向', direction));
    grid.classList.add('gl-ranking');
    grid.append(div('gl-amount gl-rank-header',
      ...['原行','数值','空值','序号','排名','密集排名'].map(label => create('span','',label))));
  }
  area.append(grid);
  if (mean) {
    data.values.forEach((x,i) => {
      const label = '第 ' + (i+1) + ' 行';
      const input = integerInput(label, x ?? 0, n => {data.values[i] = n; render();});
      input.disabled = x === null;
      const nullable = toggle('NULL', input.disabled, checked => {
        input.disabled = checked;
        data.values[i] = checked ? null : input.valueAsNumber;
        render();
      });
      nullable.querySelector('input').setAttribute('aria-label', label + ' 设为 NULL');
      const cells = kind === 'ranking' ? [strong('—'),strong('—'),strong('—')] : [];
      ranks.push(cells);
      grid.append(div('gl-amount', label, input, nullable, ...cells));
    });
  } else {
    const endpoint = (label,key) => div('gl-amount', label, integerInput(label, data[key],
      n => {data[key] = n; render();}));
    grid.append(endpoint('期初', 'opening'));
    data.entries.forEach((row,i) => {
      const label = (i+1) + ' · ' + row[0];
      const input = integerInput(label, row[1], n => {row[1] = n; render();});
      input.disabled = !row[2];
      const include = toggle('计入', row[2], checked => {
        input.disabled = !checked;
        row[2] = checked;
        render();
      });
      include.querySelector('input').setAttribute('aria-label', label + ' 计入');
      grid.append(div('gl-amount', label, input, include));
    });
    grid.append(endpoint('期末记录', 'closing'));
  }
  render();
}

function variable(data, area, note) {
  const grid = div('gl-factors');
  const products = [];
  function render() {
    const invalid = grid.querySelector(':invalid');
    if (invalid) {
      for (const product of products) product.textContent = '—';
      note.textContent = invalid.getAttribute('aria-label') + '需要 ' + invalid.min + ' 至 100 的整数。';
      return;
    }
    const [sum, weight, pass] = compute('variable', data);
    data.terms.forEach(([, x, w], i) => { products[i].textContent = '= ' + x * w; });
    const mean = sum / weight;
    const shown = mean.toFixed(2);
    note.replaceChildren('加权均值 ' + sum + ' ÷ ' + weight +
      (Number(shown) === mean ? ' = ' : ' ≈ ') + shown + '，',
      strong(pass ? '达到阈值' : '低于阈值'), '。判定按未舍入值计算，等于 ' + data.threshold + ' 时达标。');
  }
  function number(label, value, min, update, slider) {
    const el = create('input');
    Object.assign(el, {type: 'number', min, max: 100, value, required: true, step: 1});
    el.setAttribute('aria-label', label);
    el.oninput = () => {
      if (el.validity.valid) {
        update(el.valueAsNumber);
        if (slider) slider.value = el.value;
      }
      render();
    };
    return el;
  }
  function pair(label, value, update) {
    const range = create('input');
    Object.assign(range, {type: 'range', min: 0, max: 100, value});
    range.setAttribute('aria-label', label + '滑块');
    const input = number(label, value, 0, update, range);
    range.oninput = () => { input.value = range.value; input.oninput(); };
    return div('gl-pair', range, input);
  }
  data.terms.forEach((term, i) => {
    const [name, x, w] = term;
    const product = strong('');
    products.push(product);
    grid.append(div('gl-factor', strong(name), pair(name + '得分', x, v => { term[1] = v; }),
      div('gl-weight', '× 权重', number(name + '权重', w, 1, v => { term[2] = v; }), product)));
  });
  grid.append(div('gl-factor', strong('达标阈值'), pair('达标阈值', data.threshold, v => { data.threshold = v; })));
  area.append(grid);
  render();
}

function relation(data, area, note) {
  const nodes = div('gl-nodes');
  const lines = div('gl-links');
  const names = new Map(data.nodes.map(([id, name]) => [id, id + ' · ' + name]));
  const counts = new Map();
  function render() {
    const links = outgoing(data);
    const [active, conflicts] = compute('relation', data);
    const violations = [];
    for (const [id, output] of counts) {
      const n = links.get(id) || 0;
      const bad = data.unique && n > 1;
      if (bad) violations.push(id);
      output.classList.toggle('gl-warning', bad);
      output.textContent = (bad ? '超限 · ' : '') + n + ' 条出边';
    }
    note.replaceChildren(active + ' 个实体有出边。', strong(conflicts
      ? violations.join('、') + ' 超过每个起点一条的限制。'
      : '当前关系符合约束。'), ' 重复关系按记录计数。');
  }
  for (const node of data.nodes) {
    const count = create('span');
    const attr = create('input');
    attr.type = 'text';
    attr.value = node[2];
    attr.setAttribute('aria-label', node[0] + ' 属性');
    attr.oninput = () => { node[2] = attr.value; };
    counts.set(node[0], count);
    nodes.append(div('gl-entity', strong(names.get(node[0])), create('label', 'gl-attr', '属性', attr), count));
  }
  function paint(focusIndex) {
    lines.replaceChildren();
    const reversals = [];
    data.edges.forEach((edge, i) => {
      function endpoint(index) {
        const el = create('select');
        el.setAttribute('aria-label', '关系 ' + (i + 1) + (index ? ' 终点' : ' 起点'));
        for (const [id, name] of names) el.add(new Option(name, id));
        el.value = edge[index];
        el.onchange = () => { edge[index] = el.value; render(); };
        return el;
      }
      const start = endpoint(0), end = endpoint(2);
      const reverse = control('反向', () => {
        [edge[0], edge[2]] = [edge[2], edge[0]];
        start.value = edge[0];
        end.value = edge[2];
        render();
      });
      reversals.push(reverse);
      const duplicate = control('复制关系', () => {
        data.edges.splice(i + 1, 0, edge.slice());
        paint(i + 1);
      });
      duplicate.disabled = data.edges.length >= 16;
      const remove = control('移除', () => {
        data.edges.splice(i, 1);
        paint(Math.min(i, data.edges.length - 1));
      });
      remove.disabled = data.edges.length === 1;
      const actions = div('gl-actions', reverse, duplicate, remove);
      lines.append(div('gl-edge', start, strong('→ ' + edge[1] + ' →'), end, actions));
    });
    render();
    reversals[focusIndex]?.focus();
  }
  area.append(nodes, toggle('每个起点最多一条出边', data.unique, v => { data.unique = v; render(); }), lines);
  paint();
}

function shared(data, area, note) {
  const devices = [...new Set(data.links.map(link => link[1]))].sort();
  const inputs = div('gl-observations', strong('设备使用记录'));
  const pairs = div('gl-matches');
  const marks = [];
  function render() {
    const seen = new Set();
    data.links.forEach((link, i) => {
      const key = JSON.stringify(link);
      marks[i].textContent = seen.has(key) ? '重复，忽略' : '';
      seen.add(key);
    });
    const matches = sharedEvidence(data);
    pairs.replaceChildren(strong('共享设备的账户对'));
    if (!matches.length) pairs.append(div('gl-match-empty', '没有两个不同账户使用同一设备。'));
    for (const {pair, devices} of matches) {
      pairs.append(div('gl-match', strong(pair.join(' — ')), create('span', '', devices.join('、'))));
    }
    note.replaceChildren(data.links.length + ' 条记录，去重后 ' + seen.size + ' 条。共 ',
      strong(matches.length + ' 对账户'), ' 共享设备。同一对账户只计一次，共享设备不能证明账户属于同一人。');
  }
  data.links.forEach((link, i) => {
    const select = create('select');
    select.setAttribute('aria-label', '第 ' + (i + 1) + ' 条记录中账户 ' + link[0] + ' 的设备');
    for (const id of devices) select.add(new Option(id, id));
    select.value = link[1];
    select.onchange = () => { link[1] = select.value; render(); };
    const mark = create('span', 'gl-warning');
    marks.push(mark);
    inputs.append(div('gl-observation', strong(link[0]), select, mark));
  });
  area.append(div('gl-shared', inputs, pairs));
  render();
}

function processLab(data, area, note) {
  let timer = null, cursor = 0;
  const marks = [];
  function stop() {
    clearInterval(timer);
    timer = null;
  }
  function render() {
    const [limit, canFinish] = compute('process', data);
    const done = cursor === data.steps.length;
    const blocked = !canFinish && cursor === limit;
    if (done || blocked) stop();
    run.textContent = timer !== null ? '暂停' : cursor ? '继续执行' : '自动执行';
    run.disabled = blocked || done;
    next.disabled = run.disabled || timer !== null;
    marks.forEach((mark, i) => {
      mark.textContent = i < cursor ? '已完成' : i === cursor ? blocked ? '受阻' : '当前' : '待执行';
      mark.classList.toggle('gl-warning', i === cursor);
    });
    note.textContent = '已完成 ' + cursor + ' / ' + data.steps.length + '。' +
      (done ? '流程结束。' : blocked ? '请满足“' + data.steps[cursor][0] + '”的条件再继续。' :
        '下一步为“' + data.steps[cursor][0] + '”。');
  }
  function advance() {
    if (!area.isConnected) {
      stop();
      render();
      return;
    }
    if (data.steps[cursor]?.[1]) cursor++;
    render();
  }
  const next = control('下一步', advance, true);
  const run = control('自动执行', () => {
    if (timer !== null) stop();
    else timer = setInterval(advance, 1200);
    render();
  });
  data.steps.forEach((step, i) => {
    const mark = strong('');
    marks.push(mark);
    area.append(div('gl-step', strong((i + 1) + '. ' + step[0]),
      toggle('满足条件', step[1], value => {
        stop();
        cursor = Math.min(cursor, i);
        step[1] = value;
        render();
      }), mark));
  });
  area.append(div('gl-actions', next, run));
  render();
  return () => { stop(); render(); };
}

function decision(data, area, note, counter, second = false) {
  const facts = create('ul', 'gl-facts', ...data.facts.map(fact => create('li', '', fact)));
  const choices = div('gl-actions');
  data.options.forEach((text, i) => {
    const btn = control(text, () => {
      for (const item of choices.children) item.disabled = true;
      note.replaceChildren(strong(i === data.answer ? '与参考判断一致。' : '与参考判断不同。'),
        div('', '你的判断：' + text), div('', '参考判断：' + compute('decision', data)),
        div('', (counter ? '判断依据：' : '证据缺口：') + data.evidence), div('', '适用条件：' + data.condition));
      if (counter) {
        if (second) {
          const review = create('details', 'gl-compare', create('summary', '', '对照两次判断'));
          for (const [label, current, previous] of [['情境一', counter, data], ['情境二', data, counter]]) {
            const changed = current.facts.filter(fact => !previous.facts.includes(fact));
            review.append(div('', strong(label), '　', current.options[current.answer]),
              div('', changed.length ? changed.join('　') : '其余条件不变'), div('', current.evidence));
          }
          note.append(review);
        }
        note.append(control(second ? '返回原情境' : '改变证据，再判断', () => {
          area.replaceChildren();
          decision({...counter, options:data.options}, area, note, data, !second);
          area.querySelector('button').focus();
        }));
      }
      note.tabIndex = -1;
      note.focus();
    });
    choices.append(btn);
  });
  if (counter) area.append(strong(second ? '情境二' : '情境一'));
  area.append(facts, choices);
  note.textContent = '请根据现有事实先做判断，再查看参考依据。';
}

const registry = {variable, relation, shared, average:numericLab, balance:numericLab,
  group:(data,area,note) => tableLab('group',data,area,note),
  matching:(data,area,note) => tableLab('matching',data,area,note),
  condition:(data,area,note) => tableLab('condition',data,area,note),
  summary:(data,area,note) => numericLab(data,area,note,'summary'),
  ranking:(data,area,note) => numericLab(data,area,note,'ranking'), process: processLab, decision};
const disposers = new WeakMap();

export function mount(root, lab) {
  const {kind, unit, question} = lab;
  if (lab.v !== 2 || !Object.hasOwn(registry, kind) ||
      JSON.stringify(compute(kind, lab.data)) !== JSON.stringify(lab.expected) ||
      (lab.counter && (kind !== 'decision' ||
        compute('decision', {...lab.counter, options:lab.data.options}) !== lab.counter.expected))) {
    throw new Error('声明或预期结果无效');
  }
  const area = div('gl-area');
  const note = div('lab-note');
  note.setAttribute('role', 'status');
  function reset() {
    disposers.get(root)?.();
    area.replaceChildren();
    note.removeAttribute('tabindex');
    const dispose = registry[kind](structuredClone(lab.data), area, note, lab.counter);
    disposers.set(root, dispose || null);
  }
  if (kind === 'process') root.addEventListener('practice-pause', () => disposers.get(root)?.());
  const caption = kind === 'average' && unit.startsWith('table-average-')
    ? '平均值实验' : /^(section-|table-)/.test(unit) ? titles[kind] : titles[kind] + '　' + unit;
  const body = div('lab-body gl-body', div('lab-heading', div('lab-unit', caption),
    control('重置', reset)), div('lab-question', question), area, note);
  reset();
  root.setAttribute('aria-label', question);
  root.dataset.kind = kind;
  root.replaceChildren(body);
}
