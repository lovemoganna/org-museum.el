// Only the trusted publisher supplies nodes. No textual evaluation.
export function evaluate(node, trace = new Map()) {
  const xs = node.children?.map(child => evaluate(child, trace))
  let result
  switch (node.op) {
    case 'AND': result = xs.includes(false) ? false : xs.includes(null) ? null : true; break
    case 'OR': result = xs.includes(true) ? true : xs.includes(null) ? null : false; break
    case 'NOT': result = xs[0] === null ? null : !xs[0]; break
    case '=': case '>': case '<=': case '>=':
      result = node.value === null || (node.requires && trace.get(node.requires) !== true) ? null :
        node.op === '=' ? node.value === node.target : node.op === '<=' ? node.value <= node.target :
        node.op === '>' ? node.value > node.target : node.value >= node.target
      break
    default: throw Error('未登记运算符')
  }
  trace.set(node.id, result)
  return result
}

// One projection per node, in tree order. Only numeric/Boolean literals and
// fixed aliases enter SQL. Names, descriptions and Org text never enter it.
function nodes(root) {
  return [root, ...(root.children || []).flatMap(nodes)]
}
const aliases = ['a', 'b', 'x', 'y']
function literal(value, kind) {
  if (value === null) return 'NULL'
  if (kind === 'bool' && typeof value === 'boolean') return value ? 'TRUE' : 'FALSE'
  if (kind === 'int' && Number.isSafeInteger(value) && value >= 0 && value <= 800000) return String(value)
  throw Error('特征值超出已登记范围')
}

export function ruleQuery(root, samples) {
  const all = nodes(root)
  const leaves = all.filter(n => !n.children)
  if (leaves.length > aliases.length || !samples.length || samples.length > 20) throw Error('超出核验规模')
  const byId = new Map(leaves.map((n,i) => [n.id, i]))
  function expression(n) {
    if (n.op === 'NOT') return '(NOT ' + expression(n.children[0]) + ')'
    if (n.op === 'AND' || n.op === 'OR') return '(' + n.children.map(expression).join(' ' + n.op + ' ') + ')'
    if (!['=', '>=', '>', '<='].includes(n.op)) throw Error('不支持的比较')
    const expr = '(' + aliases[byId.get(n.id)] + ' ' + n.op + ' ' + literal(n.target,n.kind) + ')'
    if (!n.requires) return expr
    const guard = leaves[byId.get(n.requires)]
    if (!guard || guard.requires) throw Error('缺少前置条件')
    return '(CASE WHEN ' + expression(guard) + ' THEN ' + expr + ' ELSE NULL END)'
  }
  const rows = samples.map((row,i) => '(' + [i+1,...leaves.map(n => literal(row[n.id], n.kind))].join(', ') + ')')
  return 'SELECT id,\n  ' + all.map(expression).join(',\n  ') +
    '\nFROM (VALUES\n  ' + rows.join(',\n  ') + '\n) AS t(id, ' + aliases.slice(0,leaves.length).join(', ') + ')\nORDER BY id;'
}

// Keep every sibling neutral along a leaf's path. A single global baseline
// can mask a changed leaf (e.g. a true sibling in a nested OR).
function limitFor(n, maximum) {
  return n.id === 'count' ? 16 : maximum
}
function contrastCases(root, leaves) {
  const rows = []
  function assign(n, truth, facts) {
    if (n.children) {
      for (const c of n.children) assign(c, n.op === 'NOT' ? !truth : truth, facts)
    } else if (n.kind === 'bool') facts[n.id] = truth ? n.target : !n.target
    else {
      const delta = n.op === '>' ? Number(truth) : (n.op === '<=' ? 1 : -1) * Number(!truth)
      facts[n.id] = Math.max(0, Math.min(limitFor(n,root.maximum), n.target + delta))
    }
  }
  function visit(n, facts) {
    if (n.children) {
      for (const child of n.children) {
        const context = {...facts}
        for (const other of n.children) if (other !== child) assign(other, n.op === 'AND', context)
        visit(child, context)
      }
      return
    }
    const variants = n.kind === 'bool' ? [true,false,null] : [n.target-1,n.target,n.target+1,null]
    for (const value of variants) {
      if (value !== null && n.kind === 'int' && (value < 0 || value > limitFor(n,root.maximum))) continue
      const values = {...facts, [n.id]:value}
      for (const leaf of leaves) if (leaf.requires && values[leaf.requires] !== true) values[leaf.id] = null
      rows.push({label:n.name + ' → ' + display(value), values})
    }
  }
  visit(root,{})
  return rows
}

