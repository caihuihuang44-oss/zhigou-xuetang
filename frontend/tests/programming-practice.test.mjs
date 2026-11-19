import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import vm from 'node:vm'
import test from 'node:test'
import {computed,ref,nextTick} from 'vue'
import * as Vue from 'vue'
import {parse,compileScript,compileTemplate} from '@vue/compiler-sfc'
import {webcrypto} from 'node:crypto'
import {compareCodeVersions} from '../src/codeDiff.js'

const source=readFileSync(new URL('../src/ProgrammingPractice.vue',import.meta.url),'utf8')
const script=parse(source).descriptor.scriptSetup.content.replace(/^import .*$/gm,'')
const q={id:'builtin:list-insert',title:'插入',language:'C',question:'编写函数',starter_code:'void f() {\n    /* TODO */\n}',source:'内置训练题'}
const saved=(id=1)=>({id,version:id,question_id:q.id,submission_id:'old',code:'int old;',question:q,reference_answer:'reference',analysis:'analysis',review:null,created_at:'2026-10-06 16:00:00'})
const response=(body,ok=true)=>({ok,json:async()=>body})
const deferred=()=>{let resolve;return {promise:new Promise(done=>{resolve=done}),resolve:value=>resolve(value)}}
function harness(intercept=()=>undefined,options={}){
  let mount,dispose
  const storage=options.storage || new Map(),calls=[],events=[]
  const props={studentId:'1',planId:null,initialQuestionId:'',initialCode:'',initialAttemptId:null,...options.props,request:async(url,init)=>{
    calls.push({url,init});const custom=intercept(url,init);if(custom!==undefined)return custom
    if(url.startsWith('/api/programming/questions'))return response({questions:[q,{...q,id:'builtin:tree-postorder',title:'后序'}]})
    if(url.startsWith('/api/programming/attempts?')){
      const params=new URL(url,'http://local').searchParams,all=(options.attempts || []).filter(item=>item.question_id===params.get('question_id')).sort((a,b)=>b.id-a.id)
      const eligible=all.filter(item=>!params.has('before_id') || item.id<Number(params.get('before_id'))),page=eligible.slice(0,10)
      return response({attempts:page,total:all.length,has_more:eligible.length>10,next_before_id:eligible.length>10?page.at(-1).id:null})
    }
    if(/^\/api\/programming\/attempts\/\d+$/.test(url))return response((options.attempts || []).find(item=>item.id===Number(url.split('/').at(-1))))
    throw Error('Unexpected '+url)
  }}
  const context=vm.createContext({ref,computed,crypto:webcrypto,AbortSignal,compareCodeVersions,
    defineProps:()=>props,defineEmits:()=>((...event)=>events.push(event)),
    onMounted:fn=>{mount=fn},onBeforeUnmount:fn=>{dispose=fn},
    localStorage:{getItem:key=>storage.get(key)||null,setItem:(key,value)=>storage.set(key,value),removeItem:key=>storage.delete(key)}})
  vm.runInContext(script,context)
  return {run:code=>vm.runInContext(code,context),mount:()=>mount(),dispose:()=>dispose(),storage,calls,events}
}

test('coding drafts retain indentation and are isolated by account and question',async t=>{
  const storage=new Map(),a=harness(undefined,{storage});t.after(a.dispose);await a.mount()
  a.run("updateCode('  int x;\\n\\treturn 0;\\n')")
  await a.run("selectQuestion('builtin:tree-postorder')")
  assert.equal(a.run('code.value'),'')
  await a.run("selectQuestion('builtin:list-insert')")
  assert.equal(a.run('code.value'),'  int x;\n\treturn 0;\n')
  const b=harness(undefined,{storage,props:{studentId:'2'}});t.after(b.dispose);await b.mount()
  assert.equal(b.run('code.value'),'')
})

