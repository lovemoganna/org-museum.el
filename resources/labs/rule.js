// Only the trusted publisher supplies nodes. No textual evaluation.
export function evaluate(node, trace = new Map()) {
  const xs = node.children?.map(child => evaluate(child, trace))
  let result
  switch (node.op) {
    case 'AND': result = xs.includes(false) ? false : xs.includes(null) ? null : true; break
    case 'OR': result = xs.includes(true) ? true : xs.includes(null) ? null : false; break
    case 'NOT': result = xs[0] === null ? null : !xs[0]; break
    case '=': case '>': case '>=':
      result = node.value === null || (node.requires && trace.get(node.requires) !== true) ? null :
        node.op === '=' ? node.value === node.target : node.op === '>' ? node.value > node.target : node.value >= node.target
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
  const tokens = /(@(?:start|end)wbs|!include|style-ink-and-signal\.puml|\b(?:AND|NOT|OR)\b|\b(?:true|false)\b|\d+|>=?|=|[()]|\*+)/gu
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

function mount(section) {
  const original = section.cloneNode(true)
  const {title, root, scope, maximum, timeline} = JSON.parse(section.dataset.rule)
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
  let previous = new Map()
  function draw(message) {
    const invalid = controls.querySelector('[aria-invalid]')
    tree.hidden = !!invalid
    if (timeline) controls.querySelector('.rl-history').hidden = !!invalid
    section.querySelectorAll(':scope > details, :scope > figure').forEach(d => d.hidden = !!invalid)
    if (invalid) {
      basis.textContent = ''
      result.textContent = '暂停判断'
      reason.textContent = '请填写 0 至 ' + maximum + ' 的整数。' + (timeline ? '' : '清空金额表示未知。')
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
    basis.textContent = context || (amount.requires && trace.get(amount.requires) !== true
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
    section.querySelectorAll('[data-threshold]').forEach(t => { t.textContent = amount.target })
  }
  function predicate(n) {
    return n.name + ' ' + (n.op === '>=' ? '≥' : n.op) + ' ' + display(n.target) + (n.kind === 'int' ? ' ' + n.unit : '')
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
      if (timeline && n.kind === 'bool') return box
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
        amount = n
        for (const key of timeline ? ['target'] : ['value','target']) {
          const name = key === 'value' ? n.name : '规则阈值'
          const label = el('label', name + ' · ' + n.unit, 'rl-line')
          const input = el('input')
          input.type = 'number'
          input.min = 0
          input.max = maximum
          input.placeholder = '未知'
          input.value = n[key] ?? ''
          const slider = el('input')
          if (key === 'value') input.dataset.fact = slider.dataset.fact = '1'
          slider.type = 'range'
          slider.min = 0
          slider.max = maximum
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
        if (!timeline) controls.append(el('small', '0–' + display(maximum) + ' · 清空金额表示未知'))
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
