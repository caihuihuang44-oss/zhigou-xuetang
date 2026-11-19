import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'
import { webcrypto } from 'node:crypto'
import test from 'node:test'
import { computed, nextTick, ref } from 'vue'
import { parse } from '@vue/compiler-sfc'

// Exercise the actual component logic with controllable network/voice timing.
// No real accounts, database writes or model requests are needed.
const { descriptor } = parse(readFileSync(new URL('../src/App.vue', import.meta.url), 'utf8'))
const script = descriptor.scriptSetup.content.replace(/^import (AnimationPlayer|LearningCoach|QuestionSupport|ServiceStatus|CodeEditor|ProgrammingPractice).*$/gm, '').replace(/^import .* from 'vue'\s*$/m, '')
const response = (data, ok = true, status = ok ? 200 : 500) => ({ ok, status, json: async () => data })
function deferred() {
  let resolve, reject
  const promise = new Promise((yes, no) => { resolve = yes; reject = no })
  return { promise, resolve, reject }
}

function harness({ session = {}, handler } = {}) {
  const calls = []
  const storage = new Map()
  const sessionStorage = new Map(Object.entries(session))
  let intercept = handler || (() => undefined)
  let dispose
  const context = vm.createContext({
    localStorage: {getItem:key=>storage.get(key) ?? null,setItem:(key,value)=>storage.set(key,value),removeItem:key=>storage.delete(key)},
    sessionStorage: {getItem:key=>sessionStorage.get(key) ?? null,setItem:(key,value)=>sessionStorage.set(key,String(value)),removeItem:key=>sessionStorage.delete(key)},
    ref, computed, nextTick, onBeforeUnmount: fn => { dispose = fn },
    TextDecoder, AbortController, AbortSignal, DOMException, Headers, console, crypto: webcrypto,
    setTimeout, clearTimeout, setInterval, clearInterval,
    window: { scrollTo() {} },
    fetch: async (url, options) => {
      calls.push({ url, options })
      const intercepted = intercept(url, options)
      if (intercepted !== undefined) return intercepted
      if (url === '/api/login') {
        const { username } = JSON.parse(options.body)
        return response({ student_id: username, access_token: `token-${username}` })
      }
      if (url.startsWith('/api/student/')) return response({})
      throw new Error(`Unexpected request: ${url}`)
    }
  })
  vm.runInContext(script, context)
  const run = code => vm.runInContext(code, context)
  return { calls, context, run, sessionStorage, dispose: () => dispose(), intercept: fn => { intercept = fn } }
}
async function login(h, name) {
  await h.run(`loginForm.value = { username: '${name}', password: 'password' }; login()`)
}
async function switchAccount(h) {
  h.run('logout()')
  await login(h, 'B')
}
const tick = () => new Promise(resolve => setImmediate(resolve))

test('older same-account history response cannot undo newer progress or assessment',async t=>{
  const h=harness();t.after(h.dispose);await login(h,'A')
  const pending=deferred();let first=true
  h.intercept(url=>{
    if(url!=='/api/student/A')return
    if(first){first=false;return pending.promise}
    return response({today:{day:'2026-10-06',tasks:[{done:true}]},profile_evolution:{version:2,topics:[]}})
  })
  const old=h.run('loadStudentHistory()')
  await h.run('loadStudentHistory()')
  pending.resolve(response({today:{day:'2026-10-06',tasks:[{done:false}]},profile_evolution:{version:1,topics:[]}}));await old
  assert.equal(h.run('todayLearning.value.tasks[0].done'),true)
  assert.equal(h.run('profileEvolution.value.version'),2)
})

test('history refresh preserves an active tutor conversation, draft and pending reply',async t=>{
  const h=harness();t.after(h.dispose);await login(h,'A')
  const pending=deferred()
  h.intercept(url=>url==='/api/agent/tutor-chat' ? pending.promise : url==='/api/student/A' ? response({conversations:[{id:99,messages:[{sender:'ai',message:'old response'}]}]}) : undefined)
  const task=h.run("tutorConversationId.value=7;tutorInput.value='new question';sendTutorQuestion()")
  h.run("tutorInput.value='draft for later'")
  await h.run('loadStudentHistory()')
  assert.equal(h.run('tutorConversationId.value'),7)
  assert.equal(h.run('tutorInput.value'),'draft for later')
  assert.equal(h.run('tutorMessages.value.some(item=>item.pending)'),true)
  pending.resolve(response({code:200,conversation_id:7,data:{answer:'fresh answer'}}));await task
  assert.equal(h.run('tutorMessages.value.at(-1).content'),'fresh answer')
  assert.equal(h.run('tutorPendingRequests.value.length'),0)
})

test('tutor retries the frozen payload once after account restoration and preserves source metadata',async t=>{
  const h=harness();t.after(h.dispose);await login(h,'A')
  const sent=[];let fail=true
  const messages=[{sender:'user',message:'why'},{sender:'ai',message:'saved answer',sources:[{filename:'list.md',chunk_id:'1'}]}]
  h.intercept((url,options)=>{
    if(url==='/api/agent/tutor-chat'){sent.push(JSON.parse(options.body));return fail ? response({detail:'temporary'},false) : response({code:200,conversation_id:8,data:{answer:'saved answer'}})}
    if(url==='/api/tutor/history/8')return response({data:messages})
  })
  await h.run("tutorInput.value='why';sendTutorQuestion()")
  assert.equal(h.run('tutorPendingRequests.value.length'),1)
  assert.equal(h.run('!!tutorMessages.value.at(-1).retryId'),true)
  await switchAccount(h)
  assert.equal(h.run('tutorPendingRequests.value.length'),0)
  h.run('logout()');await login(h,'A')
  assert.equal(h.run('tutorPendingRequests.value.length'),1)
  fail=false
  h.run("result.value={profile:{changed:true}};newTutorConversation()")
  await h.run('retryTutorQuestion(tutorPendingRequests.value[0].request.request_id)')
  assert.deepEqual(sent[0],sent[1])
  assert.equal(h.run('tutorPendingRequests.value.length'),0)
  assert.equal(h.run('tutorMessages.value.filter(item=>item.role==="user").length'),1)
  assert.equal(h.run('tutorMessages.value.at(-1).sources[0]'),'list.md · 1')
})