test('failed save freezes exact code and retry keeps submission ID before showing reference',async t=>{
  let fail=true;const bodies=[]
  const h=harness((url,init)=>{
    if(url!='/api/programming/submit')return
    const body=JSON.parse(init.body);bodies.push(body)
    return fail?response({detail:'暂时不可用'},false):response({...saved(),code:body.code,submission_id:body.submission_id})
  });t.after(h.dispose);await h.mount()
  h.run("updateCode('  int answer;\\n')")
  await h.run('submit()')
  assert.equal(h.run('viewing.value'),null)
  assert.match(h.run('error.value'),/草稿保留/)
  h.run("updateCode('changed')")
  assert.equal(h.run('code.value'),'  int answer;\n')
  fail=false;await h.run('submit()')
  assert.deepEqual(bodies[0],bodies[1])
  assert.equal(h.run('viewing.value.reference_answer'),'reference')
  assert.equal(h.run('pending.value'),null)
  assert.equal(h.storage.size,0)
  assert.equal(h.calls.filter(item=>item.url==='/api/quiz/submit').length,0)
})

test('restoring a confirmed submission resolves a pending draft without submitting twice',async t=>{
  const storage=new Map([['eduagent.programming.v1:1:'+q.id,JSON.stringify({code:'int old;',pending:{question_id:q.id,code:'int old;',submission_id:'old'}})]])
  const h=harness(undefined,{storage,attempts:[saved()]});t.after(h.dispose);await h.mount()
  assert.equal(h.run('viewing.value.id'),1)
  assert.equal(h.run('pending.value'),null)
  assert.equal(storage.size,0)
  assert.equal(h.calls.length,2)
})

test('history and refresh keep an active draft and template replacement asks first',async t=>{
  const h=harness(undefined,{attempts:[saved()]});t.after(h.dispose);await h.mount()
  h.run("returnToDraft();updateCode('int mine;');viewAttempt(attempts.value[0]);returnToDraft()")
  assert.equal(h.run('code.value'),'int mine;')
  await h.run('load(true)')
  assert.equal(h.run('code.value'),'int mine;')
  h.run('prepareTemplate()')
  assert.equal(h.run('templateConfirm.value'),true)
  assert.equal(h.run('code.value'),'int mine;')
  h.run('useTemplate()')
  assert.equal(h.run('code.value'),q.starter_code)
})

test('quiz entry carries code only when no existing coding draft would be overwritten',async t=>{
  const h=harness(undefined,{props:{initialQuestionId:q.id,initialCode:'int quiz;'}});t.after(h.dispose);await h.mount()
  assert.equal(h.run('code.value'),'int quiz;')
  h.run("updateCode('int modified;')")
  const next=harness(undefined,{storage:h.storage,props:{initialQuestionId:q.id,initialCode:'int quiz;'}});t.after(next.dispose);await next.mount()
  assert.equal(next.run('code.value'),'int modified;')
  assert.match(next.run('notice.value'),/原有代码仍保留/)
})

test('AI failure preserves submitted code and retry updates only its feedback',async t=>{
  let fail=true
  const h=harness(url=>url.endsWith('/review')?(fail?response({detail:'服务暂不可用'},false):response({...saved(),review:'静态分析建议'})):undefined,{attempts:[saved()]});t.after(h.dispose);await h.mount()
  await h.run('review()')
  assert.equal(h.run('viewing.value.code'),'int old;')
  assert.match(h.run('error.value'),/代码已保存/)
  fail=false;await h.run('review()')
  assert.equal(h.run('viewing.value.review'),'静态分析建议')
  await h.run('review()')
  assert.equal(h.calls.filter(item=>item.url.endsWith('/review')).length,2)
  assert.equal(h.run("formatTime('2026-10-06 16:00:00')"),'2026-10-07 00:00')
})

test('pending feedback blocks save and review while keeping readable saved code',async t=>{
  const h=harness(url=>url.startsWith('/api/programming/questions')?response({questions:[{...q,feedback_pending:true}]}):undefined,{attempts:[{...saved(),feedback_pending:true}]});t.after(h.dispose);await h.mount()
  await h.run('review()');h.run('returnToDraft()');await h.run('submit()')
  assert.equal(h.run('code.value'),'int old;')
  assert.equal(h.calls.length,2)
})

