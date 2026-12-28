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

function tableEntry(table, index) {
  const cells = row => Array.from(row.cells, cell => cell.textContent.trim());
  const fields = cells(table.tHead.rows[0]);
  const rows = Array.from(table.tBodies).flatMap(body => Array.from(body.rows, cells))
    .filter(row => row.length === fields.length && row.filter(Boolean).length >= 2);
  const title = table.caption?.textContent.trim() || fields.join(' / ');
  return {table, fields, rows, title: '表 ' + (index + 1) + ' · ' + title.slice(0, 80)};
}

// Questions come from the author's own headings. Reveal an excerpt, never infer a grade.
function recallCards() {
  const cards = [];
  for (const h of document.querySelectorAll('.article-container :is(h2,h3,h4,h5,h6)[id]')) {
    const title = h.textContent.trim();
    if (!/(如何|为什么|怎么|何时|怎样|什么|哪些|是否|[?？]$)/.test(title) || title.length > 120) continue;
    const p = h.nextElementSibling?.querySelector(':scope > p');
    if (!p || p.closest('[data-museum-lab]')) continue;
    const text = p.innerText.trim();
    if (text.length >= 16 && text.length <= 800) cards.push({title, text, id:h.id});
  }
  return cards;
}

function practice(host, entry) {
  const {fields, rows, cards} = entry;
  const column = node('select'), prompt = node('dl'), answer = node('textarea');
  const reveal = node('button', '核对原文'), next = node('button', cards ? '下一节' : '下一行');
  const reference = node('div'), count = node('span'), review = node('button', '稍后再练');
  const repeat = node('button', '重练标记项'), restart = node('button', '从头开始');
  const marked = new Set();
  const drafts = new Map();
  let queue, position;
  const key = () => column.selectedIndex + '/' + queue[position];
  reference.setAttribute('role', 'status');
  answer.placeholder = '写下你的判断，再对照原文';
  answer.setAttribute('aria-label', '我的判断');
  answer.oninput = () => drafts.set(key(), answer.value);
  function draw() {
    const index = queue[position], target = column.selectedIndex;
    prompt.replaceChildren();
    if (cards) prompt.append(node('dt', cards[index].title));
    else rows[index].forEach((value, i) => {
      if (i !== target) prompt.append(node('dt', fields[i] || '第 ' + (i+1) + ' 列'), node('dd', value || '（空）'));
    });
    count.textContent = '　' + (position + 1) + ' / ' + queue.length;
    reference.replaceChildren();
    answer.value = drafts.get(key()) || '';
    next.disabled = position + 1 === queue.length;
    review.hidden = true;
    reveal.disabled = false;
    reveal.onclick = () => {
      if (cards) {
        const link = node('a', '回到该节');
        link.href = '#' + cards[index].id;
        link.onclick = () => host.closest('dialog').close();
        reference.append(node('strong', '本节摘录'), node('p', cards[index].text), link);
      } else {
        reference.append(node('strong', column.selectedOptions[0].text + '　'), rows[index][target] || '（空）');
      }
      reveal.disabled = true;
      review.hidden = false;
      review.textContent = marked.has(index) ? '已掌握' : '稍后再练';
    };
  }
  function update() {
    repeat.hidden = !marked.size;
    repeat.textContent = '重练标记项（' + marked.size + '）';
  }
  function start() {
    marked.clear();
    drafts.clear();
    position = 0;
    queue = (cards || rows).map((_,i) => i);
    update();
    draw();
  }
  review.onclick = () => {
    const id = queue[position];
    if (marked.has(id)) marked.delete(id); else marked.add(id);
    review.textContent = marked.has(id) ? '已掌握' : '稍后再练';
    update();
  };
  next.onclick = () => { position++; draw(); };
  repeat.onclick = () => { queue = [...marked]; position = 0; drafts.clear(); draw(); };
  restart.onclick = start;
  host.className = 'practice-table';
  if (!cards) {
    column.setAttribute('aria-label', '隐藏列');
    fields.forEach((field, i) => column.add(new Option(field || '第 ' + (i+1) + ' 列', i)));
    column.selectedIndex = fields.length - 1;
    column.onchange = start;
    host.append('隐藏列　', column);
  }
  host.append(count, prompt, answer, reveal, next, restart, reference, review, repeat);
  start();
}

const types = {rank:'窗口排名',join:'连接与金额',mean:'同币种均值',variable:'变量实验',
  process:'过程推演',decision:'判断练习',relation:'关系探索',shared:'共享设备',balance:'余额核对',average:'均值实验'};