export function ruleCases(root) {
  const leaves = nodes(root).filter(n => !n.children)
  const facts = f => Object.fromEntries(leaves.map(n => [n.id, f(n)]))
  const rows = [{label:'当前输入', values:facts(n => n.value)}]
  if (root.generic) return rows.concat(contrastCases(root,leaves))
  const base = facts(n => n.op === '>' ? Math.min(30, n.target + 1) : n.target)
  rows.push({label:'对照组 · 阈值附近', values:base})
  for (const n of leaves) {
    const variants = n.kind === 'bool' ? [!n.target, null] : [n.target-1,n.target,n.target+1,null]
    for (const value of variants) {
      if (value === base[n.id] || (value !== null && (value < 0 ||
          (n.id === 'days' && value > 30) || (n.id === 'count' && value > 16)))) continue
      const values = {...base, [n.id]:value}
      for (const child of leaves) if (child.requires === n.id) values[child.id] = null
      rows.push({label:n.name + ' → ' + display(value), values})
    }
  }
  for (const branch of nodes(root).filter(n => n.op === 'OR')) {
    if (!branch.children.every(n => n.kind === 'bool')) continue
    const values = {...base}
    for (const n of branch.children) values[n.id] = !n.target
    rows.push({label:'或条件全部不满足', values})
    rows.push({label:'或条件一项缺失，其余不满足', values:{...values, [branch.children[0].id]:null}})
  }
  return rows
}

function el(tag, text, cls) {
  const item = document.createElement(tag)
  if (text !== undefined) item.textContent = text
  if (cls) item.className = cls
  return item
}

const state = x => x === null ? '未知' : x ? '真' : '假'
const display = x => typeof x === 'number' ? x.toLocaleString('en-US') : state(x)
// Tokenize only the generated subset. Keep the source as copyable plain text.
function highlight(code, source) {
  if (code.dataset.ready && code.textContent === source) return
  const tokens = /(@(?:start|end)wbs|!include|style-ink-and-signal\.puml|\b(?:AND|NOT|OR|SELECT|CASE|WHEN|THEN|ELSE|END|FROM|VALUES|AS|ORDER|BY|NULL|TRUE|FALSE|IS|WITH|LEFT|JOIN|ON|WHERE|GROUP|SUM|COUNT|MAX|MIN|FILTER|COALESCE)\b|\b(?:true|false)\b|\d+|[<>]=?|=|[()]|\*+)/gu
  const fragment = document.createDocumentFragment()
  source.split(tokens).forEach((word, i) => {
    if (i % 2 === 0) fragment.append(word)
    else {
      const kind = word.endsWith('.puml') ? 'string' : /^\d|^(true|false)$/.test(word) ? 'number' :
        /^[*@!]/.test(word) ? 'meta' : /^[()]/.test(word) ? 'punctuation' : 'keyword'
      fragment.append(el('span', word, 'hljs-' + kind))
    }
  })
  code.replaceChildren(fragment)
  code.dataset.ready = '1'
}

function copyControl(code) {
  const copy = el('button', '复制', 'rl-copy')
  copy.type = 'button'
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(code.textContent)
      copy.textContent = '已复制'
    } catch {
      window.getSelection().selectAllChildren(code)
      copy.textContent = '请手动复制'
    }
    setTimeout(() => { copy.textContent = '复制' }, 1800)
  }
  code.closest('details').append(copy)
}

// Only events visible at the selected end-of-day may contribute to either atom.
export function snapshot(events, day, policy) {
  const visible = events.filter(([date, state]) =>
    date <= day && (state !== '假设重开' || policy !== '原始记录'))
  const [date, state] = visible.at(-1)
  const pending = state !== '结案'
  let start = events[0][0]
  if (state === '假设重开' && policy !== '从首次开启算') {
    start = policy === '从重开算' ? date : null
  }
  return {pending, days:pending && start !== null ? day - start : null, state, date, start}
}

