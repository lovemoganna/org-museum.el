// Same subject, currency and UTC interval. The original Org rule stays intact.
import {evaluate, windowFacts} from './rule.js'

export function simulate(rows, width, outcomes, amount, count, minutes, source) {
  if (!Number.isInteger(minutes) || minutes < 1 || minutes > 480 ||
      !Number.isInteger(width) || width < 1 || width > 1440) throw Error('核对窗口和单次调查时长')
  const rules = ['AND','OR','AND'].map((op,i) => {
    const [a,b] = source ? structuredClone(source.children) : [
      {id:'amount', op:'>=', target:amount}, {id:'count', op:'>=', target:count}]
    return {id:'combo', op, children:[a, i === 2 ? {op:'NOT',id:'exclude',children:[b]} : b]}
  })
  const metrics = rules.map(() => ({tp:0,fp:0,tn:0,fn:0,unknown:0,cost:0}))
  const samples = outcomes.map(([end,label]) => {
    const facts = end < width ? {amount:null,count:null} : windowFacts(rows,end-width,end)
    const hits = rules.map((rule,i) => {
      const [a,b] = rule.children
      a.value = facts.amount
      const atom = b.op === 'NOT' ? b.children[0] : b
      atom.value = facts.count
      const hit = evaluate(rule)
      const m = metrics[i]
      if (hit === null) m.unknown++
      else if (hit) { m[label ? 'tp':'fp']++; m.cost += minutes }
      else m[label ? 'fn':'tn']++
      return hit
    })
    return {end,label,...facts,hits}
  })
  return {samples,metrics}
}

const clock = n => String(Math.floor(n/60)).padStart(2,'0') + ':' + String(n%60).padStart(2,'0')
const percent = (n,d) => d ? (100*n/d).toFixed(1)+'%' : '—'
function paint(table, headers, rows) {
  table.replaceChildren()
  const h = table.createTHead().insertRow()
  for (const title of headers) {
    const th = document.createElement('th')
    th.textContent = title
    h.append(th)
  }
  const body = table.createTBody()
  for (const values of rows) {
    const tr = body.insertRow()
    for (const value of values) tr.insertCell().textContent = value ?? '未知'
  }
}

export function mountSimulation(box, flow, root, outcomes, el) {
  const info = el('p')
  const duration = el('input')
  duration.type = 'text'
  duration.inputMode = 'numeric'
  duration.value = '15'
  duration.maxLength = 3
  const label = el('label','每次调查用时（分钟）','rl-line')
  label.append(duration)
  const message = el('p')
  const summary = el('table',undefined,'rl-metrics')
  const samples = el('table',undefined,'rl-samples')
  const note = el('small','教学模拟 · 标签为独立假设，调整交易不会修改标签。按观察窗口计次，重叠窗口可重复计入。未知项不计入比率与工时，分母为零显示 —。')
  const help = el('small','命中率按可判断窗口计算。覆盖率 = 真阳性 / 需调查数，误报率 = 假阳性 / 无需调查数，漏报率 = 假阴性 / 需调查数。工时只计算命中项。')
  const names = ['A AND B','A OR B','A AND NOT B']
  box.append(note,info,label,message,summary,help,el('strong','逐窗核对 · UTC 左闭右开'),samples)
  function refresh() {
    const [a,b] = root.children.map(n=>n.target)
    const width = flow.end-flow.start
    info.textContent = '使用上方交易和阈值。每个观察点回看 ' + width + ' 分钟。A 为流入 ≥ ' + a + ' USDT，B 为笔数 ≥ ' + b + '。组合比较不改变原规则。'
    if (!/^[1-9]\d{0,2}$/.test(duration.value) || Number(duration.value)>480) {
      message.textContent = '请输入 1 到 480 分钟的整数。'
      summary.replaceChildren()
      samples.replaceChildren()
      return
    }
    const data = simulate(flow.rows, width, outcomes, a, b, Number(duration.value), root)
    message.textContent = outcomes.length+' 个观察点 · 其中 '+data.metrics[0].unknown+' 个未知。调整窗口长度可比较不同回看范围。'
    paint(summary,['组合','命中率','覆盖率','误报率','漏报率','误报 / 漏报','分钟'],data.metrics.map((m,i) => [
      names[i],percent(m.tp+m.fp,outcomes.length-m.unknown),percent(m.tp,m.tp+m.fn),
      percent(m.fp,m.fp+m.tn),percent(m.fn,m.tp+m.fn),m.fp+' / '+m.fn,m.cost]))
    paint(samples,['观察点','流入','笔数','模拟标签',...names],data.samples.map(s=>[
      clock(s.end),s.amount,s.count,s.label?'需调查':'无需调查',
      ...s.hits.map(hit=>hit===null?'未知':hit?s.label?'命中':'误报':s.label?'漏报':'排除')]))
  }
  duration.oninput = refresh
  return refresh
}
