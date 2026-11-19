import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'
import test from 'node:test'
import { ref } from 'vue'
import { webcrypto } from 'node:crypto'
import { parse } from '@vue/compiler-sfc'

const {descriptor}=parse(readFileSync(new URL('../src/LearningCoach.vue',import.meta.url),'utf8'))
const script=descriptor.scriptSetup.content.replace(/^import QuestionSupport.*$/m,'').replace(/^import .* from 'vue'\s*$/m,'')
function harness(request) {
  let mount,dispose
  const events=[],storage=new Map()
  const context=vm.createContext({ref,nextTick:async()=>{},defineExpose(){},crypto:webcrypto,
    defineProps:()=>({request,studentId:'1'}),defineEmits:()=>((...event)=>events.push(event)),
    onMounted:fn=>{mount=fn},onBeforeUnmount:fn=>{dispose=fn},
    localStorage:{getItem:key=>storage.get(key)||null,setItem:(key,value)=>storage.set(key,value),removeItem:key=>storage.delete(key)}
  })
  vm.runInContext(script,context)
  return {run:code=>vm.runInContext(code,context),mount:()=>mount(),dispose:()=>dispose(),events}
}
const response=(data,ok=true)=>({ok,json:async()=>data})
const practice={id:3,plan_id:1,question:{question:'q',options:['A','B']},result:null}

test('daily coding opens its assigned question and completed version, without marking progress locally',async t=>{
  const h=harness(()=>{throw Error('Opening a task must not submit anything')});t.after(h.dispose)
  await h.run("act({kind:'programming',question_id:'builtin:list-insert',done:false})")
  assert.deepEqual(JSON.parse(JSON.stringify(h.events[0])),['open-programming',{questionId:'builtin:list-insert',attemptId:null,planId:null}])
  await h.run("act({kind:'programming',question_id:'plan:8:2',plan_id:8,attempt_id:17,done:true})")
  assert.deepEqual(JSON.parse(JSON.stringify(h.events[1])),['open-programming',{questionId:'plan:8:2',attemptId:17,planId:8}])
  await h.run("act({kind:'programming',question_id:'plan:8:2',blocked:true,blocked_reason:'等待核实',done:false})")
  assert.equal(h.events.length,2)
  assert.equal(h.run('error.value'),'等待核实')
})

test('pending question manager opens the matching plan or special practice',async t=>{
  const h=harness(async()=>response({}));t.after(h.dispose)
  h.run(`hub.value.sessions=[${JSON.stringify(practice)}]`)
  h.run('openFeedbackQuestion({plan_id:8,practice_id:0})')
  assert.equal(h.events[0][0],'open-quiz')
  assert.equal(h.events[0][1],8)
  h.run('openFeedbackQuestion({plan_id:1,practice_id:3})')
  assert.equal(h.run('practice.value.id'),3)
  assert.equal(h.run('reviewOpen.value'),true)
})

test('withdrawal keeps feedback on failure and refreshes grades only after successful saving',async t=>{
  let fail=true;const sent=[]
  const item={id:4,plan_id:1,practice_id:0,question_index:2,category:'答案有疑问',note:'待核对'}
  const h=harness(async(url,options)=>{
    if(url==='/api/questions/feedback'){sent.push(JSON.parse(options.body));return response({detail:'保存失败'},!fail)}
    return response({wrong:[],sessions:[],question_feedback:[]})
  });t.after(h.dispose)
  h.run(`hub.value.question_feedback=[${JSON.stringify(item)}]`)
  await h.run('withdrawFeedback(hub.value.question_feedback[0])')
  assert.equal(h.run('hub.value.question_feedback.length'),1)
  assert.equal(h.events.filter(event=>event[0]!=='today').length,0)
  fail=false
  await h.run('withdrawFeedback(hub.value.question_feedback[0])')
  assert.equal(h.run('hub.value.question_feedback.length'),0)
  assert.equal(h.events.some(event=>event[0]==='updated'),true)
  assert.equal(sent[1].question_index,2)
  assert.equal(sent[1].status,'withdrawn')
})

