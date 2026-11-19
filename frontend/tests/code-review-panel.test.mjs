import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import vm from 'node:vm'
import test from 'node:test'
import * as Vue from 'vue'
import {renderToString} from '@vue/server-renderer'
import {parse,compileScript} from '@vue/compiler-sfc'

const source=readFileSync(new URL('../src/CodeReviewPanel.vue',import.meta.url),'utf8')
const descriptor=parse(source).descriptor
const script=descriptor.scriptSetup.content.replace(/^import .*$/gm,'')
const compiled=compileScript(descriptor,{id:'code-review-panel-test',inlineTemplate:true}).content
  .replace(/import\s*\{([^}]+)\}\s*from\s*['"]vue['"];?/g,(_,bindings)=>`const {${bindings.replace(/\s+as\s+/g,':')}}=Vue;`)
  .replace('export default','const component =')
const component=vm.runInNewContext(compiled+'\ncomponent',{Vue})
const render=props=>renderToString(Vue.createSSRApp(component,props))
function harness(overrides={}) {
  const props=Vue.reactive({details:null,legacyReview:'',...overrides}),events=[]
  const context=vm.createContext({computed:Vue.computed,defineProps:()=>props,defineEmits:()=>((...args)=>events.push(args))})
  vm.runInContext(script,context)
  return {props,events,run:code=>vm.runInContext(code,context)}
}
const details=()=>({
  schema_version:1,summary:'插入思路需要调整，先保留后继。',base_version:2,
  issues:[{id:'next-pointer',location:'insert 函数',line_start:3,line_end:4,source_excerpt:'    p->next = s;\n    s->next = p->next;',reason:'赋值顺序导致后继丢失。',hint:'先让新节点指向原后继。',verification_cases:[{input:'在 1 → 3 中间插入 2',expected:'1 → 2 → 3',reason:'检查后继是否可达。'}]}],
  previous_issues:[{issue_id:'old-next',status:'addressed',location:'旧版 insert',line_start:2,line_end:2,source_excerpt:'    p->next = s;',original_reason:'原后继会丢失。',reason:'本版先保存了原后继，仍需运行验证。'}],
  next_steps:['修改指针赋值顺序。','用空表和单节点检查边界。'],
})

test('structured review renders current source and previous version evidence separately',async()=>{
  const html=await render({details:details()})
  assert.match(html,/对照第 2 版/)
  assert.match(html,/原问题：/)
  assert.match(html,/本次核查：/)
  assert.match(html,/AI认为已调整/)
  assert.match(html,/第 3–4 行/)
  assert.match(html,/第 2 行/)
  assert.match(html,/    p-&gt;next = s;/)
  assert.match(html,/展开修改提示/)
  assert.match(html,/查看待验证用例/)
  assert.doesNotMatch(html,/<details[^>]*\bopen(?:[ >]|=)/)
  assert.match(html,/预期结果（待核对）/)
  assert.match(html,/不表示已经运行或测试通过/)
})

test('model-produced HTML is escaped in every structured field and never sent to Markdown rendering',async()=>{
  const attack='<img src=x onerror="alert(1)"><script>alert(2)</script>'
  const item={id:attack,location:attack,source_excerpt:attack,reason:attack,hint:attack,verification_cases:[{input:attack,expected:attack,reason:attack}]}
  let calls=0
  const html=await render({details:{summary:attack,issues:[item],previous_issues:[{...item,issue_id:attack,status:attack,original_reason:attack}],next_steps:[attack]},legacyReview:'old',renderMarkdown:()=>{calls++;return '<b>unwanted</b>'}})
  assert.equal(calls,0)
  assert.doesNotMatch(html,/<img\b|<script\b|onerror="alert\(1\)"/)
  assert.match(html,/&lt;img/)
  assert.match(html,/&lt;script&gt;/)
  assert.match(html,/待核查/)
})

test('malformed optional fields are tolerated without object dumps or fake source line ranges',async()=>{
  const value={summary:'保留可读摘要',base_version:-1,issues:[null,'bad',{location:{bad:true},line_start:0,line_end:5,source_excerpt:null,reason:['bad'],hint:99,verification_cases:[null,2,{input:{x:1},expected:null}]}],previous_issues:[null,{status:{toString:null},line_start:8,line_end:2,original_reason:null}],next_steps:[null,12,'','   ','有效步骤']}
  const h=harness({details:value})
  assert.equal(h.run('reviewData.value.issues.length'),1)
  assert.equal(h.run('reviewData.value.issues[0].lineLabel'),'')
  assert.equal(h.run('reviewData.value.previous[0].status'),'uncertain')
  assert.equal(h.run('reviewData.value.previous[0].lineLabel'),'')
  assert.equal(h.run('reviewData.value.nextSteps.length'),1)
  const html=await render({details:value})
  assert.match(html,/版本号未记录/)
  assert.match(html,/整体实现/)
  assert.doesNotMatch(html,/\[object Object\]|第 0|第 8–2/)
})

test('null or invalid structured data falls back to existing review text and renderer',async()=>{
  for(const invalid of [null,{},[],{summary:null},{summary:'   ',issues:[]}]) {
    let received
    const html=await render({details:invalid,legacyReview:'**原评阅**',renderMarkdown:value=>{received=value;return '<strong>原评阅</strong>'}})
    assert.equal(received,'**原评阅**')
    assert.match(html,/<strong>原评阅<\/strong>/)
    assert.match(html,/历史评阅保留原有内容/)
  }
})

test('legacy text remains readable and escaped when Markdown rendering is absent or fails',async()=>{
  const legacy='<script>bad()</script>\n  int x;'
  for(const renderMarkdown of [undefined,()=>{throw Error('renderer unavailable')},()=>null]) {
    const html=await render({legacyReview:legacy,renderMarkdown})
    assert.match(html,/&lt;script&gt;bad\(\)&lt;\/script&gt;/)
    assert.match(html,/\n  int x;/)
    assert.doesNotMatch(html,/<script>/)
  }
  assert.match(await render({details:null,legacyReview:''}),/还没有可展示的评阅建议/)
})

test('all previous issue states are conservative, and unknown states remain uncertain',()=>{
  const h=harness({details:{summary:'summary',previous_issues:[{status:'addressed'},{status:'unresolved'},{status:'uncertain'},{status:'passed'},{status:'__proto__'}]}})
  const states=JSON.parse(JSON.stringify(h.run('reviewData.value.previous.map(item=>[item.status,item.statusLabel])')))
  assert.deepEqual(states,[['addressed','AI认为已调整'],['unresolved','仍需修改'],['uncertain','待核查'],['uncertain','待核查'],['uncertain','待核查']])
})

test('switching saved versions refreshes review data without retaining stale suggestions',()=>{
  const h=harness({details:details(),legacyReview:'older'})
  assert.equal(h.run('reviewData.value.issues[0].excerpt'),'    p->next = s;\n    s->next = p->next;')
  h.props.details={summary:'另一个版本',issues:[],previous_issues:[],next_steps:[]}
  assert.equal(h.run('reviewData.value.summary'),'另一个版本')
  assert.equal(h.run('reviewData.value.previous.length'),0)
  h.props.details=null
  assert.equal(h.run('reviewData.value'),null)
  assert.equal(h.run('legacyText.value'),'older')
})

test('oversized optional collections are bounded and edit delegates without mutating saved content',()=>{
  const value=details(),item=value.issues[0]
  item.verification_cases=Array(20).fill(item.verification_cases[0])
  value.issues=Array(30).fill(item);value.previous_issues=Array(20).fill(value.previous_issues[0]);value.next_steps=Array(20).fill('step')
  const h=harness({details:value}),before=JSON.stringify(value)
  assert.equal(h.run('reviewData.value.issues.length'),8)
  assert.equal(h.run('reviewData.value.issues[0].cases.length'),3)
  assert.equal(h.run('reviewData.value.previous.length'),8)
  assert.equal(h.run('reviewData.value.nextSteps.length'),8)
  h.run("emit('edit')")
  assert.deepEqual(h.events,[['edit']])
  assert.equal(JSON.stringify(value),before)
})
