import {compute} from './runtime.js';
import {execute} from './sql.js';

const labels = {
  rank: ['A', '同分之后，下一名是第几名？', 'scores(id, score)'],
  join: ['B', '连接后，订单金额为什么会变？', 'orders(id, k, amount) · tags(id, k)'],
  mean: ['C', '哪些账户高于同币种均值？', 'accounts(id, currency, balance)']
};
const functions = ['ROW_NUMBER', 'RANK', 'DENSE_RANK'];
const explanations = [
  '每行占一个序号。同分时按 ID 升序排列，确保顺序稳定。',
  '同分共享名次。下一组的名次，等于前面所有行数加一。',
  '同分共享名次。每遇到一个新分数，名次只加一。'
];

function node(tag, cls, ...children) {
  const element = document.createElement(tag);
  if (cls) element.className = 'lab-' + cls;
  element.append(...children);
  return element;
}
const div = (cls, ...children) => node('div', cls, ...children);

// Reuse the article highlighter. Some lessons have no static source blocks.
let sqlReady;
function loadSqlColors() {
  if (window.hljs) return Promise.resolve();
  return sqlReady ??= new Promise(resolve => {
    const url = new URL('../highlight.min.js', import.meta.url);
    const pending = Array.from(document.scripts).find(s => s.src.split('?')[0] === url.href);
    const script = pending || document.createElement('script');
    script.addEventListener('load', resolve, {once:true});
    script.addEventListener('error', resolve, {once:true});
    // Never race a slow article script against a timer. Editing stays native
    // while the shared request is pending, and load repaints the current SQL.
    if (!pending) {
      script.src = url.href;
      document.head.append(script);
    }
  });
}

