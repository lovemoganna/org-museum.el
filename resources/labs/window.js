// A pair of verified article queries. No dependence on the editable code widgets.
import { execute } from './sql.js';

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function button(text, action) {
  const b = el('button', text);
  b.type = 'button';
  b.onclick = action;
  return b;
}
const seconds = time => time.split(':').reduce((n, part) => n * 60 + Number(part), 0);
const clock = n => new Date(n * 1000).toISOString().slice(11,19);
const money = n => n > 0 ? '+' + n : String(n);

function mount(root) {
  const {sql, rows} = JSON.parse(root.dataset.windowPair);
  const events = rows.map(([id,, date, amount]) => ({id, time:date.slice(11), amount}));
  const moving = events.at(-3), end = events.at(-1), original = moving.time;
  const upper = seconds(end.time), start = upper - 3600;
  const box = el('details',null,'window-lab');
  const summary = el('summary','对照实验 · 最近三笔和最近一小时');
  const status = el('span','DuckDB-Wasm · 虚构流水');
  summary.append(status);
  const body = el('div',null,'wf-body');
  const question = el('strong', '把事件 ' + moving.id + ' 移到一小时窗口的起点，哪个总额会变？');
  const label = el('label','事件 ' + moving.id + ' 的时间 ');
  const time = el('input');
  time.type = 'time'; time.step = 1; time.required = true; time.max = end.time; time.value = original;
  label.append(time);
  const presets = el('div', null, 'wf-controls');
  const slider = el('input');
  const floor = Math.max(0, Math.min(start, seconds(events[0].time)) - 600);
  slider.type = 'range'; slider.min = floor; slider.max = upper;
  slider.value = seconds(original);
  slider.setAttribute('aria-label', '移动事件 ' + moving.id);
  const result = el('div');
  const cache = new Map();
  const note = el('div',null,'wf-note');
  note.setAttribute('role','status');
  const target = el('select');
  target.setAttribute('aria-label','观察截至哪笔流水');
  for (const row of events) target.add(new Option('截至事件 ' + row.id, String(row.id)));
  target.value = end.id;
  let active, timer, snapshot;
  function set(n) {
    target.value = end.id;
    time.value = clock(n);
    update();
  }
  presets.append(label, el('span','以 '+end.id+' 为准'));
  if (start > 0) presets.append(button('起点前 1 秒',()=>set(start-1)),button('恰在起点',()=>set(start)));
  presets.append(button('与 ' + events.at(-2).id + ' 同刻',()=>set(seconds(events.at(-2).time))),
    button('重置',()=>set(seconds(original))));
  const ticks = el('div',null,'wf-scale');
  const leftTick = el('span');
  ticks.append(leftTick,el('span',end.time.slice(0,5)));
  const track = el('div',null,'wf-track');
  track.setAttribute('aria-hidden','true');
  function timeline(n) {
    const low = Math.min(floor,n);
    slider.min = low;
    slider.value = n;
    slider.setAttribute('aria-valuetext',clock(n));
    leftTick.textContent = clock(low).slice(0,5);
    const position = t => 100 * (t-low) / (upper-low);
    const edge = target.value===String(moving.id) ? n : seconds(events.find(e=>e.id===+target.value).time);
    const band = el('div',null,'wf-band');
    band.style.left = position(Math.max(low,edge-3600))+'%';
    band.style.right = (100-position(edge))+'%';
    track.replaceChildren(band);
    // Group coincident events. Near the boundary the table carries second precision.
    const groups = [];
    for (const e of events.map(r=>({id:r.id,t:r===moving?n:seconds(r.time)})).sort((a,b)=>a.t-b.t)) {
      const last = groups.at(-1);
      if (last && position(e.t)-position(last.t)<6) last.ids.push(e.id);
      else groups.push({t:e.t,ids:[e.id]});
      const dot = el('i',null,e.id===moving.id?'wf-point wf-move':'wf-point');
      dot.style.left=position(e.t)+'%';
      track.append(dot);
    }
    for (const g of groups) {
      const tag = el('span',g.ids.join(' / '));
      tag.style.left = Math.max(3,Math.min(97,position(g.t)))+'%';
      track.append(tag);
    }
  }
  const cutoff = el('div',null,'wf-cutoff');
  cutoff.append(target, el('span','原文 SQL · 单独修改代码块不会改变本对照'));
  body.append(question,presets,track,slider,ticks,cutoff,note,result);
  box.append(summary,body);
  root.replaceChildren(box);

  function draw() {
    if (!snapshot) return;
    const {ordered, totals, members} = snapshot;
    const id = Number(target.value);
    const [a,b] = totals.get(id);
    const [left,right] = members.get(id);
    const focus = ordered.find(e=>e.id===id);
    result.replaceChildren();
    const table = el('table');
    table.dataset.museumTableCopy='1';
    const header = table.createTHead().insertRow();
    for (const name of ['事件','时间','净变动','最近三笔 · ROWS','一小时 · RANGE'])
      header.append(el('th',name));
    const tbody = table.createTBody();
    for (const row of ordered) {
      const tr = tbody.insertRow();
      if (row.id===moving.id) tr.className='wf-changing';
      tr.append(el('th',String(row.id)),el('td',row.time),el('td',money(row.amount)));
      for (const group of [left,right]) {
        const inside = group.includes(row.id);
        tr.append(el('td',inside ? '计入 '+money(row.amount) : '排除',inside ? 'wf-in' : 'wf-out'));
      }
    }
    const total = table.createTFoot().insertRow();
    const title = el('th','窗口净变动'); title.colSpan=3;
    total.append(title,el('td',String(a)),el('td',String(b)));
    const diff = ordered.filter(e=>left.includes(e.id)!==right.includes(e.id));
    const why = diff.length ? diff.map(e=>'事件 '+e.id+' 仅计入'+(left.includes(e.id)?'最近三笔':'最近一小时')+'（'+money(e.amount)+'）').join('，') : '两种窗口这次包含相同的流水。';
    const t = seconds(focus.time);
    const delta = seconds(ordered.find(e=>e.id===moving.id).time) - (t-3600);
    const edgeHint = delta===0 ? '事件 '+moving.id+' 恰在起点，计入。' :
      Math.abs(delta)<60 ? '事件 '+moving.id+' 比起点'+(delta<0?'早':'晚')+Math.abs(delta)+' 秒。' : '';
    note.textContent = '时间范围 '+(t<3600?'前一日 ':'')+clock(t-3600)+' 至 '+focus.time+'，两端都计入。'+edgeHint+why;
    result.append(table,el('small','按笔数用事件编号打破同刻并列；按时间则纳入同刻全部流水。点击上方选单可改看另一笔。'));
  }

  async function run(signal, value) {
    try {
      const reply = await execute(sql.map(q=>q.trim().replace(/;$/, '')).join(';\n'), {museumDataset:'employees',windowEvent:{id:moving.id,time:value}},null,signal);
      if (signal.aborted) return;
      const ordered = events.map(e=>e.id===moving.id?{...e,time:value}:e)
        .sort((a,b)=>seconds(a.time)-seconds(b.time)||a.id-b.id);
      const totals = new Map(), members = new Map();
      const check = ok => {if (!ok) throw Error('成员与 SQL 结果不一致，请检查样例数据和查询。');};
      check(reply.results?.length===2 && reply.results.every(r=>r.rows.length===ordered.length));
      ordered.forEach((row,i)=>{
        const groups = [ordered.slice(Math.max(0,i-2),i+1),
          ordered.filter(e=>e.time<=row.time && seconds(row.time)-seconds(e.time)<=3600)];
        const values = reply.results.map((r,j)=>{
          const [id,stamp,amount,sum] = r.rows[i];
          const frame = reply.frames[i];
          const actual = frame[j+1].split(',').map(Number).sort((a,b)=>a-b);
          const expected = groups[j].map(e=>e.id).sort((a,b)=>a-b);
          check(frame[0]===id && actual.join()===expected.join());
          check(stamp===rows[0][2].slice(0,10)+'T'+row.time+'.000');
          check(id===row.id && amount===row.amount && sum===groups[j].reduce((n,e)=>n+e.amount,0));
          return sum;
        });
        totals.set(row.id,values);
        members.set(row.id,groups.map(g=>g.map(e=>e.id)));
      });
      snapshot = {ordered,totals,members};
      if (cache.size >= 12) cache.delete(cache.keys().next().value);
      cache.set(value,snapshot);
      status.textContent = 'DuckDB-Wasm 实算 · 虚构流水';
      draw();
    } catch (error) {
      if (!signal.aborted) {
        status.textContent='未完成';
        note.textContent = error.message;
        result.replaceChildren(button('重试',()=>update()));
      }
    }
  }
  function update(delay=0) {
    active?.abort();
    clearTimeout(timer);
    result.replaceChildren();
    snapshot = null;
    if (!time.validity.valid || !time.value) {
      track.replaceChildren();
      status.textContent = '等待有效时间';
      note.textContent = '请填写当天 00:00:00 到 '+end.time+' 之间的时间。';
      return;
    }
    const n = seconds(time.value);
    timeline(n);
    if (cache.has(clock(n))) {
      snapshot = cache.get(clock(n));
      status.textContent = 'DuckDB-Wasm · 本次实算缓存 · 虚构流水';
      draw();
      return;
    }
    status.textContent = '正在运行两条 SQL…';
    note.textContent = '按原文查询重新计算，首次使用需加载 DuckDB-Wasm。';
    active = new AbortController();
    timer = setTimeout(()=>run(active.signal,clock(n)),delay);
  }
  target.onchange=()=>{if (time.validity.valid) timeline(seconds(time.value)); draw();};
  slider.oninput=()=>{time.value=clock(+slider.value); update(260);};
  time.oninput=()=>update(260);
  box.ontoggle=()=>{
    if (box.open && !snapshot) update();
    if (!box.open) {clearTimeout(timer); active?.abort();}
  };
}
document.querySelectorAll('[data-window-pair]').forEach(mount);
