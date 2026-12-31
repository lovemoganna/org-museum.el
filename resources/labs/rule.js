// Only the trusted publisher supplies nodes. No textual evaluation.
export function evaluate(node, trace = new Map()) {
  const xs = node.children?.map(child => evaluate(child, trace))
  let result
  switch (node.op) {
    case 'AND': result = xs.includes(false) ? false : xs.includes(null) ? null : true; break
    case 'OR': result = xs.includes(true) ? true : xs.includes(null) ? null : false; break
    case 'NOT': result = xs[0] === null ? null : !xs[0]; break
    case '=': case '>=':
      result = node.value === null || (node.requires && trace.get(node.requires) !== true) ? null :
        node.op === '=' ? node.value === node.target : node.value >= node.target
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
  const tokens = /(@(?:start|end)wbs|!include|style-ink-and-signal\.puml|\b(?:AND|NOT|OR)\b|\b(?:true|false)\b|\d+|>=|=|[()]|\*+)/gu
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

function mount(section) {
  const original = section.cloneNode(true)
  const {title, root, scope, maximum} = JSON.parse(section.dataset.rule)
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
  let previous = new Map()
  function draw(message) {
    const invalid = controls.querySelector('[aria-invalid]')
    tree.hidden = !!invalid
    section.querySelectorAll(':scope > details, :scope > figure').forEach(d => d.hidden = !!invalid)
    if (invalid) {
      basis.textContent = ''
      result.textContent = '暂停判断'
      reason.textContent = '请填写 0 至 ' + maximum + ' 的整数。清空金额表示未知。'
      return
    }
    const trace = new Map()
    const hit = evaluate(root, trace)
    if (amount.requires) {
      const active = trace.get(amount.requires) === true
      controls.querySelectorAll('[data-fact]').forEach(control => { control.disabled = !active })
    }
    const changes = []
    for (const [id, value] of trace) {
      const {output, name} = labels.get(id)
      output.textContent = id === amount.id && amount.requires && trace.get(amount.requires) === false ? '不适用' : state(value)
      const changed = previous.has(id) && previous.get(id) !== value
      output.classList.toggle('rl-changed', changed)
      if (changed) changes.push(name + ' ' + state(previous.get(id)) + '→' + state(value))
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
    basis.textContent = amount.requires && trace.get(amount.requires) !== true
      ? (trace.get(amount.requires) === false ? '币种不一致，跳过金额比较。' : '币种未知，暂不能比较金额。')
      : evidence(root).join('，') + '。'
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
    return n.name + ' ' + (n.op === '>=' ? '≥' : '=') + ' ' + display(n.target) + (n.kind === 'int' ? ' USDT' : '')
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
        for (const key of ['value','target']) {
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
        controls.append(el('small', '0–' + display(maximum) + ' · 清空金额表示未知'))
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