test('late catalog and save responses cannot repopulate an unmounted account',async()=>{
  const wait=deferred(),h=harness(url=>url.startsWith('/api/programming/questions')?wait.promise:undefined)
  const pending=h.mount();h.dispose();wait.resolve(response({questions:[q]}));await pending
  assert.equal(h.run('questions.value.length'),0)
  const saveWait=deferred(),writer=harness(url=>url==='/api/programming/submit'?saveWait.promise:undefined)
  await writer.mount();writer.run("updateCode('int mine;')")
  const saving=writer.run('submit()');writer.dispose();saveWait.resolve(response(saved()));await saving
  assert.equal(writer.run('viewing.value'),null)
  assert.equal(writer.events.length,0)
  assert.equal(writer.storage.size,1)
})

test('code editor inserts indentation at cursor and preserves untouched code',async()=>{
  const editorScript=parse(readFileSync(new URL('../src/CodeEditor.vue',import.meta.url),'utf8')).descriptor.scriptSetup.content.replace(/^import .*$/gm,'')
  const emitted=[],props={modelValue:'if (x) {\n}',disabled:false}
  const ctx=vm.createContext({computed,ref,nextTick,defineProps:()=>props,defineEmits:()=>((_,value)=>emitted.push(value))})
  vm.runInContext(editorScript,ctx)
  let cursor
  ctx.event={key:'Enter',preventDefault(){},target:{value:'if (x) {\n}',selectionStart:8,selectionEnd:8,setSelectionRange(a,b){cursor=[a,b]}}}
  await vm.runInContext('editKey(event)',ctx)
  assert.equal(emitted[0],'if (x) {\n    \n}')
  assert.deepEqual(cursor,[13,13])
  props.disabled=true
  await vm.runInContext('editKey(event)',ctx)
  assert.equal(emitted.length,1)
})

test('per-question pagination and comparison preserve the active draft',async t=>{
  const attempts=Array.from({length:24},(_,i)=>({...saved(i+1),code:'int version'+(i+1)+';'}))
  const h=harness(undefined,{attempts});t.after(h.dispose);await h.mount()
  assert.equal(h.run('attempts.value.length'),10)
  assert.equal(h.run('historyTotal.value'),24)
  h.run("returnToDraft();updateCode('  int draft;\\n')")
  await h.run('loadMore()');await h.run('loadMore()')
  assert.equal(h.run('attempts.value.length'),24)
  assert.equal(h.run('historyMore.value'),false)
  assert.equal(h.run('new Set(attempts.value.map(item=>item.id)).size'),24)
  h.run('compareOld.value=1;compareNew.value=24')
  assert.equal(h.run('comparison.value.added'),1)
  assert.equal(h.run('comparison.value.removed'),1)
  assert.equal(h.run('code.value'),'  int draft;\n')
  assert.equal(h.run('viewing.value'),null)
  h.run('viewAttempt(attempts.value.at(-1));returnToDraft()')
  assert.equal(h.run('code.value'),'  int draft;\n')
})

test('late pages from another question cannot replace the current question or draft',async t=>{
  const pending=deferred();let loadingMore=false
  const h=harness(url=>loadingMore && url.includes('before_id=')?pending.promise:undefined,{attempts:Array.from({length:15},(_,i)=>saved(i+1))})
  t.after(h.dispose);await h.mount();h.run("returnToDraft();updateCode('int myList;')")
  loadingMore=true;const page=h.run('loadMore()')
  await h.run("selectQuestion('builtin:tree-postorder')")
  h.run("updateCode('int myTree;')")
  pending.resolve(response({attempts:[saved(2)],total:15,has_more:false}));await page
  assert.equal(h.run('selectedId.value'),'builtin:tree-postorder')
  assert.equal(h.run('attempts.value.length'),0)
  assert.equal(h.run('code.value'),'int myTree;')
  await h.run("selectQuestion('builtin:list-insert')")
  assert.equal(h.run('code.value'),'int myList;')
})

test('a failed history load preserves the draft and blocks saves until retry',async t=>{
  let fail=true
  const storage=new Map([['eduagent.programming.v1:1:'+q.id,JSON.stringify({code:'int safe;'})]])
  const h=harness(url=>url.startsWith('/api/programming/attempts?') && fail?response({detail:'读取失败'},false):undefined,{storage})
  t.after(h.dispose);await h.mount()
  assert.equal(h.run('code.value'),'int safe;')
  assert.equal(h.run('historyReady.value'),false)
  await h.run('submit()')
  assert.equal(h.calls.filter(call=>call.url.endsWith('/submit')).length,0)
  fail=false;await h.run('load(true)')
  assert.equal(h.run('historyReady.value'),true)
  assert.equal(h.run('code.value'),'int safe;')
})