function caseControls(controls, timeline, draw) {
  const select = (name, values) => {
    const label = el('label', name, 'rl-line')
    const input = el('select')
    for (const v of values) input.add(new Option(v, v))
    label.append(input)
    controls.append(label)
    input.onchange = () => draw(name + ' → ' + input.value)
    return input
  }
  const chosen = select('查看案件', Object.keys(timeline.cases))
  const day = el('input')
  day.type = 'range'
  day.min = 1
  day.max = 31
  day.value = timeline.observe
  day.setAttribute('aria-label', '十二月观察日')
  const label = el('div', '观察日', 'rl-line')
  const calendar = el('b')
  label.append(calendar)
  controls.append(label, day)
  day.oninput = () => {
    calendar.textContent = '12 月 ' + day.value + ' 日'
    draw('观察日 → ' + calendar.textContent)
  }
  const policy = select('重开情境', ['原始记录', '起点未定', '从重开算', '从首次开启算'])
  // The opening date is fixed at Dec 1 by the Org registry. Validate the
  // whole chain before changing the events consumed by either evaluator.
  for (const [key, events] of Object.entries(timeline.cases)) {
    const fields = events.slice(1).map(([date,state]) => {
      const row = el('label', key + ' · ' + state + '日（12 月）', 'rl-line')
      const field = el('input', undefined, 'rl-event-day')
      field.type = 'text'
      field.inputMode = 'numeric'
      field.size = 4
      field.value = date
      field.dataset.problem = key + ' 的日期须为 1–31 日，且开启日早于结案日，结案日早于重开日。'
      field.oninput = () => {
        const days = [events[0][0], ...fields.map(f => /^\d{1,2}$/.test(f.value) ? Number(f.value) : NaN)]
        let valid = true
        fields.forEach((f,i) => {
          if (days[i+1] > days[i] && days[i+1] <= 31) f.removeAttribute('aria-invalid')
          else { f.setAttribute('aria-invalid','true'); valid = false }
        })
        if (valid) fields.forEach((f,i) => { events[i+1][0] = days[i+1] })
        draw(key + ' ' + state + '日 → ' + field.value)
      }
      row.append(field)
      controls.append(row)
      return field
    })
  }
  const summary = el('div', undefined, 'rl-history')
  controls.append(summary)
  return (root, threshold) => {
    timeline.selected = chosen.selectedIndex
    timeline.raw = {cases:timeline.cases, day:day.valueAsNumber, policy:policy.value}
    calendar.textContent = '12 月 ' + day.value + ' 日'
    summary.replaceChildren()
    let focus
    for (const [key, events] of Object.entries(timeline.cases)) {
      const snap = snapshot(events, day.valueAsNumber, policy.value)
      root.children[0].value = snap.pending
      threshold.value = snap.days
      const hit = evaluate(root)
      const row = el('div', undefined, 'rl-line')
      const detail = !snap.pending ? '已结案' : snap.days === null ? '起点未定' :
        '从 ' + snap.start + ' 日算 · ' + snap.days + ' 天'
      row.append(el('span', key + ' · ' + detail),
        el('b', !snap.pending ? '排除' : hit === null ? '未知' : hit ? '超时' : '未超时'))
      row.dataset.case = key
      if (key === chosen.value) {
        row.setAttribute('aria-current', 'true')
        focus = snap
      }
      summary.append(row)
    }
    root.children[0].value = focus.pending
    threshold.value = focus.days
    return chosen.value + ' · 最近状态为 12 月 ' + focus.date + ' 日' + focus.state +
      (!focus.pending ? '，已排除。' : focus.days === null ? '，请指定重开计时口径。' :
        '，已过 ' + focus.days + ' 天。')
  }
}

const clockLabel = t => [Math.floor(t/60),t%60].map(x => String(x).padStart(2,'0')).join(':')

export function windowFacts(rows, start, end) {
  let amount = 0, count = 0
  for (const [time, value] of rows) {
    if (time < start || time >= end) continue
    if (value === null) return {amount:null, count:null}
    if (value > 0) { amount += value; count++ }
  }
  return {amount, count}
}

