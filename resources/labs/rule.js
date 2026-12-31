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
  const tokens = /(@(?:start|end)wbs|!include|style-ink-and-signal\.puml|\b(?:AND|NOT|OR)\b|\b(?:true|false)\b|\d+|[<>]=?|=|[()]|\*+)/gu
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
  const summary = el('div', undefined, 'rl-history')
  controls.append(summary)
  return (root, threshold) => {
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

function flowControls(controls, data, draw) {
  const range = el('div', undefined, 'rl-line')
  const shift = (label, delta) => {
    const button = el('button', label)
    button.type = 'button'
    button.onclick = () => {
      data.start += delta
      data.end += delta
      draw('平移窗口 ' + (delta > 0 ? '+1' : '−1') + ' 分钟')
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
  controls.append(range, size, width)
  const items = data.rows.map(([time, value], index) => {
    const row = el('label', clockLabel(time), 'rl-line')
    const input = el('input')
    input.type = 'number'
    input.min = -50000
    input.max = 50000
    input.value = value
    input.setAttribute('aria-label','第 ' + (index+1) + ' 笔金额 · ' + clockLabel(time))
    const status = el('small')
    row.append(input, status)
    controls.append(row)
    input.oninput = () => {
      if (input.validity.valid) input.removeAttribute('aria-invalid')
      else input.setAttribute('aria-invalid','true')
      data.rows[index][1] = input.value === '' ? null : input.valueAsNumber
      draw(clockLabel(time) + ' 金额 → ' + (input.value || '未知'))
    }
    return status
  })
  controls.append(el('small','仅正数计入。清空金额表示未知，负数表示流出。'))
  return (root, invalid) => {
    const {start, end} = data
    previous.disabled = start === 0
    next.disabled = end === 1440
    interval.textContent = '[' + clockLabel(start) + ', ' + clockLabel(end) + ')'
    width.max = Math.min(1440-start, Math.max(120,end-start))
    width.value = end-start
    size.textContent = '窗口长度 · ' + width.value + ' 分钟'
    let sum = 0, count = 0, unknown = false
    data.rows.forEach(([time, value], i) => {
      const state = items[i]
      if (invalid) state.textContent = '待校验'
      else if (time < start) state.textContent = '起点前'
      else if (time >= end) state.textContent = time === end ? '终点排除' : '终点后'
      else if (value === null) { state.textContent = '未知'; unknown = true }
      else if (value <= 0) state.textContent = '非流入'
      else { state.textContent = '计入'; sum += value; count++ }
    })
    root.children[0].value = unknown ? null : sum
    root.children[1].value = unknown ? null : count
    return unknown ? '窗口内有缺失金额，完整合计与笔数未知。' :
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
    summary.replaceChildren()
    let focus, explanation
    withdrawals.forEach((input,i) => {
      const time = minute(input)
      const match = nearestDeposit(deposits, {time,account,currency})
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

function mount(section) {
  const original = section.cloneNode(true)
  const {title, root, scope, maximum, timeline, sequence, window:flow} = JSON.parse(section.dataset.rule)
  const tree = section.querySelector('.rule-tree')
  const [lisp, plantuml] = section.querySelectorAll('.rl-code code')
  copyControl(lisp)
  copyControl(plantuml)
  let amount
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
  let previous = new Map()
  function draw(message) {
    const invalid = controls.querySelector('[aria-invalid]')
    tree.hidden = !!invalid
    if (timeline) controls.querySelector('.rl-history').hidden = !!invalid
    section.querySelectorAll(':scope > details, :scope > figure').forEach(d => d.hidden = !!invalid)
    const match = updateSequence && updateSequence(root, amount, invalid)
    const totals = updateFlow && updateFlow(root, invalid)
    if (invalid) {
      basis.textContent = ''
      result.textContent = '暂停判断'
      reason.textContent = flow ? '交易须为 ±50000 以内的整数，金额门槛为 1–500，笔数门槛为 1–16。' : '请填写 0 至 ' + maximum + ' 的整数。' + (timeline || sequence ? '' : '清空金额表示未知。')
      return
    }
    const context = updateCases && updateCases(root, amount)
    const trace = new Map()
    const hit = evaluate(root, trace)
    if (amount.requires) {
      const active = trace.get(amount.requires) === true
      controls.querySelectorAll('[data-fact]').forEach(control => { control.disabled = !active })
    }
    const changes = []
    for (const [id, value] of trace) {
      const {output, name} = labels.get(id)
      const shown = id === amount.id && amount.requires && trace.get(amount.requires) === false ? '不适用' : state(value)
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
    basis.textContent = match || totals || context || (amount.requires && trace.get(amount.requires) !== true
      ? (trace.get(amount.requires) === false ? '币种不一致，跳过金额比较。' : '币种未知，暂不能比较金额。')
      : evidence(root).join('，') + '。')
    reason.textContent = message ? message + '。' + (changes.join('，') || '各节点判断未变。') :
      '试改一项输入，观察哪些判断随之变化。'
    previous = trace
    function expr(n, indent) {
      return '(' + n.op + (n.children ? n.children.map(c => '\n' + indent + '  ' + expr(c, indent + '  ')).join('') :
        ' ' + n.name + ' ' + n.target) + ')'
    }
    highlight(lisp, '(' + title + '\n  ' + expr(root, '  ') + ')')
    highlight(plantuml, '@startwbs\n!include style-ink-and-signal.puml\n' + diagram(root, '*') + '\n@endwbs')
    if (flow) section.querySelectorAll('[data-count-target]').forEach(t => { t.textContent = root.children[1].target })
    section.querySelectorAll('[data-threshold]').forEach(t => { t.textContent = amount.target })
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
        draw((key === 'target' ? '阈值' : n.name) + ' ' + display(before) + ' → ' + display(value))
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
        if (n.id !== "count") amount = n
        for (const key of timeline || sequence || flow ? ['target'] : ['value','target']) {
          const name = flow ? (n.id === 'count' ? '笔数门槛' : '金额门槛') : key === 'value' ? n.name : '规则阈值'
          const label = el('label', name + ' · ' + n.unit, 'rl-line')
          const input = el('input')
          input.type = 'number'
          input.min = flow ? 1 : 0
          input.max = n.id === "count" ? 16 : maximum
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
        if (!timeline && !flow && !sequence) controls.append(el('small', '0–' + display(maximum) + ' · 清空金额表示未知'))
      }
    }
    return box
  }
  const content = branch(root)
  tree.replaceChildren(content)
  tree.append(basis)
  panel.append(controls, tree)
  section.querySelector('p').after(heading, panel, reason, definitions)
  reset.onclick = () => {
    const clean = original.cloneNode(true)
    section.replaceWith(clean)
    mount(clean)
    clean.querySelector('button').focus()
  }
  draw()
}
if (typeof document !== 'undefined') document.querySelectorAll('section.rule-lab').forEach(mount)