test('completed daily task opens its saved version beyond page one without discarding a draft',async t=>{
  const storage=new Map([['eduagent.programming.v1:1:'+q.id,JSON.stringify({code:'int working;'})]])
  const h=harness(undefined,{storage,attempts:Array.from({length:22},(_,i)=>saved(i+1)),props:{initialQuestionId:q.id,initialAttemptId:1}})
  t.after(h.dispose);await h.mount()
  assert.equal(h.run('viewing.value.id'),1)
  assert.equal(h.run('historyTotal.value'),22)
  assert.equal(h.run('attempts.value.length'),11)
  h.run('returnToDraft()')
  assert.equal(h.run('code.value'),'int working;')
  assert.equal(h.run('hasDraft.value'),true)
})

test('completed daily task rejects a saved record from another question',async t=>{
  const h=harness(url=>url==='/api/programming/attempts/1'?response({...saved(),question_id:'builtin:tree-postorder'}):undefined,{props:{initialQuestionId:q.id,initialAttemptId:1}})
  t.after(h.dispose);await h.mount()
  assert.equal(h.run('viewing.value'),null)
  assert.match(h.run('error.value'),/不属于当前编程题/)
})

test('an older pagination response cannot reduce the total after a new version saves',async t=>{
  const wait=deferred()
  const h=harness((url,init)=>{
    if(url.includes('before_id='))return wait.promise
    if(url==='/api/programming/submit')return response({...saved(12),code:JSON.parse(init.body).code})
  },{attempts:Array.from({length:11},(_,i)=>saved(i+1))})
  t.after(h.dispose);await h.mount();h.run("returnToDraft();updateCode('int newVersion;')")
  const page=h.run('loadMore()');await h.run('submit()')
  wait.resolve(response({attempts:[saved(1)],total:11,has_more:false,next_before_id:null}));await page
  assert.equal(h.run('historyTotal.value'),12)
  assert.equal(h.run('attempts.value.length'),12)
  assert.equal(h.run('viewing.value.id'),12)
  assert.equal(h.run('viewing.value.code'),'int newVersion;')
})

const stages=['completion','debug','implementation'].map((stage,i)=>({...q,id:stage==='implementation'?q.id:'training:list-insert:'+stage,
  topic_id:'list-insert',stage,stage_order:i+1,stage_label:stage,starter_code:'void exercise_'+stage+'(){}',submission_count:0}))

test('staged training starts from completion and keeps each stage draft separate',async t=>{
  const h=harness(url=>url.startsWith('/api/programming/questions')?response({questions:stages.map(item=>({...item}))}):undefined)
  t.after(h.dispose);await h.mount()
  assert.equal(h.run('selectedId.value'),stages[0].id)
  assert.equal(h.run('code.value'),stages[0].starter_code)
  h.run("updateCode('int completionWork;')")
  await h.run("selectQuestion('training:list-insert:debug')")
  assert.equal(h.run('code.value'),stages[1].starter_code)
  h.run("updateCode('int debuggingWork;')")
  await h.run("selectQuestion('training:list-insert:completion')")
  assert.equal(h.run('code.value'),'int completionWork;')
  assert.equal(h.run('trainingStages.value.length'),3)
  h.run('running.value=true')
  await h.run("selectQuestion('builtin:list-insert')")
  assert.equal(h.run('selectedId.value'),stages[0].id)
})

test('a saved stage version restores before any starter draft is created',async t=>{
  const attempt={...saved(),question_id:stages[0].id,question:stages[0],code:'int savedStage;'}
  const h=harness(url=>url.startsWith('/api/programming/questions')?response({questions:stages}):undefined,{attempts:[attempt]})
  t.after(h.dispose);await h.mount()
  assert.equal(h.run('viewing.value.code'),'int savedStage;')
  assert.equal(h.storage.size,0)
  assert.equal(h.run('hasDraft.value'),false)
})