function flowControls(controls, data, draw) {
  const range = el('div', undefined, 'rl-line')
  const origin = el('input')
  origin.type = 'time'
  origin.required = true
  origin.setAttribute('aria-label','窗口起点')
  const play = el('button', '播放')
  play.type = 'button'
  let timer = null, session
  function pause() {
    clearInterval(timer)
    timer = null
    session?.abort()
    session = null
    play.textContent = '播放'
  }
  function move(delta) {
    if (data.start + delta < 0 || data.end + delta > 1440) return pause()
    data.start += delta
    data.end += delta
    draw('平移窗口 ' + (delta > 0 ? '+1' : '−1') + ' 分钟')
  }
  play.onclick = () => {
    if (timer !== null) return pause()
    play.textContent = '暂停'
    // Freeze the window before starting a verification or resetting the lab.
    session = new AbortController()
    controls.closest('.rule-lab').addEventListener('click', event => {
      if (event.target !== play) pause()
    }, {capture:true,signal:session.signal})
    timer = setInterval(() => {
      if (!controls.isConnected || document.hidden) return pause()
      move(1)
    }, 1000)
  }
  controls.addEventListener('input', pause, true)
  origin.oninput = () => {
    if (!origin.validity.valid) {
      origin.dataset.problem = '请填写完整的窗口起点，最晚为 ' + origin.max + '，窗口不能跨日。'
      origin.setAttribute('aria-invalid','true')
    } else {
      origin.removeAttribute('aria-invalid')
      const width = data.end - data.start
      data.start = origin.valueAsNumber / 60000
      data.end = data.start + width
    }
    draw('窗口起点 → ' + origin.value)
  }
  const shift = (label, delta) => {
    const button = el('button', label)
    button.type = 'button'
    button.onclick = () => {
      pause()
      move(delta)
    }
    return button
  }
  const previous = shift('前移 1 分钟', -1)
  const next = shift('后移 1 分钟', 1)
  const interval = el('b')
  range.append(previous, interval, next)
  const width = el('input')
  width.type = 'range'
  width.setAttribute('aria-label','窗口长度（分钟）')
  width.min = 1
  const size = el('label', undefined, 'rl-line')
  width.oninput = () => {
    data.end = data.start + width.valueAsNumber
    draw('窗口长度 → ' + width.value + ' 分钟')
  }
  const playback = el('div', undefined, 'rl-line rl-playback')
  const startLabel = el('label','起点 ')
  startLabel.append(origin)
  playback.append(startLabel, el('small','每秒推进 1 分钟'), play)
  controls.append(range, playback, size, width)
  const items = data.rows.map(([time, value], index) => {
    const row = el('div', undefined, 'rl-line rl-transaction')
    const at = el('input')
    at.type = 'time'
    at.required = true
    at.value = clockLabel(time)
    const name = '第 ' + (index+1) + ' 笔'
    at.setAttribute('aria-label',name + '交易时刻')
    at.dataset.problem = name + '交易时刻须为当日 00:00 到 23:59 之间的完整分钟。'
    at.oninput = () => {
      if (at.validity.valid) {
        at.removeAttribute('aria-invalid')
        data.rows[index][0] = at.valueAsNumber / 60000
      } else at.setAttribute('aria-invalid','true')
      draw(name + '时刻 → ' + at.value)
    }
    const input = el('input')
    input.type = 'number'
    input.min = -50000
    input.max = 50000
    input.value = value
    input.setAttribute('aria-label',name + '金额 · USDT')
    const status = el('small')
    row.append(at, input, status)
    controls.append(row)
    input.oninput = () => {
      if (input.validity.valid) input.removeAttribute('aria-invalid')
      else input.setAttribute('aria-invalid','true')
      data.rows[index][1] = input.value === '' ? null : input.valueAsNumber
      draw(at.value + ' 金额 → ' + (input.value || '未知'))
    }
    return status
  })
  controls.append(el('small','仅正数计入。清空金额表示未知，负数表示流出。'))
  return (root, invalid) => {
    const {start, end} = data
    if (invalid || end === 1440) pause()
    play.disabled = !!invalid || end === 1440
    origin.max = clockLabel(1440 - (end - start))
    const badStart = origin.hasAttribute('aria-invalid')
    if (!badStart) origin.value = clockLabel(start)
    previous.disabled = badStart || start === 0
    next.disabled = badStart || end === 1440
    width.disabled = badStart
    interval.textContent = '[' + clockLabel(start) + ', ' + clockLabel(end) + ')'
    width.max = Math.min(1440-start, Math.max(120,end-start))
    width.value = end-start
    size.textContent = '窗口长度 · ' + width.value + ' 分钟'
    const {amount:sum, count} = windowFacts(data.rows, start, end)
    data.rows.forEach(([time, value], i) => {
      const state = items[i]
      if (invalid) state.textContent = '待校验'
      else if (time < start) state.textContent = '起点前'
      else if (time >= end) state.textContent = time === end ? '终点排除' : '终点后'
      else if (value === null) state.textContent = '未知'
      else if (value <= 0) state.textContent = '非流入'
      else state.textContent = '计入'
    })
    root.children[0].value = sum
    root.children[1].value = count
    return sum === null ? '窗口内有缺失金额，完整合计与笔数未知。' :
      '共 ' + count + ' 笔流入，合计 ' + display(sum) + ' USDT。'
  }
}

// A withdrawal does not consume the deposit. All co-latest candidates are shown.
export function nearestDeposit(deposits, withdrawal) {
  const candidates = deposits.filter(d =>
    d.account === withdrawal.account && d.currency === withdrawal.currency)
  if (withdrawal.time === null) {
    return {matched:null, minutes:null, ids:[]}
  }
  const prior = candidates.filter(d => d.time !== null && d.time < withdrawal.time)
  if (candidates.some(d => d.time === null)) {
    return {matched:prior.length ? true : null, minutes:null, ids:[]}
  }
  if (!prior.length) return {matched:false, minutes:null, ids:[]}
  const last = Math.max(...prior.map(d => d.time))
  return {matched:true, minutes:withdrawal.time - last,
    ids:prior.filter(d => d.time === last).map(d => d.id)}
}