test('unmounted feedback withdrawal does not refresh another account',async t=>{
  let resolve;let calls=0
  const h=harness(()=>{calls++;return new Promise(done=>{resolve=done})});t.after(h.dispose)
  const task=h.run("withdrawFeedback({plan_id:1,question_index:0,category:'答案有疑问'})")
  h.dispose();resolve(response({status:'withdrawn'}));await task
  assert.equal(calls,1)
  assert.equal(h.events.filter(event=>event[0]!=='today').length,0)
})

test('special practice retries the identical submission and restores its saved result',async t=>{
  const bodies=[];let fail=true
  const saved={...practice,result:{score:1,total_score:1,answers:[{student_answer:'A',correct_answer:'A'}]}}
  const h=harness(async(url,options)=>{
    if(url==='/api/quiz/submit'){bodies.push(JSON.parse(options.body));if(fail){fail=false;return response({detail:'try again'},false)}return response(saved.result)}
    return response({wrong:[],sessions:[saved]})
  });t.after(h.dispose)
  h.run(`openPractice(${JSON.stringify(practice)});answer.value='A'`)
  await h.run('submit()')
  assert.equal(h.run('!!pending.value'),true)
  h.run(`openPractice(${JSON.stringify(practice)})`)
  assert.equal(h.run('answer.value'),'A')
  await h.run('submit()')
  assert.deepEqual(bodies[0],bodies[1])
  assert.equal(h.run('practice.value.result.score'),1)
  assert.equal(h.events.some(event=>event[0]==='updated'),true)
})

test('late hub responses do not mutate an unmounted account view',async t=>{
  let resolve
  const h=harness(()=>new Promise(done=>{resolve=done}));t.after(h.dispose)
  const loading=h.mount();h.dispose()
  resolve(response({wrong:[{private:true}],sessions:[]}));await loading
  assert.equal(h.run('hub.value.wrong.length'),0)
})

test('daily task navigation selects the exact plan or animation',async t=>{
  const h=harness(async()=>response({}));t.after(h.dispose)
  await h.run("act({kind:'animation',plan_id:8,topic:'tree-inorder'})")
  assert.equal(h.events[0][0],'open-animation')
  assert.equal(h.events[0][1].planId,8)
  await h.run("act({kind:'quiz',plan_id:9})")
  assert.equal(h.events[1][1],9)
})


test('direct wrong-answer entry expands the folded panel and selects the matching attempt',async t=>{
  const item={attempt_id:81,index:2,question:{question:'q'},answer:{student_answer:'B'}}
  const h=harness(async()=>response({wrong:[item],sessions:[]}));t.after(h.dispose)
  assert.equal(h.run('reviewOpen.value'),false)
  await h.run('focusQuestion({attemptId:81,index:2})')
  assert.equal(h.run('reviewOpen.value'),true)
  assert.equal(h.run('selected.value.index'),2)
  assert.equal(h.run('explanation.value'),true)
})

const review={...practice,id:12,purpose:'review',source_attempt_id:81,question_index:2,review_due_at:'2026-10-06 16:00:00',reason:'概念不清'}
const reviewEntry={key:'1:2',plan_id:1,question_index:2,due_at:review.review_due_at,is_due:true,suspended:false,streak:0}
const reviewTask={id:'review:1:2',kind:'review',plan_id:1,index:2,review_due_at:review.review_due_at,done:false}

test('due daily review opens the exact review session and its saved draft',async t=>{
  const sent=[]
  const h=harness(async(url,options)=>{sent.push({url,body:JSON.parse(options.body)});return response(review)});t.after(h.dispose)
  h.run(`hub.value.review_queue=[${JSON.stringify(reviewEntry)}];hub.value.wrong=[{attempt_id:81,index:2}];localStorage.setItem('eduagent.practice.v1:1:12',JSON.stringify({answer:'B'}))`)
  await h.run(`act(${JSON.stringify(reviewTask)})`)
  assert.deepEqual(sent,[{url:'/api/reviews/start',body:{plan_id:1,question_index:2}}])
  assert.equal(h.run('practice.value.id'),12)
  assert.equal(h.run('selected.value.attempt_id'),81)
  assert.equal(h.run('answer.value'),'B')
  assert.equal(h.run('reviewOpen.value'),true)
})