test('selecting an older tutor session restores its messages and starts new chat separately',async t=>{
  const h=harness();t.after(h.dispose);await login(h,'A')
  h.intercept(url=>url==='/api/tutor/history/4' ? response({data:[{sender:'user',message:'old question'},{sender:'ai',message:'old answer',sources:[{filename:'tree.md'}]}]}) : undefined)
  await h.run('openTutorConversation(4)')
  assert.equal(h.run('tutorConversationId.value'),4)
  assert.equal(h.run('buildTutorRequestPayload("followup").conversation_id'),4)
  assert.equal(h.run('tutorMessages.value.at(-1).sources[0]'),'tree.md')
  h.run('newTutorConversation()')
  assert.equal(h.run('tutorConversationId.value'),null)
  assert.equal(h.run('tutorMessages.value.length'),1)
})

test('late historical conversation response cannot repopulate another account',async t=>{
  const h=harness();t.after(h.dispose);await login(h,'A')
  const pending=deferred()
  h.intercept(url=>url==='/api/tutor/history/4' ? pending.promise : undefined)
  const task=h.run('openTutorConversation(4)')
  await switchAccount(h)
  pending.resolve(response({data:[{sender:'ai',message:'private'}]}));await task
  assert.equal(h.run('tutorConversationId.value'),null)
  assert.equal(h.run('tutorMessages.value.some(item=>item.content==="private")'),false)
  assert.equal(h.run('tutorRestoring.value'),false)
})

test('header progress reflects server daily tasks and never infers completion from a plan', t=>{
  const h=harness();t.after(h.dispose)
  h.run("connectionStatus.value={state:'online',day:'2026-10-06'};result.value={plan_id:3}")
  assert.equal(h.run('dailyProgressLabel.value'),'待同步')
  h.run("todayLearning.value={day:'2026-10-06',tasks:[{done:true},{done:false}]}")
  assert.equal(h.run('dailyProgressLabel.value'),'1/2')
  h.run("todayLearning.value.day='2026-10-05'")
  assert.equal(h.run('dailyProgressLabel.value'),'待同步')
  h.run('resetAccountState()')
  assert.equal(h.run('todayLearning.value'),null)
})

test('knowledge network uses saved graded evidence including zero and excludes unrelated topics',t=>{
  const h=harness();t.after(h.dispose)
  h.run(`result.value={profile:{},diagnosis:{diagnosis:[{knowledge_point:'链表',priority:'高'}]},resources:{}}`)
  assert.match(h.run("knowledgeGraphNodes.value.find(node=>node.key==='linked-list').masteryText"),/待评估/)
  h.run(`studentHistory.value.profile_evolution={topics:[{name:'链表插入删除',latest:{total:2,correct:0}},{name:'二叉树遍历',latest:{total:1,correct:1}},{name:'栈',latest:null}]}`)
  assert.equal(h.run("knowledgeGraphNodes.value.find(node=>node.key==='linked-list').masteryText"),'0%（答对 0/2 题）')
  assert.equal(h.run("knowledgeGraphNodes.value.find(node=>node.key==='binary-tree').masteryText"),'100%（答对 1/1 题）')
  assert.match(h.run("knowledgeGraphNodes.value.find(node=>node.key==='stack').masteryText"),/待评估/)
})

test('request-specific timeout signal keeps account cancellation working',async t=>{
  const h=harness();t.after(h.dispose);await login(h,'A')
  const pending=deferred()
  h.intercept(url=>url==='/api/health' ? pending.promise : undefined)
  const task=h.run("globalThis.timeoutController=new AbortController();apiFetch('/api/health',{signal:timeoutController.signal})")
  const sent=h.calls.at(-1).options.signal
  h.run('timeoutController.abort()')
  assert.equal(sent.aborted,true)
  assert.equal(h.run('accountController.signal.aborted'),false)
  pending.resolve(response({status:'ok'}));await task
})

test('question feedback refresh updates visible grades and radar from the same saved evidence', async t => {
  const h=harness();t.after(h.dispose);await login(h,'A')
  h.run(`result.value={plan_id:5,resources:{quiz:{questions:[{}]}}};quizSubmitted.value=true;quizGrading.value={attempt_id:12,total_score:1,answers:[]}`)
  const masked={attempt_id:12,total_score:0,score:0,score_percent:null,answers:[{question_index:0,gradable:false,is_correct:null,review_pending:true}]}
  h.intercept(url=>url.startsWith('/api/student/') ? response({
    question_feedback:[{plan_id:5,practice_id:0,question_index:0,status:'pending'}],
    quiz_history:[{id:12,plan_id:5,result_json:JSON.stringify(masked)}],
    profile_evolution:{version:1,topics:[{name:'链表',latest:null,previous:null}],review_points:[]}
  }) : undefined)
  await h.run('refreshQuestionFeedback()')
  assert.equal(h.run('quizGrading.value.total_score'),0)
  assert.equal(h.run('quizGrading.value.answers[0].review_pending'),true)
  assert.equal(h.run('profileRadarAxes.value[0].score'),null)
  assert.equal(h.run('studentHistory.value.question_feedback.length'),1)
})