function sequenceControls(controls, data, draw) {
  const {account, currency} = data
  const select = (name, values) => {
    const label = el('label', name, 'rl-line')
    const input = el('select')
    input.setAttribute('aria-label', name)
    values.forEach(value => input.add(new Option(value,value)))
    input.onchange = () => draw(name + ' → ' + input.value)
    label.append(input)
    controls.append(label)
    return input
  }
  const field = (name, time) => {
    const label = el('label', name, 'rl-line')
    const input = el('input')
    input.type = 'time'
    input.value = clockLabel(time)
    input.oninput = () => draw(name + ' → ' + (input.value || '未知'))
    label.append(input)
    controls.append(label)
    return input
  }
  controls.append(el('small', '账户 ' + account + ' · ' + currency + ' · 清空时刻表示未知'))
  const first = field('D1 充值', data.deposit)
  const withdrawals = data.withdrawals.map((time,i) => field('W' + (i+1) + ' 提现', time))
  const scenario = select('追加充值 D2', ['不追加','同账户同币种','其他账户','其他币种'])
  const extra = field('D2 充值', data.withdrawals[0])
  const chosen = select('查看判断', ['W1','W2'])
  const summary = el('div', undefined, 'rl-history')
  controls.append(summary)
  const minute = input => input.value ? input.valueAsNumber / 60000 : null
  return (root, threshold, invalid) => {
    extra.disabled = scenario.selectedIndex === 0
    summary.hidden = !!invalid
    if (invalid) return
    const deposits = [{id:'D1',account,currency,time:minute(first)}]
    if (!extra.disabled) deposits.push({id:'D2',time:minute(extra),
      account:scenario.selectedIndex === 2 ? null : account,
      currency:scenario.selectedIndex === 3 ? null : currency})
    data.selected = chosen.selectedIndex
    data.raw = {deposits, withdrawals:withdrawals.map(input => ({time:minute(input), account, currency}))}
    summary.replaceChildren()
    let focus, explanation
    data.raw.withdrawals.forEach((withdrawal,i) => {
      const {time} = withdrawal
      const match = nearestDeposit(deposits, withdrawal)
      root.children[0].value = match.matched
      threshold.value = match.minutes
      const hit = evaluate(root)
      const row = el('div', undefined, 'rl-line')
      const id = 'W' + (i+1)
      row.dataset.withdrawal = id
      const value = match.matched === null ? '时刻缺失' : !match.matched ? '无前序充值' :
        match.minutes === null ? '存在前序充值，最近一笔待定' :
        match.ids.join('、') + ' · ' + match.minutes + ' 分钟'
      row.append(el('span', id + ' ← ' + value), el('b', hit === null ? '未知' : hit ? '命中' : '未命中'))
      if (chosen.value === id) {
        row.setAttribute('aria-current','true')
        focus = match
        const notes = deposits.map(d => {
          if (d.account !== account) return d.id + ' 账户不同'
          if (d.currency !== currency) return d.id + ' 币种不同'
          if (d.time === null || time === null) return d.id + ' 无法确定先后'
          if (d.time === time) return d.id + ' 同刻排除'
          if (d.time > time) return d.id + ' 晚于提现'
          if (match.minutes === null) return d.id + ' 在提现前，最近一笔待定'
          if (!match.ids.includes(d.id)) return d.id + ' 更早，未选中'
          return d.id + (match.ids.length > 1 ? ' 并列最近' : ' 最近') + '，相隔 ' + match.minutes + ' 分钟'
        })
        explanation = id + ' · ' + notes.join('。') + '。'
      }
      summary.append(row)
    })
    root.children[0].value = focus.matched
    threshold.value = focus.minutes
    return explanation
  }
}

// Compare independently aggregated SQL facts before checking the predicate tree.
function featurePlan(flow, sequence, timeline) {
  if (flow) {
    const {amount,count} = windowFacts(flow.rows,flow.start,flow.end)
    return {key:'m07',data:flow,names:['流入 USDT','笔数'], labels:['当前窗口'], rows:[[amount,count]]}
  }
  if (sequence) {
    const data = sequence.raw
    const rows = data.withdrawals.map(w => {
      const {matched,minutes} = nearestDeposit(data.deposits,w)
      return [matched,minutes]
    })
    return {key:'m08',data,names:['存在前序充值','间隔分钟'], labels:rows.map((_,i) => 'W'+(i+1)),rows}
  }
  if (timeline) {
    const data = timeline.raw
    const rows = Object.values(data.cases).map(events => {
      const {pending,days} = snapshot(events,data.day,data.policy)
      return [pending,days]
    })
    return {key:'m11',data,names:['未结','已过天数'],labels:Object.keys(data.cases),rows}
  }
}

async function verifyFeatures(plan, module, job, output) {
  const {featureQuery} = await import('./feature-sql.js')
  if (job.signal.aborted) return
  const sql = featureQuery(plan.key,plan.data)
  const block = el('details',undefined,'rl-code')
  const pre = el('pre')
  const code = el('code',undefined,'language-sql')
  highlight(code,sql)
  pre.append(code)
  block.append(el('summary','从原始记录计算特征 · SQL'),pre)
  copyControl(code)
  const table = el('table')
  const header = table.createTHead().insertRow()
  for (const h of ['对象','特征','页面计算','DuckDB','核对']) header.append(el('th',h))
  output.append(table,block)
  const result = await module.execute(sql,null,undefined,job.signal)
  if (job.signal.aborted) return
  const body = table.createTBody()
  let ok = result.rows.length === plan.rows.length
  plan.rows.forEach((expected,i) => {
    const actual = result.rows[i] || []
    if (actual.length !== expected.length) ok = false
    expected.forEach((value,j) => {
      const equal = value === actual[j]
      if (!equal) ok = false
      const tr = body.insertRow()
      for (const item of [plan.labels[i],plan.names[j],display(value),
                          actual[j] === undefined ? '缺列' : display(actual[j]),equal?'一致':'不同']) {
        tr.insertCell().textContent = item
      }
    })
  })
  if (!ok) throw Error('原始记录重算与页面特征不一致，已停止规则核验。')
}

