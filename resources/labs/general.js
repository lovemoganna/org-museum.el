// V2 registry. All rules are fixed here. Lesson data only provides values and text.
const titles = {
  variable: '变量实验',
  relation: '关系探索',
  process: '过程模拟',
  decision: '决策训练'
};

function outgoing({edges}) {
  const counts = new Map();
  for (const [id] of edges) counts.set(id, (counts.get(id) || 0) + 1);
  return counts;
}

export function compute(kind, data) {
  switch (kind) {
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
    if (!area.isConnected) return stop();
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
  return stop;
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

const registry = {variable, relation, process: processLab, decision};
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
  const body = div('lab-body gl-body', div('lab-heading', div('lab-unit', titles[kind] + '　' + unit),
    control('重置', reset)), div('lab-question', question), area, note);
  reset();
  root.setAttribute('aria-label', question);
  root.dataset.kind = kind;
  root.replaceChildren(body);
}