test('switching to an account without history clears private state and aborts requests', async t => {
  const h = harness(); t.after(h.dispose)
  await login(h, 'A')
  const oldSignal = h.run('accountController.signal')
  h.run(`
    tutorMessages.value = [{content: 'private chat'}]; tutorInput.value = 'private draft';
    message.value = 'private learning input'; quizAttempts.value = [{score: 90}];
    selectedQuizAnswers.value = {0: 'private answer'}; quizSubmitted.value = true;
    completedResourceKeys.value = ['quiz']; generatedArtifacts.value = [{title: 'private'}];
    result.value = {profile: {name: 'A'}}; accountProfile.value = {name: 'A'};
    error.value = 'private error'; artifactLoading.value = 'slides'; tutorLoading.value = true;
    registerForm.value.password = 'private password';
  `)
  await switchAccount(h)
  assert.equal(oldSignal.aborted, true)
  assert.equal(h.run('currentUser.value.id'), 'B')
  assert.equal(h.run('tutorMessages.value.length'), 1)
  assert.equal(h.run('tutorMessages.value[0].content.includes("private")'), false)
  for (const expr of ['tutorInput.value', 'error.value', 'artifactLoading.value', 'registerForm.value.password', 'loginForm.value.password']) {
    assert.equal(h.run(expr), '')
  }
  for (const expr of ['quizAttempts.value.length', 'generatedArtifacts.value.length', 'completedResourceKeys.value.length', 'Object.keys(selectedQuizAnswers.value).length']) {
    assert.equal(h.run(expr), 0)
  }
  assert.equal(h.run('result.value'), null)
  assert.equal(h.run('accountProfile.value'), null)
  assert.equal(h.run('quizSubmitted.value || tutorLoading.value'), false)
  assert.equal(h.run('message.value.includes("private")'), false)
})

test('late history body cannot replace the new account profile or messages', async t => {
  const h = harness(); t.after(h.dispose)
  await login(h, 'A')
  const body = deferred()
  h.intercept(url => url === '/api/student/A' ? { ok: true, json: () => body.promise } : undefined)
  const pending = h.run('loadStudentHistory()')
  await tick()
  await switchAccount(h)
  body.resolve({ profile: {name:'A'}, conversations: [{id:1,messages:[{message:'private'}]}] })
  await pending
  assert.equal(h.run('accountProfile.value'), null)
  assert.equal(h.run('tutorMessages.value.length'), 1)
  assert.equal(h.run('tutorConversationId.value'), null)
})

for (const scenario of [
  { name: 'plan', route: '/api/agent/full-generate', start: 'generatePlan()', payload: {code:200,data:{profile:{name:'A'},plan:'private'}}, busy: 'loading.value' },
  { name: 'artifact', route: '/api/resources/ppt', start: "result.value={plan:'A'}; generateArtifact('slides')", payload: {resource_id:12,title:'private'}, busy: 'artifactLoading.value' },
  { name: 'chat', route: '/api/agent/tutor-chat', start: "tutorInput.value='question'; sendTutorQuestion()", payload: {code:200,conversation_id:12,data:{answer:'private'}}, busy: 'tutorLoading.value' }
]) {
  for (const fail of [false, true]) test(`late ${scenario.name} ${fail ? 'failure' : 'success'} is ignored after switching accounts`, async t => {
    const h = harness(); t.after(h.dispose)
    await login(h, 'A')
    const pendingResponse = deferred()
    h.intercept(url => url === scenario.route ? pendingResponse.promise : undefined)
    const pending = h.run(scenario.start)
    await switchAccount(h)
    // A's finally handler must not turn off B's in-flight indicator.
    h.run(`${scenario.busy} = ${scenario.busy === 'artifactLoading.value' ? "'animation'" : 'true'}`)
    const callsBefore = h.calls.length
    if (fail) pendingResponse.reject(new Error('old account failure'))
    else pendingResponse.resolve(response(scenario.payload))
    await pending
    assert.equal(h.run('result.value'), null)
    assert.equal(h.run('generatedArtifacts.value.length'), 0)
    assert.equal(h.run('tutorMessages.value.length'), 1)
    assert.equal(h.run('tutorConversationId.value'), null)
    assert.equal(h.run('error.value'), '')
    assert.ok(h.run(scenario.busy))
    assert.equal(h.calls.length, callsBefore)
  })
}

test('old quiz submission cannot send follow-up answers using the next account', async t => {
  const h = harness(); t.after(h.dispose)
  await login(h, 'A')
  const pendingResponse = deferred()
  h.intercept(url => url === '/api/quiz/submit' ? pendingResponse.promise : undefined)
  const pending = h.run(`result.value={plan_id:1,resources:{quiz:[{question:'q',answer:'A'}]}}; submitQuiz()`)
  await switchAccount(h)
  pendingResponse.resolve(response({attempt_id:17}))
  await pending
  assert.equal(h.calls.some(c => c.url === '/api/quiz/answer' || c.url === '/api/learning/reflect'), false)
  assert.equal(h.run('quizAttempts.value.length'), 0)
})

test('a delayed login response cannot log the user back into the previous account', async t => {
  const h = harness(); t.after(h.dispose)
  const body = deferred()
  h.intercept((url, options) => url === '/api/login' && JSON.parse(options.body).username === 'A'
    ? {ok:true,json:() => body.promise} : undefined)
  const pending = login(h, 'A')
  await tick()
  await switchAccount(h)
  body.resolve({student_id:'A',access_token:'token-A'})
  await pending
  assert.equal(h.run('currentUser.value.id'), 'B')
  assert.equal(h.run('accessToken.value'), 'token-B')
})