function simulationView(flow, root, outcomes) {
  const box = el('details',undefined,'rl-simulation')
  box.append(el('summary','比较组合策略与调查工时 · 模拟回测'))
  const content = el('div','正在准备模拟样本…')
  box.append(content)
  let render, loading
  async function refresh() {
    if (!box.open || box.hidden) return
    if (render) return render()
    if (loading) return
    loading = true
    try {
      const {mountSimulation} = await import('./simulation.js')
      content.replaceChildren()
      render = mountSimulation(content,flow,root,outcomes,el)
      if (box.open && !box.hidden) render()
    } catch {
      content.textContent = '模拟回测未加载，请关闭后重试。'
    } finally { loading = false }
  }
  box.ontoggle = refresh
  return {box,refresh}
}

function proofView(root, flow, sequence, timeline) {
  const box = el('details', undefined, 'rl-proof')
  const summary = el('summary', '用 DuckDB 验证判断与反例')
  const note = el('p', '教学模拟 · 展开每行查看输入和节点判断。反例独立改变特征，只核对逻辑，不重算原始事件，也不代表真实交易。')
  const features = el('div',undefined,'rl-features')
  if (flow || sequence || timeline) note.textContent = '教学模拟 · 先从当前原始记录重算特征，再核对规则树。下方边界反例单独改变特征，不代表实际业务表现。'
  const run = el('button','运行核验')
  run.type = 'button'
  const status = el('span')
  status.setAttribute('aria-live','polite')
  const bar = el('div',undefined,'rl-line')
  bar.append(status, run)
  const table = el('table')
  const details = el('details',undefined,'rl-code')
  const code = el('code',undefined,'language-sql')
  const pre = el('pre')
  const legend = el('small')
  pre.append(code)
  details.append(el('summary','核验查询 · DuckDB SQL'),legend,pre)
  copyControl(code)
  box.append(summary,note,bar,features)
  let controller, query, checks
  function clear() {
    controller?.abort()
    controller = null
    run.textContent = '运行核验'
    status.textContent = ''
    table.replaceChildren()
    features.replaceChildren()
    details.remove()
  }
  function refresh() {
    clear()
    if (!box.open) return
    const all = nodes(root)
    const leaves = all.filter(n => !n.children)
    const samples = ruleCases(root)
    query = ruleQuery(root, samples.map(s => s.values))
    legend.textContent = leaves.map((n,i) => aliases[i] + ' = ' + n.name).join(' · ') +
      '。输出顺序：编号、最终判断，再按规则树从上到下列出子节点。'
    highlight(code,query)
    box.append(details)
    if (!table.isConnected) details.before(table)
    const header = table.createTHead().insertRow()
    for (const label of ['模拟输入','规则树','DuckDB','节点核对']) header.append(el('th', label))
    const body = table.createTBody()
    checks = samples.map(({label,values},i) => {
      const copy = structuredClone(root)
      const list = nodes(copy)
      for (const n of list) if (!n.children) n.value = values[n.id]
      const trace = new Map()
      const line = body.insertRow()
      const description = el('details')
      description.append(el('summary',(i+1) + ' · ' + label))
      const facts = leaves.map(n => n.name + ' ' + display(values[n.id])).join('，')
      description.append(el('small', facts))
      line.insertCell().append(description)
      line.insertCell().textContent = state(evaluate(copy, trace))
      const db = line.insertCell(), check = line.insertCell()
      db.textContent = check.textContent = '—'
      return row => {
        if (row.length !== all.length+1 || row[0] !== i+1) throw Error('核验结果形状不符')
        db.textContent = state(row[1])
        const diff = all.filter((n,j) => trace.get(n.id) !== row[j+1])
        for (const [j,n] of all.entries()) {
          description.append(el('small', (n.name || n.op) + ' · 规则树 ' + state(trace.get(n.id)) +
            ' / SQL ' + state(row[j+1])))
        }
        check.textContent = diff.length ? diff.map(n => n.name || n.op).join('、') + ' 不同' : '一致'
        return diff.length === 0
      }
    })
    status.textContent = samples.length + ' 组模拟输入 · 待核验'
  }
  run.onclick = async () => {
    if (controller) { refresh(); return }
    refresh()
    const job = controller = new AbortController()
    run.textContent = '停止'
    try {
      status.textContent = '正在加载 DuckDB-Wasm…'
      const module = window.orgMuseumLoadSql ? await window.orgMuseumLoadSql(job.signal,status) : await import('./sql.js?v=6')
      if (controller !== job) return
      const plan = featurePlan(flow,sequence,timeline)
      if (plan) {
        const selected = plan.rows[sequence?.selected ?? timeline?.selected ?? 0]
        if (!selected || root.children.some((n,i) => n.value !== selected[i])) {
          throw Error('当前规则节点与选中记录的特征不一致，已停止规则核验。')
        }
        status.textContent = 'DuckDB 正在从原始记录重算特征…'
        await verifyFeatures(plan,module,job,features)
        if (controller !== job) return
      }
      const result = await module.execute(query,null,() => { status.textContent = '正在核验…' },
        job.signal, msg => { status.textContent = msg })
      if (controller !== job) return
      if (result.rows.length !== checks.length) throw Error('核验行数不符')
      const passed = checks.map((check,i) => check(result.rows[i])).filter(Boolean).length
      status.textContent = passed + '/' + checks.length + ' 组全部节点一致'
    } catch (err) {
      if (controller === job) status.textContent = '核验未完成 · ' + err.message
    } finally {
      if (controller === job) { controller = null; run.textContent = '运行核验' }
    }
  }
  box.ontoggle = refresh
  return {box, clear, refresh}
}

