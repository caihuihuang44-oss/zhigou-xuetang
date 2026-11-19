import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import vm from 'node:vm'
import test from 'node:test'
import * as Vue from 'vue'
import {renderToString} from '@vue/server-renderer'
import {parse,compileTemplate} from '@vue/compiler-sfc'

const descriptor=parse(readFileSync(new URL('../src/CodeRunPanel.vue',import.meta.url),'utf8')).descriptor
const script=descriptor.scriptSetup.content.replace(/^import .*$/gm,'')
const template=compileTemplate({source:descriptor.template.content,id:'code-run-panel-test',filename:'CodeRunPanel.vue'}).code
  .replace(/import\s*\{([^}]+)\}\s*from\s*['"]vue['"];?/g,(_,bindings)=>`const {${bindings.replace(/\s+as\s+/g,':')}}=Vue;`)
  .replace('export function render','function render')
const renderFunction=vm.runInNewContext(template+'\nrender',{Vue})
const response=(body,status=200)=>({ok:status>=200 && status<300,status,json:async()=>body})
const deferred=()=>{let resolve;return {promise:new Promise(done=>resolve=done),resolve:value=>resolve(value)}}
const saved=(overrides={})=>({status:'tested',compiler_output:'',message:'已完成',passed:1,total:2,created_at:'2026-10-07 16:00:00',scope:'基础边界',cases:[
  {number:1,title:'空链表',input:'NULL',expected:'NULL',actual:'NULL',status:'finished',passed:true},
  {number:2,title:'中间插入',input:'1 3',expected:'1 2 3',actual:'1 2',status:'finished',passed:false},
],...overrides})
function harness(intercept=()=>undefined,options={}) {
  let mount,dispose
  const calls=[],events=[]
  const props=Vue.reactive({attemptId:12,feedbackPending:false,...options.props,request:async(url,init)=>{
    calls.push({url,init})
    const custom=intercept(url,init)
    if(custom!==undefined)return custom
    if(url==='/api/programming/runner-status')return response({available:true,runtime:'隔离运行环境',message:'',limits:{}})
    if(url==='/api/programming/attempts/12/run' && init.method!=='POST')return response({supported:true,result:options.result || null})
    throw Error('Unexpected request '+url)
  }})
  const context=vm.createContext({ref:Vue.ref,computed:Vue.computed,AbortSignal,defineProps:()=>props,defineEmits:()=>((...args)=>events.push(args)),
    onMounted:fn=>{mount=fn},onBeforeUnmount:fn=>{dispose=fn}})
  vm.runInContext(script,context)
  const run=code=>vm.runInContext(code,context)
  return {props,calls,events,run,mount:()=>mount(),dispose:()=>dispose(),render:async()=>{
    const setup=run('({runner,supported,result,loading,running,error,runData,formatTime,load,runCode})')
    return renderToString(Vue.createSSRApp({setup:()=>({...setup,feedbackPending:props.feedbackPending}),render:renderFunction}))
  }}
}

test('mount reads environment and saved result concurrently without running code',async t=>{
  const environment=deferred(),history=deferred()
  const h=harness(url=>url.endsWith('runner-status')?environment.promise:history.promise);t.after(h.dispose)
  const loading=h.mount()
  assert.equal(h.calls.length,2)
  assert.ok(h.calls.every(call=>call.init.method!=='POST'))
  history.resolve(response({supported:true,result:saved()}))
  environment.resolve(response({available:true,runtime:'test'}))
  await loading
  assert.equal(h.run('result.value.passed'),1)
  assert.equal(h.run('runner.value.available'),true)
  assert.equal(h.events.length,0)
})

test('409 and 503 keep the saved result and allow an explicit retry without trusting a local score',async t=>{
  const statuses=[409,503,200]
  const h=harness((url,init)=>init.method==='POST'?response(statuses[0]===200?saved({passed:2}):{detail:'暂时无法运行'},statuses.shift()):undefined,{result:saved()})
  t.after(h.dispose);await h.mount()
  await h.run('runCode()');assert.equal(h.run('result.value.passed'),1)
  assert.match(h.run('error.value'),/上次运行记录仍保留/)
  await h.run('runCode()');assert.equal(h.run('result.value.passed'),1)
  await h.run('runCode()');assert.equal(h.run('result.value.passed'),2)
  const posts=h.calls.filter(call=>call.init.method==='POST')
  assert.equal(posts.length,3)
  for(const post of posts){assert.equal(post.url,'/api/programming/attempts/12/run');assert.deepEqual(JSON.parse(post.init.body),{});assert.ok(post.init.signal)}
  assert.deepEqual(h.events,[['busy',true],['busy',false],['busy',true],['busy',false],['busy',true],['updated'],['busy',false]])
})

test('refresh can recover a completed result after a run request failed',async t=>{
  let refreshed=false
  const h=harness((url,init)=>init.method==='POST'?response({detail:'请求冲突'},409):url.includes('/attempts/') && refreshed?response({supported:true,result:saved({passed:2})}):undefined)
  t.after(h.dispose);await h.mount();await h.run('runCode()')
  assert.equal(h.run('result.value'),null)
  refreshed=true;await h.run('load()')
  assert.equal(h.run('result.value.passed'),2)
  assert.equal(h.calls.filter(call=>call.init.method==='POST').length,1)
})

test('unsupported or paused questions do not run, while unavailable environments preserve readable history',async t=>{
  const unsupported=harness(url=>url.includes('/attempts/')?response({supported:false,result:saved()}):undefined)
  t.after(unsupported.dispose);await unsupported.mount();await unsupported.run('runCode()')
  assert.equal(unsupported.run('runData.value'),null)
  assert.match(await unsupported.render(),/尚无可靠的运行用例/)
  assert.equal(unsupported.calls.length,2)
  const paused=harness(undefined,{props:{feedbackPending:true},result:saved()});t.after(paused.dispose)
  await paused.mount();await paused.run('runCode()');assert.equal(paused.calls.length,2)
  const unavailable=harness(url=>url.endsWith('runner-status')?response({available:false,message:'环境未就绪'}):undefined,{result:saved()})
  t.after(unavailable.dispose);await unavailable.mount();await unavailable.run('runCode()')
  assert.equal(unavailable.calls.length,2)
  const html=await unavailable.render()
  assert.match(html,/环境未就绪/);assert.match(html,/1 \/ 2 项通过/)
})

test('late response bodies after unmount cannot repopulate results or emit completion',async()=>{
  const body=deferred()
  const h=harness((url,init)=>init.method==='POST'?{ok:true,json:()=>body.promise}:undefined,{result:saved()})
  await h.mount();const running=h.run('runCode()');h.dispose();body.resolve(saved({passed:2}));await running
  assert.equal(h.run('result.value.passed'),1)
  assert.deepEqual(h.events,[['busy',true],['busy',false]])
  const readBody=deferred(),reader=harness(url=>url.includes('/attempts/')?{ok:true,json:()=>readBody.promise}:undefined)
  const loading=reader.mount();reader.dispose();readBody.resolve({supported:true,result:saved()});await loading
  assert.equal(reader.run('result.value'),null)
  assert.equal(reader.run('supported.value'),null)
})

test('newer refresh wins and repeated run clicks do not send duplicate requests',async t=>{
  const page=deferred();let readNumber=0
  const h=harness((url,init)=>url.includes('/attempts/') && init.method!=='POST'?(++readNumber===1?page.promise:response({supported:true,result:saved({passed:2})})):undefined)
  t.after(h.dispose);const initial=h.mount();await h.run('load()');page.resolve(response({supported:true,result:saved({passed:0})}));await initial
  assert.equal(h.run('result.value.passed'),2)
  const job=deferred(),writer=harness((url,init)=>init.method==='POST'?job.promise:undefined)
  t.after(writer.dispose);await writer.mount();const run=writer.run('runCode()');await writer.run('runCode()');await writer.run('load()')
  assert.equal(writer.calls.length,3)
  job.resolve(response(saved()));await run
})

test('real template escapes source output and diagnostics, distinguishes stderr and conservative case states',async t=>{
  const attack='<script>alert(1)</script>'
  const h=harness(undefined,{result:saved({message:attack,scope:attack,compiler_output:attack,cases:[
    {number:1,title:attack,input:attack,expected:attack,actual:attack,stderr:attack,message:attack,status:'finished',passed:true},
    {number:2,status:'timeout',passed:true},{number:3,status:'runtime_error'},{number:4,status:'output_limit'},
    {number:5,status:'finished',passed:false},{number:6,status:'finished',passed:'true'},
  ]})});t.after(h.dispose);await h.mount()
  const html=await h.render()
  assert.doesNotMatch(html,/<script>/)
  assert.match(html,/&lt;script&gt;alert\(1\)&lt;\/script&gt;/)
  assert.match(html,/运行诊断（标准错误）/)
  assert.match(html,/运行超时/);assert.match(html,/运行异常/);assert.match(html,/输出超限/)
  assert.match(html,/未通过/);assert.match(html,/结果待核查/)
  assert.match(html,/不代表程序在所有输入下都正确/)
  assert.match(html,/2026-10-08 00:00/)
  assert.equal(h.run('runData.value.cases[0].actual'),attack)
  assert.equal(h.run('runData.value.cases[0].stderr'),attack)
})

test('compile failures and malformed responses preserve truthful saved result states',async t=>{
  const h=harness((url,init)=>init.method==='POST'?response({status:'made_up',passed:100,total:1}):undefined,{result:saved({status:'compile_error',passed:0,total:0,cases:[],compiler_output:'error: missing semicolon'})})
  t.after(h.dispose);await h.mount()
  const html=await h.render();assert.match(html,/编译未通过/);assert.match(html,/missing semicolon/)
  assert.equal(h.run('runData.value.countLabel'),'')
  await h.run('runCode()')
  assert.equal(h.run('result.value.status'),'compile_error')
  assert.match(h.run('error.value'),/结果内容不完整/)
  assert.equal(h.events.filter(event=>event[0]==='updated').length,0)
})

test('failed refresh does not erase old run evidence and invalid numeric counts are not displayed',async t=>{
  let fail=false
  const h=harness(url=>fail?response({detail:'服务不可用'},503):undefined,{result:saved({passed:12,total:2})})
  t.after(h.dispose);await h.mount();assert.equal(h.run('runData.value.countLabel'),'')
  fail=true;await h.run('load()')
  assert.equal(h.run('result.value.passed'),12)
  assert.equal(h.run('runner.value.available'),false)
  assert.match(h.run('error.value'),/服务不可用/)
})