test('logout aborts voice recognition and ignores already queued callbacks', async t => {
  const h = harness(); t.after(h.dispose)
  await login(h, 'A')
  let aborted = 0
  h.context.window.SpeechRecognition = class { abort() { aborted++ } }
  h.run('recognition=initVoiceRecognition(); tutorRecognition=initTutorVoiceRecognition()')
  const callbacks = h.run('[recognition.onresult,tutorRecognition.onresult,recognition.onend,tutorRecognition.onend]')
  await switchAccount(h)
  for (const callback of callbacks) callback({resultIndex:0,results:[Object.assign([{transcript:'private voice'}],{isFinal:true})]})
  assert.equal(aborted, 2)
  assert.equal(h.run('message.value.includes("private")'), false)
  assert.equal(h.run('tutorInput.value'), '')
  assert.equal(h.run('isRecording.value || tutorIsRecording.value'), false)
})

const savedPlan = id => ({id, title:`Plan ${id}`, data:{
  profile:{learning_goal:`Goal ${id}`}, plan:`Full plan ${id}`, diagnosis:{diagnosis:[{knowledge_point:'list'}]},
  resources:{doc:'lecture',mindmap:'map',code:'code',reading:'reading',quiz:{questions:[{question:'q',answer:'A'}]}},
  knowledge_sources:[{filename:'source.md'}],verify:{passed:true}
}})

test('login restores all generated sections and only the matching plan resources', async t => {
  const h = harness(); t.after(h.dispose)
  h.intercept(url => url.startsWith('/api/student/') ? response({
    profile:{learning_goal:'Current goal'}, latest_plan:savedPlan(2), plans:[{id:2},{id:1}],
    tasks:[{title:'reflection',description:'Not a full plan'}],
    progress:[{plan_id:1,resource_name:'quiz',completed:1},{plan_id:2,resource_name:'case',completed:1}],
    generated_resources:[{id:1,plan_id:1},{id:2,plan_id:2}]
  }) : undefined)
  await login(h, 'A')
  assert.equal(h.run('result.value.plan'), 'Full plan 2')
  assert.equal(h.run('Boolean(result.value.restored)'), false)
  for (const key of ['doc','mindmap','quiz','code','reading']) assert.ok(h.run(`result.value.resources.${key}`))
  assert.equal(h.run('result.value.verify.passed'), true)
  assert.equal(h.run('result.value.knowledge_sources.length'), 1)
  assert.equal(h.run('completedResourceKeys.value.join()'), 'case')
  assert.equal(h.run('generatedArtifacts.value[0].id'), 2)
  assert.equal(h.run('accountProfile.value.learning_goal'), 'Current goal')
})

test('opening an older plan resets quiz state without overwriting the current account profile', async t => {
  const h = harness(); t.after(h.dispose)
  await login(h, 'A')
  h.run(`accountProfile.value={learning_goal:'Current'}; selectedQuizAnswers.value={0:'B'}; quizSubmitted.value=true`)
  h.intercept(url => url === '/api/plans/1' ? response({plan:savedPlan(1)}) : undefined)
  await h.run('openSavedPlan(1)')
  assert.equal(h.run('result.value.plan_id'), 1)
  assert.equal(h.run('Object.keys(selectedQuizAnswers.value).length'), 0)
  assert.equal(h.run('quizSubmitted.value'), false)
  assert.equal(h.run('accountProfile.value.learning_goal'), 'Current')
  assert.equal(h.run('activeView.value'), 'workspace')
})

test('legacy recovery selects the full path instead of a more recent reflection', async t => {
  const h = harness(); t.after(h.dispose)
  h.intercept(url => url.startsWith('/api/student/') ? response({profile:{name:'A'},tasks:[
    {title:'练习后自适应学习路径',description:'reflection'},
    {title:'AI生成学习计划',description:'legacy full path'}
  ]}) : undefined)
  await login(h, 'A')
  assert.equal(h.run('result.value.plan'), 'legacy full path')
})

test('late plan recovery cannot overwrite the next account or a new task', async t => {
  const h = harness(); t.after(h.dispose)
  await login(h, 'A')
  const pendingResponse = deferred()
  h.intercept(url => url === '/api/plans/1' ? pendingResponse.promise : undefined)
  const pending = h.run('openSavedPlan(1)')
  await switchAccount(h)
  pendingResponse.resolve(response({plan:savedPlan(1)}))
  await pending
  assert.equal(h.run('result.value'), null)
  assert.equal(h.run('restoringPlanId.value'), null)
  const nextResponse = deferred()
  h.intercept(url => url === '/api/plans/2' ? nextResponse.promise : undefined)
  const nextPending = h.run('openSavedPlan(2)')
  h.run('newTask()')
  nextResponse.resolve(response({plan:savedPlan(2)}))
  await nextPending
  assert.equal(h.run('result.value'), null)
})

test('quiz saves only once, retries the same submission, and displays server grades', async t => {
  const h = harness(); t.after(h.dispose)
  await login(h, 'A')
  h.run(`result.value={plan_id:1,resources:{quiz:[{question:'q',options:['x','y'],answer:'A'}]}}; selectedQuizAnswers.value={0:'x'}`)
  let attempts = 0
  const submissions = []
  h.intercept((url, options) => {
    if (url !== '/api/quiz/submit') return undefined
    submissions.push(JSON.parse(options.body))
    if (++attempts === 1) return Promise.reject(new Error('connection lost'))
    return response({score:1,total_score:1,score_percent:100,wrong_points:[],profile:{},
      answers:[{question_index:0,gradable:true,is_correct:true,correct_option_index:0}]})
  })
  await h.run('submitQuiz()')
  assert.equal(h.run('quizSubmitted.value'), false)
  assert.equal(h.run('quizAttempts.value.length'), 0)
  await h.run('submitQuiz()')
  assert.deepEqual(submissions[0],submissions[1])
  assert.equal(h.run('quizSubmitted.value'), true)
  assert.equal(h.run('quizStats.value.scorePercent'), 100)
  assert.equal(h.run('quizOptionClass(quizList.value[0],0,"x").includes("correct")'), true)
  assert.equal(h.calls.some(c => c.url === '/api/quiz/answer' || c.url === '/api/learning/reflect'),false)
})