function sqlEditor(label) {
  const input = node('textarea');
  input.spellcheck = false;
  input.setAttribute('aria-label', label);
  const mirror = div('syntax');
  // Without the matching lab stylesheet the native textarea is sufficient.
  mirror.style.display = 'var(--lab-syntax-display, none)';
  mirror.setAttribute('aria-hidden', 'true');
  // Measure each logical line with the same wrapping as the textarea.
  // The numbers stay in the margin even when the query spans visual rows.
  const lines = div('lines');
  lines.style.display = 'var(--lab-lines-display, none)';
  lines.setAttribute('aria-hidden', 'true');
  const box = div('editor', lines, mirror, input);
  let current, errorLine, numberedSql;
  function trackCaret() {
    if (!lines.childElementCount) return;
    const pos = input.selectionDirection === 'backward' ? input.selectionStart : input.selectionEnd;
    const row = lines.children[input.value.slice(0, pos).split('\n').length - 1];
    if (row === current) return;
    current?.classList.remove('lab-current');
    current = row;
    current?.classList.add('lab-current');
  }
  function markError(line) {
    errorLine?.classList.remove('lab-line-error');
    errorLine = line ? lines.children[line - 1] : null;
    if (errorLine) {
      errorLine.classList.add('lab-line-error');
      input.scrollTop = errorLine.offsetTop - input.clientHeight / 3;
      sync();
    }
  }
  function sync() {
    mirror.style.width = input.clientWidth + 'px';
    mirror.style.height = input.clientHeight + 'px';
    mirror.scrollTop = input.scrollTop;
    mirror.scrollLeft = input.scrollLeft;
    lines.style.width = mirror.style.width;
    lines.style.height = mirror.style.height;
    lines.scrollTop = input.scrollTop;
  }
  function paint() {
    box.classList.remove('lab-colored');
    const sql = input.value;
    if (sql !== numberedSql) {
      markError(null);
      numberedSql = sql;
      const rows = sql.length > 12000 ? [] : sql.split('\n');
      lines.replaceChildren(...rows.map((text, i) => {
        const row = div('line', text || '\u200b');
        row.dataset.line = i + 1;
        return row;
      }));
      box.style.setProperty('--lab-gutter', (String(rows.length).length + 3) + 'ch');
      trackCaret();
      sync();
    }
    if (!box.isConnected || !window.hljs?.getLanguage('sql') || sql.length > 12000) return;
    try {
      // Only use escaped SQL emitted by the bundled grammar, never raw input.
      mirror.innerHTML = window.hljs.highlight(sql, {language:'sql'}).value;
      if (mirror.textContent !== sql) return;
      box.classList.add('lab-colored');
      sync();
    } catch { /* Keep the native textarea readable. */ }
  }
  input.addEventListener('input', paint);
  for (const event of ['selectionchange', 'focus', 'keyup', 'click', 'select'])
    input.addEventListener(event, trackCaret);
  input.addEventListener('scroll', sync);
  new ResizeObserver(sync).observe(input);
  return {input, box, paint, markError, set(sql) { input.value = sql; markError(null); paint(); trackCaret(); }};
}
function button(text, action, cls) {
  const el = node('button', cls, text);
  el.type = 'button';
  el.addEventListener('click', action);
  return el;
}
function select(label, options, value, change) {
  const el = node('select');
  el.setAttribute('aria-label', label);
  options.forEach(([v, text]) => el.add(new Option(text, v)));
  el.value = value;
  el.onchange = () => change(el.value);
  return el;
}
function table(title, columns, rows, highlight = -1) {
  const t = node('table');
  t.dataset.museumTableCopy = '1';
  t.append(node('caption', '', title));
  function line(section, cells, heading) {
    const tr = section.insertRow();
    cells.forEach((v, i) => {
      const cell = node(heading ? 'th' : 'td', i === highlight ? 'focus' : '',
        v instanceof Node ? v : String(v ?? 'NULL'));
      if (heading) cell.scope = 'col';
      else cell.dataset.column = columns[i];
      if (v === null) cell.classList.add('lab-null');
      tr.append(cell);
    });
  }
  line(t.createTHead(), columns, true);
  const body = t.createTBody();
  rows.forEach(row => line(body, row, false));
  return t;
}
// Compare positions, as in the existing ordered result contract. A missing
// value is distinct from SQL NULL. Mark only cells that actually exist.
function markDifferences(table, result, reference) {
  const left = [result.columns, ...result.rows];
  const right = [reference.columns, ...reference.rows];
  let count = 0;
  for (let r = 0; r < Math.max(left.length, right.length); r++) {
    const a = left[r] || [], b = right[r] || [];
    for (let c = 0; c < Math.max(a.length, b.length); c++) {
      if (a[c] === b[c]) continue;
      count++;
      const cell = table.rows[r]?.cells[c];
      if (!cell) continue;
      cell.classList.add('lab-diff');
      cell.title = c >= b.length ? '另一结果中没有此位置'
        : '另一结果同位置为 ' + JSON.stringify(b[c]);
    }
  }
  return count;
}
function results(kind, data, rule, rows, focus) {
  const title = '实时推演 · 预期结果';
  if (kind === 'rank') {
    const gap = rows.find(r => r[3] !== r[4]);
    const tied = rows.some(r => r[2] !== r[3]);
    const example = gap
      ? gap[0] + ' 的 RANK 是 ' + gap[3] + '，DENSE_RANK 是 ' + gap[4] + '。'
      : tied ? '并列组后没有下一名，试着让前两名同分，第三名不同分。'
        : '目前没有并列。将两个分数改成相同的值，观察三列的差别。';
    return [table(title, ['ID', '分数', '序号', '排名', '密集排名'], rows, focus + 2),
      functions[focus] + ' · ' + explanations[focus] + example];
  }
  if (kind === 'join') {
    const total = rows.reduce((s, r) => s + r[1], 0);
    const orig = data.orders.reduce((s, r) => s + r[2], 0);
    const counts = data.orders.map(([id]) => [id, rows.filter(r => r[0] === id && r[2] !== null).length]);
    const links = counts.map(([id,n]) => id + ' 匹配 ' + n + ' 次').join('，');
    return [table(title + ' · ' + rows.length + ' 行', ['订单', '金额', '标签'], rows, 1),
      '订单合计 ' + orig + ' → 连接后 ' + total + '。' + links + '。' +
      (rule === 'LEFT' ? '未匹配的订单保留，标签补 NULL。' : '未匹配的订单被移除。') +
      '每匹配一次就计入一次金额。NULL 与 NULL 也无法用等号匹配。'];
  }
  const above = rows.filter(r => r[4]).map(r => r[0]);
  const display = rows.map(([id, currency, balance, avg, higher]) => [
    id, currency, balance, Number(avg.toFixed(2)) === avg ? avg : '≈' + avg.toFixed(2),
    higher ? node('strong', 'above', '高于') : balance === avg ? '等于' : '低于'
  ]);
  return [table(title, ['ID', '币种', '余额', '组均值', '比较'], display),
    'M03 · 高于组均值的账户有 ' + above.length + ' 个' + (above.length ? '（' + above.join('、') + '）' : '') +
    '。各币种单独计算，按未取整均值严格比较。单账户组等于自身均值。'];
}