test('successful stage saving updates only that stages submitted count',async t=>{
  const h=harness((url,init)=>{
    if(url.startsWith('/api/programming/questions'))return response({questions:stages.map(item=>({...item}))})
    if(url==='/api/programming/submit')return response({...saved(),question_id:stages[0].id,question:stages[0],code:JSON.parse(init.body).code})
  });t.after(h.dispose);await h.mount()
  await h.run('submit()')
  assert.equal(h.run('trainingStages.value[0].submission_count'),1)
  assert.equal(h.run('trainingStages.value[1].submission_count'),0)
  assert.equal(h.events.filter(event=>event[0]==='updated').length,1)
})

const example=(name)=>({input:'input '+name,output:'output '+name,explanation:'explanation '+name})

test('example pages stay within bounds and changing exercises restores their own drafts',async t=>{
  const catalog=[{...q,examples:[example('first'),example('second'),example('third')]},
    {...q,id:'builtin:tree-postorder',examples:[example('only')]},{...q,id:'builtin:no-examples'}]
  const h=harness(url=>url.startsWith('/api/programming/questions')?response({questions:catalog}):undefined)
  t.after(h.dispose);await h.mount()
  h.run("updateCode('  int listDraft;\\n');problemTab.value='examples';changeExample(-1)")
  assert.equal(h.run('activeExample.value.input'),'input first')
  h.run('changeExample(1)')
  assert.equal(h.run('activeExample.value.output'),'output second')
  h.run('changeExample(1);changeExample(1)')
  assert.equal(h.run('examplePage.value'),2)
  assert.equal(h.run('activeExample.value.input'),'input third')
  h.run("workbenchTab.value='history'")
  await h.run("selectQuestion('builtin:tree-postorder')")
  assert.equal(h.run('problemTab.value'),'description')
  assert.equal(h.run('workbenchTab.value'),'code')
  assert.equal(h.run('examplePage.value'),0)
  h.run("updateCode('int treeDraft;');changeExample(1);changeExample(-1)")
  assert.equal(h.run('activeExample.value.input'),'input only')
  await h.run("selectQuestion('builtin:no-examples')")
  h.run('changeExample(-1);changeExample(1)')
  assert.equal(h.run('examplePage.value'),0)
  assert.equal(h.run('activeExample.value'),undefined)
  await h.run("selectQuestion('builtin:list-insert')")
  assert.equal(h.run('code.value'),'  int listDraft;\n')
  assert.equal(h.run('activeExample.value.input'),'input first')
  await h.run("selectQuestion('builtin:tree-postorder')")
  assert.equal(h.run('code.value'),'int treeDraft;')
})

test('saved question examples and current examples switch independently without replacing the draft',async t=>{
  let current={...q,examples:[example('current 1'),example('current 2'),example('current 3')]}
  const old={...saved(),question:{...q,examples:[example('saved 1'),example('saved 2')]}}
  const h=harness(url=>url.startsWith('/api/programming/questions')?response({questions:[current]}):undefined,{attempts:[old]})
  t.after(h.dispose);await h.mount()
  h.run("returnToDraft();updateCode('int unfinished;');problemTab.value='examples';changeExample(1);changeExample(1);workbenchTab.value='history'")
  assert.equal(h.run('activeExample.value.input'),'input current 3')
  h.run('viewAttempt(attempts.value[0])')
  assert.equal(h.run('activeExample.value.input'),'input saved 1')
  assert.equal(h.run('workbenchTab.value'),'code')
  h.run("changeExample(1);workbenchTab.value='review';returnToDraft()")
  assert.equal(h.run('activeExample.value.input'),'input current 1')
  assert.equal(h.run('workbenchTab.value'),'code')
  assert.equal(h.run('code.value'),'int unfinished;')
  h.run('changeExample(1);changeExample(1)')
  current={...current,examples:[example('updated only')]}
  await h.run('load(true)')
  assert.equal(h.run('activeExample.value.input'),'input updated only')
  assert.equal(h.run('examplePage.value'),0)
  assert.equal(h.run('code.value'),'int unfinished;')
})