test('manual-only submissions remain unscored in summaries and tutor context', async t => {
  const h = harness(); t.after(h.dispose)
  await login(h, 'A')
  h.run(`result.value={plan_id:1,profile:{},resources:{quiz:[{type:'programming',question:'code',answer:'return 0;'}]}}`)
  h.intercept(url => url === '/api/quiz/submit' ? response({score:0,total_score:0,score_percent:null,
    wrong_points:[],profile:{},answers:[{question_index:0,gradable:false,is_correct:null}]}) : undefined)
  await h.run('submitQuiz()')
  assert.equal(h.run('quizScoreLabel.value'), '待人工核验')
  assert.equal(h.run('quizStats.value.scorePercent'), null)
  assert.equal(h.run('buildQuizSummaryForTutor().score_percent'), null)
  assert.equal(h.run('buildQuizSummaryForTutor().pending_review'), 1)
  for (const expr of ['practiceResultText.value','quizCoverageText.value','buildTutorReply("复习").content']) {
    assert.match(h.run(expr), /人工核验/)
    assert.doesNotMatch(h.run(expr), /0%|null%|表现较好/)
  }
})

test('coding entry retains question index and code while switching accounts clears its seed',async t=>{
  const h=harness();t.after(h.dispose);await login(h,'A')
  h.run(`result.value={plan_id:3,resources:{quiz:{questions:[{type:'选择题'},{type:'编程题'}]}}};selectedQuizAnswers.value={1:'  int f;\\n'};openProgrammingQuestion(1)`)
  assert.equal(h.run('activeNavKey.value'),'programming')
  assert.equal(h.run('programmingQuestionId.value'),'plan:3:1')
  assert.equal(h.run('programmingInitialCode.value'),'  int f;\n')
  assert.equal(h.run('pageMeta.value.title'),'编程练习')
  await switchAccount(h)
  assert.equal(h.run('programmingQuestionId.value'),'')
  assert.equal(h.run('programmingInitialCode.value'),'')
})

test('daily coding opens the matching plan and saved version and clears the target on account switch',async t=>{
  const h=harness();t.after(h.dispose);await login(h,'A')
  h.intercept(url=>url==='/api/plans/8'?response({plan:savedPlan(8)}):undefined)
  await h.run("openCoachProgramming({questionId:'plan:8:2',planId:8,attemptId:17})")
  assert.equal(h.run('result.value.plan_id'),8)
  assert.equal(h.run('programmingQuestionId.value'),'plan:8:2')
  assert.equal(h.run('programmingInitialAttemptId.value'),17)
  assert.equal(h.run('activeView.value'),'programming')
  h.run("navigate('programming')")
  assert.equal(h.run('programmingInitialAttemptId.value'),null)
  await h.run("openCoachProgramming({questionId:'builtin:list-insert',attemptId:4})")
  await switchAccount(h)
  assert.equal(h.run('programmingInitialAttemptId.value'),null)
})

test('a late daily coding plan response cannot navigate a newly signed-in account',async t=>{
  const h=harness();t.after(h.dispose);await login(h,'A')
  const wait=deferred()
  h.intercept(url=>url==='/api/plans/8'?wait.promise:undefined)
  const opening=h.run("openCoachProgramming({questionId:'plan:8:2',planId:8,attemptId:17})")
  await switchAccount(h)
  wait.resolve(response({plan:savedPlan(8)}));await opening
  assert.equal(h.run('programmingQuestionId.value'),'')
  assert.equal(h.run('programmingInitialAttemptId.value'),null)
  assert.notEqual(h.run('activeView.value'),'programming')
})

test('a late quiz result cannot update the newly opened plan', async t => {
  const h = harness(); t.after(h.dispose)
  await login(h, 'A')
  h.run(`result.value={plan_id:1,resources:{quiz:[{question:'q',answer:'A'}]}}`)
  const pendingResponse = deferred()
  h.intercept(url => url === '/api/quiz/submit' ? pendingResponse.promise
    : url === '/api/plans/2' ? response({plan:savedPlan(2)}) : undefined)
  const pending = h.run('submitQuiz()')
  await h.run('openSavedPlan(2)')
  pendingResponse.resolve(response({score:1,total_score:1,score_percent:100,wrong_points:[],profile:{old:true},answers:[]}))
  await pending
  assert.equal(h.run('result.value.plan_id'),2)
  assert.equal(h.run('quizSubmitted.value'),false)
  assert.equal(h.run('quizGrading.value'),null)
})


test('stream progress follows server events and decodes split Chinese UTF-8', async t => {
  const h = harness(); t.after(h.dispose)
  await login(h, 'A')
  let stream
  h.context.streamResponse = new Response(new ReadableStream({start(c) { stream = c }}), { headers: {'Content-Type':'application/x-ndjson'} })
  const pending = h.run('resetStages(); readGeneration(streamResponse, accountController, planSelectionVersion)')
  assert.equal(h.run('progressPercent.value'), 0)
  const bytes = new TextEncoder().encode(JSON.stringify({type:'progress', percent:25, stages:[{key:'doc', title:'讲解文档', status:'running'}]}) + '\n')
  for (const byte of bytes) stream.enqueue(Uint8Array.of(byte))
  await tick()
  assert.equal(h.run('progressPercent.value'), 25)
  assert.equal(h.run('taskStages.value[0].title'), '讲解文档')
  stream.enqueue(new TextEncoder().encode(JSON.stringify({type:'result', payload:{plan_id:7}}) + '\n'))
  assert.equal((await pending).plan_id, 7)
})