test('completed daily review opens historical grading even when its topic is now suspended',async t=>{
  let calls=0
  const saved={...review,result:{score:1,total_score:1,answers:[{student_answer:'A'}]}}
  const h=harness(async()=>{calls++;return response({})});t.after(h.dispose)
  h.run(`hub.value.sessions=[${JSON.stringify(saved)}];hub.value.review_queue=[${JSON.stringify({...reviewEntry,suspended:true,is_due:false})}]`)
  await h.run(`act(${JSON.stringify({...reviewTask,done:true})})`)
  assert.equal(calls,0)
  assert.equal(h.run('practice.value.result.score'),1)
  assert.equal(h.run('answer.value'),'A')
  assert.equal(h.run('reviewUnavailable(practice.value)'),'')
})

test('stale review slots cannot resume or launch from a saved daily task',async t=>{
  let calls=0
  const h=harness(async()=>{calls++;return response({})});t.after(h.dispose)
  h.run(`hub.value.sessions=[${JSON.stringify(review)},${JSON.stringify(practice)}];hub.value.review_queue=[${JSON.stringify({...reviewEntry,due_at:'2026-10-08 16:00:00'})}]`)
  h.run('resume(hub.value.sessions[0])')
  assert.equal(h.run('practice.value'),null)
  assert.equal(h.run('unfinishedPractice().id'),3)
  assert.match(h.run('error.value'),/重新安排/)
  await h.run(`act(${JSON.stringify(reviewTask)})`)
  assert.equal(calls,0)
  assert.equal(h.run('practice.value'),null)
})

test('review feedback pauses an already open answer before creating a submission',async t=>{
  let calls=0
  const h=harness(async()=>{calls++;return response({})});t.after(h.dispose)
  h.run(`hub.value.review_queue=[${JSON.stringify(reviewEntry)}];openPractice(${JSON.stringify(review)});answer.value='A'`)
  assert.equal(h.run('reviewUnavailable(practice.value)'),'')
  h.run('hub.value.question_feedback=[{practice_id:12,status:"pending"}]')
  await h.run('submit()')
  assert.equal(calls,0)
  assert.equal(h.run('pending.value'),null)
  assert.equal(h.run('answer.value'),'A')
  assert.match(h.run('error.value'),/核实/)
  h.run('hub.value.question_feedback=[{plan_id:1,question_index:2,practice_id:null,status:"pending"}]')
  assert.match(h.run('reviewUnavailable(practice.value)'),/核实/)
  h.run('hub.value.question_feedback=[]')
  assert.equal(h.run('reviewUnavailable(practice.value)'),'')
})

test('future review is unavailable while unrelated pending feedback does not block a due review',async t=>{
  let calls=0
  const h=harness(async()=>{calls++;return response(review)});t.after(h.dispose)
  h.run(`hub.value.review_queue=[${JSON.stringify({...reviewEntry,is_due:false})}]`)
  await h.run(`startReview(${JSON.stringify(reviewEntry)})`)
  assert.equal(calls,0)
  h.run('hub.value.review_queue[0].is_due=true;hub.value.question_feedback=[{plan_id:9,question_index:2,status:"pending"}]')
  await h.run(`startReview(${JSON.stringify(reviewEntry)})`)
  assert.equal(calls,1)
})

test('review submission refreshes the daily completion and next due date from saved evidence',async t=>{
  const saved={...review,result:{score:1,total_score:1,hint_level:0,answers:[{student_answer:'A'}]}}
  const today={tasks:[{...reviewTask,done:true}]}
  const nextReview={...reviewEntry,due_at:'2026-10-09 16:00:00',is_due:false,streak:1}
  const h=harness(async url=>response(url==='/api/quiz/submit'?saved.result:{wrong:[],sessions:[saved],today,review_queue:[nextReview]}));t.after(h.dispose)
  h.run(`hub.value.review_queue=[${JSON.stringify(reviewEntry)}];openPractice(${JSON.stringify(review)});answer.value='A'`)
  await h.run('submit()')
  assert.equal(h.run('practice.value.result.score'),1)
  assert.equal(h.run('hub.value.today.tasks[0].done'),true)
  assert.equal(h.run('hub.value.review_queue[0].streak'),1)
  assert.equal(h.run('hub.value.review_queue[0].is_due'),false)
  assert.equal(h.events.find(event=>event[0]==='today')[1].tasks[0].done,true)
})
