import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'
import test from 'node:test'
import { ref, computed, watch, reactive, nextTick } from 'vue'
import { parse } from '@vue/compiler-sfc'

const {descriptor}=parse(readFileSync(new URL('../src/QuestionSupport.vue',import.meta.url),'utf8'))
const script=descriptor.scriptSetup.content.replace(/^import .* from 'vue'\s*$/m,'')
function harness(request, values={}) {
  let dispose
  const events=[]
  const props=reactive({request,planId:5,questionIndex:0,question:{knowledge_point:'链表'},...values})
  const context=vm.createContext({ref,computed,watch,
    defineProps:()=>props,
    defineEmits:()=>((...event)=>events.push(event)),onBeforeUnmount:fn=>{dispose=fn}
  })
  vm.runInContext(script,context)
  return {run:code=>vm.runInContext(code,context),dispose:()=>dispose(),events,props}
}
test('withdrawal from the central manager clears the inline pending badge',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({status:'pending'})}))
  await h.run("report('pending')")
  h.props.feedback={status:'pending',note:'核对中',category:'答案有疑问'}
  await nextTick()
  assert.equal(h.run('pending.value'),true)
  h.props.feedback=undefined
  await nextTick()
  assert.equal(h.run('pending.value'),false)
  assert.equal(h.run('note.value'),'')
})
test('feedback failure preserves previous status, retry saves and withdrawal restores',async()=>{
  let failed=true;const sent=[]
  const h=harness(async(url,options)=>{
    const body=JSON.parse(options.body);sent.push({url,body})
    return {ok:!failed,json:async()=>({status:body.status})}
  })
  await h.run("report('pending')")
  assert.equal(h.run('pending.value'),false)
  assert.equal(h.events.length,0)
  assert.match(h.run('message.value'),/失败/)
  failed=false
  await h.run("report('pending')")
  assert.equal(h.run('pending.value'),true)
  assert.equal(h.events[0][0],'changed')
  assert.equal(sent[1].body.plan_id,5)
  assert.equal(sent[1].url,'/api/questions/feedback')
  await h.run("report('withdrawn')")
  assert.equal(h.run('pending.value'),false)
  assert.equal(sent[2].body.status,'withdrawn')
})
test('late feedback response does not update an unmounted account',async()=>{
  let resolve
  const h=harness(()=>new Promise(done=>{resolve=done}))
  const task=h.run("report('pending')")
  h.dispose();resolve({ok:true,json:async()=>({status:'pending'})});await task
  assert.equal(h.events.length,0)
  assert.equal(h.run('pending.value'),false)
})
test('restored feedback and progressive hints do not reveal solution before submission',()=>{
  const h=harness(()=>{}, {feedback:{status:'pending',category:'题干不清楚',note:'条件不足'}})
  assert.equal(h.run('pending.value'),true)
  assert.equal(h.run('note.value'),'条件不足')
  assert.equal(h.run('level.value'),0)
  assert.match(h.run('hints.value[0]'),/前驱/)
  assert.match(descriptor.template.content,/v-if="level>=3 && allowSolution"/)
  assert.match(descriptor.template.content,/:disabled="level<2 \|\| !allowSolution"/)
})

test('practice hints are revealed only after the corresponding use record saves',async t=>{
  let resolve;const sent=[]
  const h=harness((url,options)=>{sent.push({url,body:JSON.parse(options.body)});return new Promise(done=>{resolve=done})},
    {practiceId:17,question:{hints:['画出本轮指针状态','检查后继节点仍可达']}})
  t.after(h.dispose)
  const loading=h.run('showHint(1)')
  assert.equal(h.run('level.value'),0)
  assert.equal(h.run('hintBusy.value'),true)
  resolve({ok:true,json:async()=>({hint_level:1})});await loading
  assert.equal(h.run('level.value'),1)
  assert.equal(h.run('hints.value[0]'),'画出本轮指针状态')
  assert.deepEqual(sent,[{url:'/api/practice/17/hint',body:{level:1}}])
  assert.deepEqual(h.events,[['hint-used',1]])
  const second=h.run('showHint(2)')
  assert.equal(h.run('level.value'),1)
  resolve({ok:true,json:async()=>({hint_level:2})});await second
  assert.equal(h.run('level.value'),2)
  assert.equal(sent[1].body.level,2)
  assert.equal(h.events[1][1],2)
})

test('failed or rejected hint records leave the next hint hidden and can be retried',async t=>{
  let fail=true
  const h=harness(async()=>({ok:!fail,json:async()=>({hint_level:1})}),{practiceId:17});t.after(h.dispose)
  await h.run('showHint(1)')
  assert.equal(h.run('level.value'),0)
  assert.equal(h.run('hintBusy.value'),false)
  assert.equal(h.events.length,0)
  assert.match(h.run('message.value'),/未保存/)
  fail=false;await h.run('showHint(1)')
  assert.equal(h.run('level.value'),1)
  assert.equal(h.events[0][1],1)
})

test('late hint responses do not reveal hints or emit evidence into a different account',async t=>{
  let resolve
  const h=harness(()=>new Promise(done=>{resolve=done}),{practiceId:17});t.after(h.dispose)
  const loading=h.run('showHint(1)')
  h.dispose();resolve({ok:true,json:async()=>({hint_level:1})});await loading
  assert.equal(h.run('level.value'),0)
  assert.equal(h.events.length,0)
})

test('saved solutions may expand without changing the already submitted hint evidence',async t=>{
  let calls=0
  const h=harness(async()=>{calls++;return {}},{practiceId:17,allowSolution:true});t.after(h.dispose)
  await h.run('showHint(1)');await h.run('showHint(2)');await h.run('showHint(3)')
  assert.equal(calls,0)
  assert.equal(h.run('level.value'),3)
  assert.equal(h.events.length,0)
})