test('truncated generation stream is an error and old account events are ignored', async t => {
  const h = harness(); t.after(h.dispose)
  await login(h, 'A')
  h.context.streamResponse = new Response('', {headers:{'Content-Type':'application/x-ndjson'}})
  await assert.rejects(h.run('readGeneration(streamResponse, accountController, planSelectionVersion)'), /连接已中断/)
  let stream
  h.context.streamResponse = new Response(new ReadableStream({start(c) { stream=c }}), {headers:{'Content-Type':'application/x-ndjson'}})
  const pending = h.run('readGeneration(streamResponse, accountController, planSelectionVersion)')
  await switchAccount(h)
  stream.enqueue(new TextEncoder().encode('{"type":"progress","percent":99,"stages":[]}\n'))
  assert.equal(await pending, null)
  assert.equal(h.run('progressPercent.value'), 0)
})


test('assessment uses server grades only and missing evidence remains unknown', t => {
  const h = harness(); t.after(h.dispose)
  h.run(`result.value = {profile:{}, resources:{code:'code', quiz:{questions:[{},{}]}}, diagnosis:{diagnosis:[{knowledge_point:'链表', priority:'低'}]}}`)
  assert.equal(h.run('evaluationScore.value'), null)
  assert.equal(h.run('abilityEvaluation.value.every(item => item.score === null)'), true)
  assert.equal(h.run('masteryList.value[0].score'), null)
  h.run(`completedResourceKeys.value=['case']; quizSubmitted.value=true; quizGrading.value={answers:[
    {knowledge_point:'链表',gradable:true,is_correct:true},
    {knowledge_point:'链表',gradable:true,is_correct:false},
    {knowledge_point:'二叉树递归',gradable:true,is_correct:false},
    {knowledge_point:'图',gradable:false,is_correct:null}
  ]}`)
  assert.equal(h.run('evaluationScore.value'), 33)
  assert.equal(h.run('abilityEvaluation.value[0].score'), 50)
  assert.equal(h.run('abilityEvaluation.value[1].score'), 0)
  assert.equal(h.run('abilityEvaluation.value[2].score'), null)
  assert.equal(h.run('abilityEvaluation.value[4].score'), 0)
  assert.equal(h.run('masteryList.value[0].score'), 50)
  h.run('quizGrading.value={answers:[{gradable:false,is_correct:null}]}')
  assert.equal(h.run('evaluationScore.value'), null)
  h.run('resetAccountState()')
  assert.equal(h.run('assessmentAnswers.value.length'), 0)
})

test('quality review requires an explicit valid approval and treats contradictions conservatively', t => {
  const h = harness(); t.after(h.dispose)
  const cases = [
    [null, '待检查'], [{}, '待复核'], [{raw:'bad JSON'}, '检查失败'],
    ['通过', '检查失败'], [{status:'error'}, '检查失败'],
    [{status:'通过',problems:[],suggestions:[]}, '已通过'],
    [{passed:true,issues:[]}, '已通过'], [{passed:true}, '待复核'],
    [{status:'需要修改',problems:[]}, '需复核'],
    [{status:'通过',passed:false,problems:[]}, '需复核'],
    [{status:'通过',problems:['答案存在错误']}, '需复核'],
    [{status:'通过',issues:[null]}, '检查失败'],
    [{status:'通过',problems:'无'}, '检查失败'],
    [{status:'通过',problems:[],passed:'true'}, '检查失败'],
    [{status:'通过',issues:[{suggestion:'检查代码'}]}, '检查失败'],
    [{problems:[]}, '待复核']
  ]
  for (const [input, expected] of cases) {
    h.context.reviewInput = input
    assert.equal(h.run('normalizeQualityReview(reviewInput).status'), expected, JSON.stringify(input))
  }
  h.run(`result.value={verify:{raw:'bad'},knowledge_sources:[{}]}`)
  assert.equal(h.run('qualityChecks.value.some(item => item.label.includes("模型审核") && item.state === "passed")'), false)
  assert.equal(h.run('qualityChecks.value.some(item => item.label === "知识库依据已验证")'), false)
})


test('saved profile evolution restores on login, survives plan switches, and clears across accounts', async t => {
  const h = harness(); t.after(h.dispose)
  const evolution = {version:2, topics:[], latest:null, legacy_attempts:0, review_points:['链表插入删除'], timeline:[{version:2,attempt_id:9,changes:['链表：答对 1/3 题'],time:'2026-10-04 10:00:00'}]}
  h.intercept(url => url === '/api/student/A' ? response({profile:{weak_points:['旧弱点']},profile_evolution:evolution}) : undefined)
  await login(h, 'A')
  assert.equal(h.run('profileEvolution.value.version'), 2)
  assert.equal(h.run('profileRows.value.find(item => item.label === "当前复习重点").value[0]'), '链表插入删除')
  assert.equal(h.run('profileUpdateRecords.value[0].title'), '第 2 次画像更新')
  h.run('restorePlan({id:123,data:{profile:{weak_points:["old"]},resources:{}}})')
  assert.equal(h.run('profileEvolution.value.version'), 2)
  await switchAccount(h)
  assert.equal(h.run('profileEvolution.value.version'), 0)
  assert.equal(h.run('profileEvolution.value.topics.length'), 0)
})


