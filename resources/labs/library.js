const node = (tag, text) => {
  const el = document.createElement(tag);
  if (text) el.textContent = text;
  return el;
};
const url = name => new URL(name, import.meta.url).href;
const styles = new Map();
function style(name) {
  if (styles.has(name)) return styles.get(name);
  if ([...document.styleSheets].some(sheet => sheet.href === url(name))) return;
  const link = node('link');
  link.rel = 'stylesheet';
  link.href = url(name);
  const ready = new Promise((resolve, reject) => {
    link.onload = resolve;
    link.onerror = () => { styles.delete(name); link.remove(); reject(new Error(name)); };
  });
  styles.set(name, ready);
  document.head.append(link);
  return ready;
}

// Read plain text only. Leave the original table, its links and its order alone.
function tables() {
  const result = [];
  for (const table of document.querySelectorAll('.article-container table')) {
    if (table.closest('[data-museum-lab]') || !table.tHead || table.tHead.rows.length !== 1) continue;
    const cells = row => Array.from(row.cells, cell => cell.textContent.trim());
    const fields = cells(table.tHead.rows[0]);
    const rows = Array.from(table.tBodies).flatMap(body => Array.from(body.rows, cells))
      .filter(row => row.length === fields.length && row.filter(Boolean).length >= 2);
    if (fields.length >= 2 && rows.length && !table.querySelector('[colspan],[rowspan]')) {
      result.push({fields, rows});
    }
  }
  return result;
}

function practice(host, {fields, rows}) {
  const column = node('select'), prompt = node('dl'), answer = node('textarea');
  column.setAttribute('aria-label', '隐藏列');
  fields.forEach((field, i) => column.add(new Option(field || '第 ' + (i+1) + ' 列', i)));
  column.selectedIndex = fields.length - 1;
  answer.placeholder = '先写下你的判断，再对照原文';
  answer.setAttribute('aria-label', '我的判断');
  const reveal = node('button', '核对原文'), next = node('button', '下一行');
  const reference = node('div'), count = node('span');
  reference.setAttribute('role', 'status');
  let index = 0;
  function draw() {
    const target = column.selectedIndex;
    prompt.replaceChildren();
    rows[index].forEach((value, i) => {
      if (i !== target) prompt.append(node('dt', fields[i] || '第 ' + (i+1) + ' 列'), node('dd', value || '（空）'));
    });
    count.textContent = '　' + (index + 1) + ' / ' + rows.length;
    reference.textContent = answer.value = '';
    reveal.onclick = () => { reference.textContent = column.selectedOptions[0].text + '　' + (rows[index][target] || '（空）'); };
  }
  column.onchange = draw;
  next.disabled = rows.length === 1;
  next.onclick = () => { index = (index + 1) % rows.length; draw(); };
  host.className = 'practice-table';
  host.append('隐藏列　', column, count, prompt, answer, reveal, next, reference);
  draw();
}

const sql = {rank:'窗口排名', join:'连接与金额', mean:'同币种均值'};
export async function open() {
  const [catalog] = await Promise.all([
    fetch(url('catalog.json')).then(r => r.json()), style('library.css'), style('labs.css')
  ]);
  const dialog = node('dialog'), nav = node('div'), choice = node('select');
  dialog.className = 'museum-practice';
  dialog.setAttribute('aria-label', '正文实验室');
  choice.setAttribute('aria-label', '选择实验');
  const close = node('button', '关闭'), source = node('a', '查看原文'), body = node('div');
  nav.append(choice, source, close);
  dialog.append(nav, body);
  const local = tables();
  const items = [];
  function group(title, entries, label) {
    if (!entries.length) return;
    const group = node('optgroup');
    group.label = title;
    for (const entry of entries) {
      group.append(new Option(label(entry), items.length));
      items.push(entry);
    }
    choice.append(group);
  }
  const here = entry => new URL('../../' + entry.href, import.meta.url).pathname === location.pathname;
  const label = ({lab}) => lab.unit + ' · ' + (sql[lab.kind] || lab.question);
  group('本篇实验', catalog.filter(here), label);
  group('本篇表格自测', local, table => '表 ' + (local.indexOf(table)+1) + ' · ' + table.fields.join(' / ').slice(0,65));
  group('其他文章的实验', catalog.filter(entry => !here(entry)), label);
  async function show() {
    const entry = items[choice.selectedIndex], host = node('div');
    body.replaceChildren(host);
    body.scrollTop = 0;
    source.hidden = !entry.lab;
    if (!entry.lab) return practice(host, entry);
    source.href = url('../../' + entry.href);
    source.title = entry.title;
    host.textContent = '加载实验…';
    try {
      const lab = entry.lab;
      const [runtime] = await Promise.all(lab.v === 1 ? [import('./ui.js')] :
        [import('./general.js'), style('general.css')]);
      if (!host.isConnected) return;
      host.dataset.museumLab = JSON.stringify(lab);
      runtime.mount(host, lab);
    } catch (error) {
      host.textContent = '实验加载失败，请打开原文或重新选择。';
      console.error(error);
    }
  }
  choice.onchange = show;
  source.onclick = close.onclick = () => dialog.close();
  dialog.onclose = () => dialog.remove();
  document.querySelector('#content').append(dialog);
  dialog.showModal();
  await show();
}