const sessions = new Map();
let catalog;
export async function open(tables, selected) {
  await style('library.css');
  const dialog = node('dialog'), nav = node('div'), choice = node('select');
  dialog.className = 'museum-practice';
  dialog.setAttribute('aria-label', '正文实验室');
  choice.setAttribute('aria-label', '选择实验');
  const close = node('button', '关闭'), source = node('a', '查看原文'), body = node('div');
  const search = node('input'), status = node('span'), tools = node('div');
  search.type = 'search';
  search.placeholder = '搜索文章、知识点或实验类型';
  search.setAttribute('aria-label', '搜索实验');
  tools.className = 'practice-search';
  status.setAttribute('aria-live', 'polite');
  tools.append(search, status);
  nav.append(choice, source, close);
  dialog.append(nav, tools, body);
  const cards = recallCards();
  const local = tables.map(tableEntry);
  if (cards.length) local.push({cards, title:'按小节回忆 · ' + cards.length + ' 个问题'});
  const here = entry => new URL('../../' + entry.href, import.meta.url).pathname === location.pathname;
  const label = entry => {
    if (!entry.lab) return entry.title;
    const {kind,unit,question} = entry.lab;
    const name = /^(section-|ddb-|prompt-)/.test(unit) ? entry.title.slice(0, 28) : unit;
    return name + ' · ' + (question || types[kind]);
  };
  let items = [], active;
  function pause() {
    body.firstElementChild?.dispatchEvent(new Event('practice-pause'));
  }
  function list() {
    const words = search.value.trim().toLowerCase().split(/\s+/);
    choice.replaceChildren();
    items = [];
    function group(title, entries) {
      const group = node('optgroup');
      group.label = title;
      for (const entry of entries) {
        const full = [entry.title,label(entry),entry.lab?.unit,types[entry.lab?.kind]].join(' ').toLowerCase();
        if (!words.every(word => full.includes(word))) continue;
        group.append(new Option(label(entry), items.length));
        items.push(entry);
      }
      if (group.childNodes.length) choice.append(group);
    }
    group('本篇实验', (catalog || []).filter(here));
    group('本篇自测', local);
    group('其他文章的实验', (catalog || []).filter(entry => !here(entry)));
    status.textContent = items.length ? items.length + ' 项' : '没有匹配项';
    choice.disabled = !items.length;
    if (items.includes(active)) choice.selectedIndex = items.indexOf(active);
    else if (active) choice.selectedIndex = -1;
  }
  async function show() {
    const entry = items[choice.selectedIndex];
    if (!entry) return;
    active = entry;
    source.hidden = !entry.lab;
    if (entry.lab) {
      source.href = url('../../' + entry.href);
      source.title = entry.title;
    }
    const key = entry.href || entry.table || 'recall';
    const host = sessions.get(key) || node('div');
    pause();
    body.replaceChildren(host);
    body.scrollTop = 0;
    if (sessions.has(key)) return;
    if (!entry.lab) {
      practice(host, entry);
      sessions.set(key, host);
      return;
    }
    host.textContent = '加载实验…';
    try {
      const lab = entry.lab;
      const [runtime] = await Promise.all([lab.v === 1 ? import('./ui.js') : import('./general.js'),
        style('labs.css'), lab.v === 2 && style('general.css')]);
      if (!host.isConnected) return;
      host.dataset.museumLab = JSON.stringify(lab);
      runtime.mount(host, lab);
      sessions.set(key, host);
    } catch (error) {
      host.textContent = '实验加载失败，请打开原文或重新选择。';
      console.error(error);
    }
  }
  choice.onchange = show;
  dialog.addEventListener('keydown', event => {
    if (event.key !== 'Escape' || event.isComposing) return;
    event.preventDefault();
    event.stopPropagation();
    dialog.close();
  });
  search.oninput = list;
  search.onkeydown = e => {
    if (e.key === 'Enter' && !e.isComposing && items.length) {
      e.preventDefault();
      choice.selectedIndex = 0;
      show();
    }
  };
  source.onclick = close.onclick = () => dialog.close();
  dialog.onclose = () => { pause(); dialog.remove(); };
  document.querySelector('#content').append(dialog);
  dialog.showModal();
  list();
  if (selected) choice.selectedIndex = local.findIndex(x => x.table === selected) + (catalog || []).filter(here).length;
  if (selected || catalog) await show();
  else {
    choice.disabled = true;
    source.hidden = true;
    search.disabled = true;
  }
  if (!catalog) {
    status.textContent = '加载目录…';
    try {
      const response = await fetch(url('catalog.json'));
      if (!response.ok) throw new Error(response.statusText);
      catalog = await response.json();
      if (!dialog.open) return;
      search.disabled = false;
      list();
      if (!active) await show();
    } catch (error) {
      console.error(error);
      search.disabled = false;
      list();
      status.textContent = '实验目录暂不可用';
      if (!active) await show();
    }
  }
}