test('persistent radar weights question counts and leaves missing comparisons unknown', t => {
  const h = harness(); t.after(h.dispose)
  h.run(`studentHistory.value.profile_evolution = {version:2, topics:[
    {name:'链表',latest:{total:3,correct:0},previous:{total:3,correct:1}},
    {name:'栈',latest:{total:1,correct:1},previous:{total:1,correct:0}},
    {name:'二叉树遍历',latest:{total:2,correct:2},previous:null},
    {name:'递归',latest:null,previous:null}
  ]}`)
  assert.equal(h.run('profileRadarAxes.value[0].score'), 25)
  assert.equal(h.run('profileRadarAxes.value[0].previous'), 25)
  assert.equal(h.run('profileRadarAxes.value[1].score'), 100)
  assert.equal(h.run('profileRadarAxes.value[1].previous'), null)
  assert.equal(h.run('profileRadarAxes.value[2].score'), null)
  assert.equal(h.run('profileRadarAxes.value[4].score'), null)
  assert.equal(h.run('radarPoint(0, 0).x'), 180)
  assert.equal(h.run('radarPoint(0, 100).y'), 60)
  h.run('resetAccountState()')
  assert.equal(h.run('profileRadarAxes.value.every(axis => axis.score === null)'), true)
})


test('quiz draft, uncertain submission and saved grading restore by account and plan', async t => {
  const h=harness();t.after(h.dispose);await login(h,'A')
  h.run(`result.value={plan_id:1,resources:{quiz:{questions:[{question:'q'}]}}};setQuizAnswer(0,'my answer')`)
  h.run(`restorePlan({id:1,data:{resources:{quiz:{questions:[{question:'q'}]}}}})`)
  assert.equal(h.run('selectedQuizAnswers.value[0]'),'my answer')
  h.run(`quizSubmissionRequest.value={plan_id:1,submission_id:'same',answers:[{question_index:0,answer:'my answer'}]};persistQuizDraft();restorePlan({id:1,data:{resources:{quiz:{questions:[{}]}}}})`)
  assert.equal(h.run('quizSubmissionRequest.value.submission_id'),'same')
  h.run(`studentHistory.value.quiz_history=[{id:7,plan_id:1,result_json:JSON.stringify({answers:[{question_index:0,student_answer:'my answer',gradable:true,is_correct:true}],score:1,total_score:1})}];restorePlan({id:1,data:{resources:{quiz:{questions:[{}]}}}})`)
  assert.equal(h.run('quizSubmitted.value'),true)
  h.run('resetQuiz();restorePlan({id:1,data:{resources:{quiz:{questions:[{}]}}}})')
  assert.equal(h.run('quizSubmitted.value'),false)
  assert.equal(h.run('Object.keys(selectedQuizAnswers.value).length'),0)
  await switchAccount(h)
  h.run('restorePlan({id:1,data:{resources:{quiz:{questions:[{}]}}}})')
  assert.equal(h.run('Object.keys(selectedQuizAnswers.value).length'),0)
})


test('wrong-answer actions preserve context and route to the exact review target', async t => {
  const h=harness();t.after(h.dispose);await login(h,'A')
  h.run(`result.value={plan_id:3,resources:{quiz:{questions:[]}}};quizGrading.value={attempt_id:81,answers:[{student_answer:'B',correct_answer:'A',is_correct:false}]};reviewQuizWithTutor({question:'为什么先保存后继？',knowledge_point:'链表插入',options:['A','B']},0)`)
  assert.equal(h.run('activeView.value'),'tutor')
  assert.equal(h.run('tutorInput.value.includes("为什么先保存后继")'),true)
  assert.equal(h.run('tutorInput.value.includes("我的作答：B")'),true)
  assert.equal(h.calls.filter(call=>call.url==='/api/agent/tutor-chat').length,0)
  assert.equal(h.run("relatedQuizAnimation({knowledge_point:'二叉树后序遍历'})"),'tree-postorder')
  assert.equal(h.run("relatedQuizAnimation({knowledge_point:'最短路径'})"),null)
  h.run('learningCoach.value={focusQuestion:async target=>{globalThis.reviewTarget=target}}')
  await h.run('reviewQuizPractice(0)')
  assert.equal(h.run('reviewTarget.attemptId'),81)
  assert.equal(h.run('reviewTarget.index'),0)
  assert.equal(h.run('resultTab.value'),'overview')
})

test('history filter keeps records in their own course and shows the current course portrait', async t => {
  const h = harness(); t.after(h.dispose)
  h.intercept(url => url.startsWith('/api/student/') ? response({
    profile:{weak_points:['死锁']},
    course_id:3,
    course:{id:3,name:'操作系统',builtin:false,profile_source:'fallback',chunk_count:4},
    course_profile:{course_name:'操作系统',summary:'进程、内存与死锁',chapters:[{title:'进程'},{title:'死锁'}],terminology:['PCB','死锁']},
    history_courses:[{id:0,name:'数据结构',builtin:true,plan_count:1},{id:3,name:'操作系统',builtin:false,plan_count:1}],
    plans:[{id:2,title:'复习死锁',course_id:3},{id:1,title:'复习链表',course_id:null}],
    quiz_history:[{id:5,plan_id:2,course_id:3},{id:4,plan_id:1,course_id:null}],
    wrong_answers:[{id:7,plan_id:2,course_id:3},{id:6,plan_id:1,course_id:null}],
    progress:[{id:9,plan_id:2,course_id:3,completed:1}],
    question_feedback:[{plan_id:2,course_id:3,question_index:0,status:'pending'}],
    review_queue:[{plan_id:2,course_id:3,key:'review'}],
    generated_resources:[{id:11,plan_id:2,course_id:3},{id:10,plan_id:1,course_id:null}]
  }) : undefined)
  await login(h, 'A')
  assert.equal(h.run('currentCourseLabel.value'), '操作系统')
  assert.equal(h.run('currentCourseChapterCount.value'), 2)
  assert.equal(h.run('currentCourseTermCount.value'), 2)
  assert.equal(h.run('currentCourseDescription.value'), '进程、内存与死锁')
  assert.equal(h.run('historyCourseOptions.value.map(item=>item.id).join()'), '0,3')
  h.run('historyCourseFilter.value = 3')
  assert.equal(h.run('historyScopeName.value'), '操作系统')
  assert.equal(h.run('filteredHistory.value.plans.length'), 1)
  assert.equal(h.run('filteredHistory.value.plans[0].id'), 2)
  assert.equal(h.run('filteredHistory.value.quiz_history.map(item=>item.id).join()'), '5')
  assert.equal(h.run('filteredHistory.value.wrong_answers.map(item=>item.id).join()'), '7')
  assert.equal(h.run('filteredHistory.value.progress.length'), 1)
  assert.equal(h.run('filteredHistory.value.generated_resources.map(item=>item.id).join()'), '11')
  assert.equal(h.run('filteredHistory.value.tasks.length'), 0)
  h.run('historyCourseFilter.value = 0')
  assert.equal(h.run('filteredHistory.value.plans[0].id'), 1)
  assert.equal(h.run('filteredHistory.value.quiz_history.map(item=>item.id).join()'), '4')
  assert.equal(h.run('filteredHistory.value.progress.length'), 0)
  assert.equal(h.run('historyScopeName.value'), '内置《数据结构》')
  h.run('historyCourseFilter.value = null')
  assert.equal(h.run('filteredHistory.value.quiz_history.length'), 2)
})