// Render the real template with an in-memory Vue host so lifecycle regressions
// (for example destroying the run panel when switching tabs) are observable.
function mountTemplate(h,components){
  const descriptor=parse(source).descriptor
  const imports=new Set(['CodeEditor','CodeReviewPanel','CodeRunPanel','ref','computed','onMounted','onBeforeUnmount','compareCodeVersions'])
  const bindings=Object.entries(compileScript(descriptor,{id:'programming-layout-test'}).bindings)
    .filter(([name,kind])=>kind!=='props' && !imports.has(name)).map(([name])=>name)
  const compiled=compileTemplate({source:descriptor.template.content,id:'programming-layout-test'})
  assert.deepEqual(compiled.errors,[])
  const renderCode=compiled.code.replace(/import \{([^}]+)\} from "vue"/g,(_,names)=>'const {'+names.replace(/\bas\b/g,':')+'}=Vue')
    .replace('export function render','function render')
  const render=vm.runInNewContext(renderCode+'\nrender',{Vue})
  const node=(type,text='')=>({type,text,children:[],parent:null,props:{},style:{display:''}})
  const detach=child=>{if(child.parent){const siblings=child.parent.children;siblings.splice(siblings.indexOf(child),1);child.parent=null}}
  const renderer=Vue.createRenderer({
    createElement:tag=>node(tag),createText:text=>node('#text',text),createComment:text=>node('#comment',text),
    setText:(element,text)=>{element.text=text},setElementText:(element,text)=>{element.children=[];element.text=text},
    patchProp:(element,key,old,value)=>{element.props[key]=value},
    insert:(child,parent,anchor)=>{detach(child);parent.children.splice(anchor?parent.children.indexOf(anchor):parent.children.length,0,child);child.parent=parent},
    remove:detach,parentNode:element=>element.parent,nextSibling:element=>element.parent?.children[element.parent.children.indexOf(element)+1] || null,
  })
  const root=node('root'),app=renderer.createApp({components,setup:()=>h.run('({'+bindings.join(',')+'})'),render})
  app.mount(root)
  const find=(predicate,element=root)=>predicate(element)?element:element.children.map(child=>find(predicate,child)).find(Boolean)
  return {root,find,unmount:()=>app.unmount(),clickTab:id=>{const button=find(element=>element.type==='button' && element.props['aria-controls']===id);assert.ok(button,'missing tab '+id);button.props.onClick()}}
}

test('rendered workbench tabs retain draft editor and an in-flight run while version changes stay blocked',async t=>{
  const h=harness(undefined,{attempts:[saved()]});t.after(h.dispose);await h.mount()
  h.run("returnToDraft();updateCode('  int keepMyDraft;\\n');viewAttempt(attempts.value[0])")
  const lifecycle={editorMounted:0,editorUnmounted:0,runMounted:0,runUnmounted:0}
  let reportBusy
  const ui=mountTemplate(h,{
    CodeEditor:{setup(){Vue.onMounted(()=>{lifecycle.editorMounted++});Vue.onBeforeUnmount(()=>{lifecycle.editorUnmounted++});return ()=>Vue.h('textarea')}},
    CodeRunPanel:{emits:['busy','updated'],setup(props,{emit}){reportBusy=value=>emit('busy',value);Vue.onMounted(()=>{lifecycle.runMounted++});Vue.onBeforeUnmount(()=>{lifecycle.runUnmounted++;reportBusy(false)});return ()=>Vue.h('div','run panel')}},
    CodeReviewPanel:{render:()=>Vue.h('div','review panel')},
  });t.after(ui.unmount)
  reportBusy(true)
  for(const tab of ['run','review','history','code']){
    ui.clickTab('workbench-'+tab);await nextTick()
    assert.equal(h.run('workbenchTab.value'),tab)
    assert.equal(h.run('running.value'),true)
    assert.equal(h.run('code.value'),'  int keepMyDraft;\n')
    assert.equal(ui.find(element=>element.props.id==='workbench-'+tab).style.display,'')
  }
  assert.deepEqual(lifecycle,{editorMounted:1,editorUnmounted:0,runMounted:1,runUnmounted:0})
  h.run('returnToDraft()');await h.run("selectQuestion('builtin:tree-postorder')")
  assert.equal(h.run('viewing.value.id'),1)
  assert.equal(h.run('selectedId.value'),q.id)
  reportBusy(false);h.run('returnToDraft()');await nextTick()
  assert.equal(h.run('viewing.value'),null)
  assert.equal(h.run('code.value'),'  int keepMyDraft;\n')
  assert.equal(h.run('workbenchTab.value'),'code')
})
