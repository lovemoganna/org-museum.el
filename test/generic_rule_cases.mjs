// Run with node test/generic_rule_cases.mjs
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const src = readFileSync(new URL('../resources/labs/rule.js',import.meta.url)).toString('base64')
const {evaluate, ruleCases, ruleQuery} = await import('data:text/javascript;base64,'+src)
const atom = (id,target=true) => ({id,name:id,kind:'bool',op:'=',value:null,target})
const group = (op,...children) => ({op,children,id:op+children.map(c=>c.id).join('-')})
function verify(root, maximum) {
  Object.assign(root,{generic:true,maximum})
  const rows = ruleCases(root)
  const sql = ruleQuery(root, rows.map(r=>r.values))
  assert.ok(sql.length <= 3000)
  const copy = structuredClone(root)
  const leaves = n => n.children ? n.children.flatMap(leaves) : [n]
  for (const row of rows) {
    for (const leaf of leaves(copy)) leaf.value = row.values[leaf.id]
    row.hit = evaluate(copy)
  }
  return rows.slice(1)
}

const expr = group('OR',group('NOT',group('AND',atom('a'),atom('b',false))),atom('c'))
const rows = verify(expr,50000)
assert.equal(rows.length,9)
for (let i=0;i<9;i+=3) {
  const alternatives = rows.slice(i,i+3)
  assert.deepEqual(new Set(alternatives.map(r=>r.hit)),new Set([true,false,null]))
  for (const id of ['a','b','c']) {
    const inputs = new Set(alternatives.map(r=>r.values[id]))
    assert.equal(inputs.size,id === 'abc'[i/3] ? 3 : 1)
  }
}
const days = {id:'days', name:'days', op:'>', kind:'int', value:7, target:7, requires:'pending'}
const guarded = group('AND',atom('pending'),group('NOT',days))
const samples = verify(guarded,30)
assert.deepEqual(samples.slice(-4).map(r=>r.hit),[true,true,false,null])
assert.equal(samples[1].values.days,null)
for (const target of [0,30]) {
  days.target = target
  for (const {values} of verify(guarded,30)) {
    assert.ok(values.days === null || (values.days >= 0 && values.days <= 30))
  }
}
const flow = group('OR',...['amount','count'].map((id,i)=>({
  id,name:id,kind:'int',op:'>=',target:i ? 16 : 50,value:null
})))
const windows = verify(flow,500)
assert.deepEqual(windows.map(r=>r.hit),[false,true,true,null,false,true,null])
assert.ok(windows.every(r=>r.values.count === null || r.values.count <= 16))
console.log('PASS nested OR NOT AND, false predicate, unknown, guard and integer bounds')