test('returning from the course library restores the same-tab session without logging in again', async t => {
  const h = harness({session:{'eduagent.accessToken':'token-A','eduagent.studentId':'A','eduagent.username':'studentA'}})
  t.after(h.dispose)
  await tick()
  assert.equal(h.run('isAuthenticated.value'), true)
  assert.equal(h.run('currentUser.value.id'), 'A')
  assert.equal(h.run('currentUser.value.name'), 'studentA')
  assert.equal(h.run('accessToken.value'), 'token-A')
  assert.equal(h.calls.some(call => call.url === '/api/student/A'), true)
  assert.equal(h.calls.some(call => call.url === '/api/login'), false)
})

test('an expired stored session returns to the login screen instead of staying half logged in', async t => {
  const h = harness({
    session:{'eduagent.accessToken':'expired','eduagent.studentId':'A','eduagent.username':'studentA'},
    handler:url => url === '/api/student/A' ? response({detail:'unauthorized'}, false, 401) : undefined
  })
  t.after(h.dispose)
  await tick(); await tick()
  assert.equal(h.run('isAuthenticated.value'), false)
  assert.equal(h.run("loginError.value.includes('过期')"), true)
  assert.equal(h.sessionStorage.has('eduagent.accessToken'), false)
  assert.equal(h.sessionStorage.has('eduagent.username'), false)
})


test('a saved course choice survives restore and overrides the latest plan course', async t => {
  const handler = url => {
    if (url === '/api/courses') return response({data:[
      {id:3,name:'操作系统',status:'ready'},
      {id:5,name:'计算机网络',status:'ready'}
    ]})
    if (url === '/api/student/A') return response({
      course_id:5,
      plans:[{id:7,course_id:5,title:'网络复习'}],
      latest_plan:{id:7,course_id:5,data:{profile:{},resources:{}}}
    })
  }
  const h = harness({
    session:{'eduagent.accessToken':'token-A','eduagent.studentId':'A','eduagent.username':'studentA','eduagent.activeCourseId':'3'},
    handler
  })
  t.after(h.dispose)
  for (let i=0;i<20 && !h.run('result.value?.plan_id');i++) await tick()
  assert.equal(h.run('activeCourseId.value'),3)
  assert.equal(h.run('activeCourseName.value'),'操作系统')
  assert.equal(h.run('resultCourseName.value'),'计算机网络')

  h.run('activeCourseId.value=null;onCourseChange()')
  assert.equal(h.sessionStorage.get('eduagent.activeCourseId'),'0')
  assert.match(h.run('courseNotice.value'), /当前打开的方案属于计算机网络/)
  assert.equal(h.run('resultCourseMismatch.value'), true)
  await h.run('loadStudentHistory()')
  assert.equal(h.run('activeCourseId.value'), null)
})

test('without a saved choice the app follows the latest plan course and remembers manual switches', async t => {
  const handler = url => {
    if (url === '/api/courses') return response({data:[{id:5,name:'计算机网络',status:'ready'}]})
    if (url === '/api/student/A') return response({
      course_id:5,
      plans:[{id:7,course_id:5,title:'网络复习'}],
      latest_plan:{id:7,course_id:5,data:{profile:{},resources:{}}}
    })
  }
  const h = harness({
    session:{'eduagent.accessToken':'token-A','eduagent.studentId':'A','eduagent.username':'studentA'},
    handler
  })
  t.after(h.dispose)
  for (let i=0;i<20 && h.run('activeCourseId.value')!==5;i++) await tick()
  assert.equal(h.run('activeCourseId.value'),5)
  assert.equal(h.run('activeCourseName.value'),'计算机网络')

  h.run('onCourseChange()')
  assert.equal(h.sessionStorage.get('eduagent.activeCourseId'),'5')
  assert.match(h.run('courseNotice.value'), /计算机网络/)
})


test('the duplicated day label is removed from the plan table header only', t => {
  const h = harness(); t.after(h.dispose)
  const table = '| 第1天 | 学习主题 | 学习任务 |\n| --- | --- | --- |\n| 第1天 | 二叉树遍历 | 练习 |'
  const cleaned = h.run(`stripDuplicateDayHeader(${JSON.stringify(table)})`)
  assert.equal(cleaned.split('\n')[0], '| | 学习主题 | 学习任务 |')
  assert.equal(cleaned.match(/第1天/g).length, 1)
  assert.equal(h.run('stripDuplicateDayHeader("第1天 学习链表")'), '第1天 学习链表')
})