export function mount(root) {
  const {v, kind, unit, cases} = JSON.parse(root.dataset.museumLab);
  if (v !== 1 || !Object.hasOwn(labels, kind)) return;
  const [letter, question, schema] = labels[kind];
  const controls = div('controls');
  const sources = div('sources');
  const prediction = div('prediction');
  const note = div('note');
  note.setAttribute('role', 'status');
  const primary = sqlEditor('SQL 查询');
  const editor = primary.input;
  const feedback = div('feedback');
  feedback.setAttribute('role', 'status');
  const actual = div('actual');
  const comparison = sqlEditor('对照 SQL');
  const second = comparison.input;
  const alternate = div('actual');
  const editors = div('pair', primary.box);
  const resultsPair = div('pair', actual);
  const compare = button('比较两种写法', () => {
    if (second.isConnected) {
      comparison.box.remove();
      alternate.remove();
      compare.textContent = '比较两种写法';
    } else {
      editors.append(comparison.box);
      comparison.set(model?.sql || editor.value);
      resultsPair.append(alternate);
      compare.textContent = '关闭对照';
      second.focus();
    }
    stale();
  });
  second.oninput = () => stale();
  let data, rule, model, revision = 0, custom = false, focus = 1;
  const scene = select('场景', cases.map((c,j) => [j,c.name]), 0, load);
  const modified = new Option('自定义', '-1');
  modified.disabled = true;
  scene.add(modified);

  function stale() {
    ++revision;
    primary.markError(null);
    comparison.markError(null);
    actual.replaceChildren();
    alternate.replaceChildren();
    feedback.textContent = custom ? '保留了手写查询，请重新执行核对当前数据。' : '';
    run.disabled = !model;
  }
  editor.oninput = () => { custom = editor.value !== model?.sql; stale(); };
  const restore = button('载入当前规则', () => {
    if (model) { custom = false; primary.set(model.sql); stale(); }
  });
  const run = button('执行 SQL', async () => {
    const active = ++revision;
    run.disabled = true;
    actual.replaceChildren();
    alternate.replaceChildren();
    primary.markError(null);
    comparison.markError(null);
    feedback.textContent = '正在加载 DuckDB-Wasm，加载时间不计入查询限时…';
    let ready = 0, finished = false;
    try {
      const queries = second.isConnected ? [editor.value, second.value] : [editor.value];
      const [first, other] = await Promise.all(queries.map((sql,i) =>
        execute(sql, structuredClone(data), () => {
          if (active !== revision || finished) return;
          feedback.textContent = ++ready === queries.length ? 'DuckDB-Wasm 正在执行…' : '正在等待另一侧的 DuckDB-Wasm 就绪…';
        }).catch(error => {
          const side = queries.length > 1 ? (i ? 'B · ' : 'A · ') : '';
          const line = error.line ? '第 ' + error.line + ' 行 · ' : '';
          throw Object.assign(new Error(side + line + error.message), {line:error.line, index:i});
        })));
      const {columns, rows} = first;
      if (active !== revision) return;
      const same = rows.length === model.rows.length && rows.every((row, i) =>
        row.length === model.rows[i].length && row.every((value, j) => value === model.rows[i][j]));
      const names = JSON.stringify(columns) === JSON.stringify(model.columns);
      feedback.textContent = same && names ? '核对通过，列名、行序与值均符合预期。'
        : same ? '行值相同，列名与预期不同。'
        : '结果与预期不同。请对照上表检查列顺序、行序和计算规则。';
      const firstTable = table((other ? 'A · ' : '') + 'DuckDB-Wasm 实际结果 · ' + rows.length + ' 行', columns, rows);
      const count = markDifferences(firstTable, first, other || model);
      if (other) {
        const secondTable = table('B · DuckDB-Wasm 实际结果 · ' + other.rows.length + ' 行', other.columns, other.rows);
        markDifferences(secondTable, other, first);
        feedback.textContent = 'A · ' + feedback.textContent +
          (!count ? ' A 与 B 的列名、行序和值相同。' : ' A 与 B 的结果不同，按行列位置共 ' + count + ' 处差异（含表头）。');
        alternate.append(secondTable);
      } else if (count) {
        feedback.textContent += ' 与预期共 ' + count + ' 处差异（含表头和缺失项）。';
      }
      actual.append(firstTable);
    } catch (err) {
      if (active === revision) {
        feedback.textContent = '执行失败 · ' + err.message;
        if (err.line) (err.index ? comparison : primary).markError(err.line);
      }
    } finally {
      finished = true;
      if (active === revision) run.disabled = false;
    }
  }, 'primary');
  for (const input of [editor, second]) {
    input.setAttribute('aria-keyshortcuts', 'Control+Enter Meta+Enter');
    input.addEventListener('keydown', event => {
      if (event.key === 'Enter' && (event.ctrlKey || event.metaKey) && !event.isComposing) {
        event.preventDefault();
        if (!event.repeat && !run.disabled) run.click();
      }
    });
  }
  const panel = node('details', 'sql', node('summary', '', '编辑 SQL，用 DuckDB-Wasm 验证'),
    div('hint', '本机隔离执行 · 仅限示例词表内的单条 SELECT · 虚构数据'), div('schema', schema),
    editors, div('actions', run, restore, compare, div('hint', 'Ctrl / ⌘ + Enter 执行')), feedback, resultsPair);
  panel.addEventListener('toggle', async () => {
    if (!panel.open) return;
    await loadSqlColors();
    primary.paint();
    if (second.isConnected) comparison.paint();
  });

  function refresh() {
    const invalid = sources.querySelector('input:invalid');
    scene.value = invalid ? '-1' : String(cases.findIndex(c =>
      c.rule === rule && JSON.stringify(c.data) === JSON.stringify(data)));
    if (invalid) {
      prediction.replaceChildren();
      note.textContent = invalid.getAttribute('aria-label') + ' 需填 ' + invalid.min + ' 至 999999 的整数' +
        (invalid.required ? '。' : '，留空表示 NULL。');
      model = null;
    } else {
      model = compute(kind, data, rule);
      const [output, message] = results(kind, data, rule, model.rows, focus);
      prediction.replaceChildren(output);
      note.textContent = message;
      if (!custom) primary.set(model.sql);
    }
    restore.disabled = !model;
    stale();
  }
  function number(row, index, label, key = false) {
    const input = node('input');
    input.setAttribute('aria-label', row[0] + ' ' + label);
    Object.assign(input, {type: 'number', min: key ? '1' : '0', max: '999999', step: '1',
      required: !key, inputMode: 'numeric', placeholder: key ? 'NULL' : '', value: row[index] ?? ''});
    input.oninput = () => {
      if (input.validity.valid) row[index] = input.value === '' ? null : input.valueAsNumber;
      refresh();
    };
    return input;
  }
  function load(i) {
    const sample = cases[i];
    data = structuredClone(sample.data);
    rule = sample.rule;
    focus = 1;
    controls.replaceChildren(node('label', '', '场景 ', scene));
    sources.replaceChildren();
    const setRule = value => { rule = value; refresh(); };
    if (kind === 'rank') {
      controls.append(select('排序方向', [['DESC','降序 ↓'],['ASC','升序 ↑']], rule, setRule),
        select('对照函数', functions.map((f,j) => [j,f]), focus, value => {
          focus = Number(value);
          const [output, message] = results(kind, data, rule, model?.rows || [], focus);
          if (model) { prediction.replaceChildren(output); note.textContent = message; }
        }));
      sources.append(table('修改分数', ['ID','分数'], data.scores.map(r => [r[0], number(r,1,'分数')])));
    } else if (kind === 'join') {
      controls.append(select('连接方式', [['LEFT','LEFT JOIN'],['INNER','INNER JOIN']], rule, setRule),
        node('span','hint','连接键留空为 NULL'));
      sources.append(table('订单 · orders', ['ID','键','金额'], data.orders.map(r =>
        [r[0],number(r,1,'订单键',true),number(r,2,'金额')])),
        table('标签 · tags', ['ID','键'], data.tags.map(r => [r[0],number(r,1,'标签键',true)])));
    } else {
      sources.append(table('修改账户', ['ID','币种','余额'], data.accounts.map(r =>
        [r[0],select(r[0] + ' 币种', [['USDT','USDT'],['USDC','USDC']], r[1], value => {
          r[1] = value; refresh();
        }),number(r,2,'余额')])));
    }
    refresh();
  }
  load(0);
  const heading = div('heading', div('unit', '实验 ' + letter + '　' + unit),
    button('重置', () => { custom = false; if (second.isConnected) compare.click(); load(0); }));
  const block = div('body', heading, div('question', question), controls,
    div('grid', sources, prediction), note, panel);
  root.setAttribute('aria-label', question);
  root.dataset.kind = kind;
  root.replaceChildren(block);
}

// Page-local default. The site’s existing reader controls still own user choices.
const labs = document.querySelectorAll('section[data-museum-lab]');
if (labs.length) {
  let preferred;
  try { preferred = localStorage.getItem('org-museum-reading-width'); } catch { /* private browsing */ }
  if (!preferred) {
    document.documentElement.dataset.readingWidth = '980';
    document.querySelector('.museum-settings-menu')?._updateReadingPreview?.();
  }
}
for (const el of labs) {
  try { mount(el); } catch (err) { console.error('实验未加载，保留静态示例', err); }
}