function mount(section) {
  const original = section.cloneNode(true)
  const {title, root, scope, maximum, timeline, sequence, window:flow, outcomes} = JSON.parse(section.dataset.rule)
  const tree = section.querySelector('.rule-tree')
  const [lisp, plantuml] = section.querySelectorAll('.rl-code code')
  copyControl(lisp)
  copyControl(plantuml)
  const measures = nodes(root).filter(n => n.kind === 'int')
  const [amount, count] = measures
  const panel = el('div', undefined, 'rl-panel')
  const controls = el('div')
  const result = el('strong')
  const reason = el('div')
  const basis = el('span')
  const reset = el('button', '重置')
  reset.type = 'button'
  const heading = el('div', undefined, 'rl-line')
  heading.append(result, reset)
  result.setAttribute('role', 'status')
  reason.setAttribute('aria-live', 'polite')
  const labels = new Map()
  const definitions = el('details')
  definitions.append(el('summary', '特征来源与适用范围'), el('p', scope.join(' · ') + '。历史不完整时标记未知。'))
  const updateCases = timeline && caseControls(controls, timeline, draw)
  const updateSequence = sequence && sequenceControls(controls, sequence, draw)
  const updateFlow = flow && flowControls(controls, flow, draw)
  const proof = proofView(root,flow,sequence,timeline)
  const simulation = flow && outcomes && simulationView(flow,root,outcomes)
  let previous = new Map()
  function draw(message) {
    const invalid = controls.querySelector('[aria-invalid]')
    tree.hidden = !!invalid
    if (timeline) controls.querySelector('.rl-history').hidden = !!invalid
    section.querySelectorAll(':scope > details, :scope > figure').forEach(d => d.hidden = !!invalid)
    const match = updateSequence && updateSequence(root, amount, invalid)
    const totals = updateFlow && updateFlow(root, invalid)
    if (invalid) {
      proof.clear()
      basis.textContent = ''
      result.textContent = '暂停判断'
      reason.textContent = invalid.dataset.problem || (flow ? '交易须为 ±50000 以内的整数，金额门槛为 1–500，笔数门槛为 1–16。' : '请填写 0 至 ' + maximum + ' 的整数。' + (timeline || sequence ? '' : '清空金额表示未知。'))
      return
    }
    const context = updateCases && updateCases(root, amount)
    const trace = new Map()
    const hit = evaluate(root, trace)
    proof.refresh()
    simulation?.refresh()
    if (amount?.requires) {
      const active = trace.get(amount.requires) === true
      controls.querySelectorAll('[data-fact]').forEach(control => { control.disabled = !active })
    }
    const changes = []
    for (const [id, value] of trace) {
      const {output, name} = labels.get(id)
      const shown = id === amount?.id && amount.requires && trace.get(amount.requires) === false ? '不适用' : state(value)
      const before = output.textContent
      output.textContent = shown
      const changed = previous.has(id) && before !== shown
      output.classList.toggle('rl-changed', changed)
      if (changed) changes.push(name + ' ' + before + '→' + shown)
    }
    result.textContent = hit === null ? '未知 · 证据不足' : hit ? '命中规则' : '未命中规则'
    // For a false AND or true OR, only the decisive branches explain the outcome.
    function evidence(n) {
      const value = trace.get(n.id)
      if (!n.children) return [n.name + (value === null ? '未知' : value ? '满足' : '不满足')]
      const relevant = n.children.filter(c => {
        if (n.op === 'NOT') return true
        if (value === null) return trace.get(c.id) === null
        return trace.get(c.id) === value
      })
      return relevant.flatMap(evidence)
    }
    let explanation = evidence(root).join('，') + '。'
    if (amount?.requires && trace.get(amount.requires) !== true) {
      explanation = root.generic ? explanation + amount.name + '缺少适用前提。' :
        (trace.get(amount.requires) === false ? '币种不一致，跳过金额比较。' : '币种未知，暂不能比较金额。')
    }
    basis.textContent = match || totals || context || explanation
    reason.textContent = message ? message + '。' + (changes.join('，') || '各节点判断未变。') :
      '试改一项输入，观察哪些判断随之变化。'
    previous = trace
    function expr(n, indent) {
      return '(' + n.op + (n.children ? n.children.map(c => '\n' + indent + '  ' + expr(c, indent + '  ')).join('') :
        ' ' + n.name + ' ' + n.target) + ')'
    }
    highlight(lisp, '(' + title + '\n  ' + expr(root, '  ') + ')')
    highlight(plantuml, '@startwbs\n!include style-ink-and-signal.puml\n' + diagram(root, '*') + '\n@endwbs')
    if (count) section.querySelectorAll('[data-count-target]').forEach(t => { t.textContent = count.target })
    if (amount) section.querySelectorAll('[data-threshold]').forEach(t => { t.textContent = amount.target })
  }
  function predicate(n) {
    return n.name + ' ' + (n.op === '>=' ? '≥' : n.op === '<=' ? '≤' : n.op) + ' ' + display(n.target) + (n.kind === 'int' ? ' ' + n.unit : '')
  }
  function diagram(n, level) {
    return level + ' ' + (n.children ? n.op + n.children.map(c => '\n' + diagram(c, level + '*')).join('') :
      n.name + ' ' + n.op + ' ' + n.target)
  }
  function branch(n) {
    const box = el('details')
    box.dataset.node = n.id
    box.open = !!n.children
    const line = el('summary')
    const caption = el('span')
    const output = el('b')
    labels.set(n.id, {output, name:n.name || n.op})
    line.append(caption, output)
    box.append(line)
    if (n.children) {
      caption.textContent = {AND:'AND · 全部成立', OR:'OR · 任一成立', NOT:'NOT · 取反'}[n.op]
      for (const c of n.children) box.append(branch(c))
    } else {
      caption.textContent = predicate(n)
      const note = n.meaning + '（' + n.origin + '）'
      box.append(el('small', note))
      definitions.append(el('p', n.name + ' · ' + note))
      function change(key, value) {
        const before = n[key]
        n[key] = value
        caption.textContent = predicate(n)
        draw((key === 'target' ? (measures.length > 1 && root.generic ? n.name : '') + '阈值' : n.name) + ' ' + display(before) + ' → ' + display(value))
      }
      if ((timeline || sequence) && n.kind === 'bool') return box
      if (n.kind === 'bool') {
        const label = el('label', n.name, 'rl-line')
        const select = el('select')
        for (const [i, text] of ['是','否','未知'].entries()) select.add(new Option(text, String(i)))
        const values = [true, false, null]
        select.selectedIndex = values.indexOf(n.value)
        select.onchange = () => change('value', values[select.selectedIndex])
        label.append(select)
        controls.append(label)
      } else {
        for (const key of timeline || sequence || flow ? ['target'] : ['value','target']) {
          const targetLabel = measures.length > 1 ? n.name + '阈值' : '规则阈值'
          const name = flow ? (n.id === 'count' ? '笔数门槛' : '金额门槛') : key === 'value' ? n.name : targetLabel
          const label = el('label', name + ' · ' + n.unit, 'rl-line')
          const input = el('input')
          input.type = 'number'
          input.min = flow ? 1 : 0
          input.max = limitFor(n, maximum)
          if (root.generic) input.dataset.problem = name + '须为 0 至 ' + input.max + ' 的整数。'
          input.placeholder = '未知'
          input.value = n[key] ?? ''
          const slider = el('input')
          if (key === 'value') input.dataset.fact = slider.dataset.fact = '1'
          slider.type = 'range'
          slider.min = input.min
          slider.max = input.max
          slider.setAttribute('aria-label', name + '滑块')
          slider.value = input.value || 0
          slider.hidden = n[key] === null
          slider.oninput = () => { input.value = slider.value; input.oninput() }
          input.oninput = () => {
            if (!input.validity.valid || (!input.value && key === 'target')) {
              input.setAttribute('aria-invalid', 'true')
              slider.hidden = true
              draw()
              return
            }
            input.removeAttribute('aria-invalid')
            slider.hidden = !input.value
            slider.value = input.value || 0
            change(key, input.value === '' ? null : input.valueAsNumber)
          }
          label.append(input)
          controls.append(label, slider)
        }
        if (!timeline && !flow && !sequence) controls.append(el('small', '0–' + display(limitFor(n, maximum)) + ' · 清空' + (root.generic ? n.name : '金额') + '表示未知'))
      }
    }
    return box
  }
  const content = branch(root)
  tree.replaceChildren(content)
  tree.append(basis)
  panel.append(controls, tree)
  section.querySelector('p').after(heading, panel, reason, proof.box, definitions)
  if (simulation) proof.box.after(simulation.box)
  reset.onclick = () => {
    proof.clear()
    const clean = original.cloneNode(true)
    section.replaceWith(clean)
    mount(clean)
    clean.querySelector('button').focus()
  }
  draw()
}
if (typeof document !== 'undefined') document.querySelectorAll('section.rule-lab').forEach(mount)
