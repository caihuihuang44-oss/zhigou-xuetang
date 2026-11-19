<template>
  <section class="learning-coach">
    <div v-if="hub.today" class="today-learning">
      <div class="coach-heading"><div><small>{{ hub.today.day }} · 从这里开始</small><h3>今日学习任务</h3></div><button type="button" :disabled="busy" @click="rebuild">按最新表现重新安排</button></div>
      <p class="coach-note">预计 {{ hub.today.tasks.reduce((sum,task)=>sum+task.minutes,0) }} 分钟 · 已完成 {{ hub.today.tasks.filter(task=>task.done).length }}/{{ hub.today.tasks.length }} 项。练习与动画预测自动确认完成；讲解由你确认。编程任务在安排后提交新代码即可完成，不代表代码已验证正确。</p>
      <ol class="today-tasks"><li v-for="task in hub.today.tasks" :key="task.id" :class="{done:task.done}"><span>{{ task.done ? '✓' : '○' }}</span><div><b>{{ task.title }}</b><small>{{ task.blocked && !task.done ? task.blocked_reason : task.deferred_until ? '已延后至明天，可提前复习' : '约 ' + task.minutes + ' 分钟' }}</small></div><button type="button" :disabled="busy || (task.blocked && !task.done)" @click="act(task)">{{ task.done ? '再看一次' : task.blocked ? '待核实' : '开始' }}</button><button v-if="task.kind==='explain' && !task.done && explanation && selected?.attempt_id===task.attempt_id && selected?.index===task.index" type="button" :disabled="busy" @click="markRead">已读懂讲解</button></li></ol>
    </div>
    <p v-if="error" role="alert" class="coach-error">{{ error }}</p>
    <p v-if="feedbackNotice" role="status" class="coach-note">{{ feedbackNotice }}</p>
    <details v-if="hub.review_queue?.length" class="review-calendar" :open="hub.review_queue.some(item=>item.is_due && !item.suspended)">
      <summary><b>间隔复习</b><span>{{ hub.review_queue.filter(item=>item.is_due && !item.suspended).length }} 项到期 · {{ hub.review_queue.length }} 项已安排</span></summary>
      <p class="coach-note">首次专项答对后，次日复查；到期且未打开提示答对后，下次间隔依次为 3、7、14 天。提前练习不推进阶段；答错或看提示后答对会回到次日复查。</p>
      <article v-for="item in hub.review_queue" :key="item.key" class="review-entry" :class="{due:item.is_due && !item.suspended}">
        <div><b>{{ item.knowledge_point }}</b><small>方案 #{{ item.plan_id }} · 原题第 {{ item.question_index+1 }} 题</small><p>{{ item.suspended ? '原题待核实，复习已暂停' : item.status }} · 到期 {{ reviewDate(item.due_at) }}</p><small>到期且未打开提示连续答对 {{ item.streak }} 次</small></div>
        <button type="button" :disabled="busy || item.suspended || !item.is_due" @click="startReview(item)">{{ item.suspended ? '待核实' : item.is_due ? (item.pending_practice_id ? '继续复习' : '开始复习') : '未到复习日' }}</button>
      </article>
      <p class="coach-note">这里只记录对应题目的复习表现，不将一次答对或连续次数等同于全面掌握。</p>
    </details>
    <details v-if="hub.question_feedback?.length" class="coach-feedback">
      <summary><b>待核实题目</b><span>{{ hub.question_feedback.length }} 道 · 暂不计入评分</span></summary>
      <p class="coach-note">核对教材或教师意见后，可以返回题目更新说明，也可以撤回反馈恢复统计。标记待核实不代表题目已确认有误。</p>
      <article v-for="item in hub.question_feedback" :key="item.id" class="feedback-entry">
        <div><b>{{ item.category }}</b><small>方案 #{{ item.plan_id }} · {{ item.practice_id ? '专项练习 #' + item.practice_id : '原题第 ' + (item.question_index + 1) + ' 题' }}</small></div>
        <p>{{ item.note || '未填写补充说明' }}</p>
        <div class="coach-actions"><button type="button" :disabled="busy" @click="openFeedbackQuestion(item)">返回题目</button><button type="button" :disabled="busy" @click="withdrawFeedback(item)">撤回反馈，恢复统计</button></div>
      </article>
    </details>
    <button v-if="unfinishedPractice()" class="continue-practice" type="button" :disabled="busy" @click="resume(unfinishedPractice())">继续上次未完成的{{ unfinishedPractice().purpose==='review' ? '间隔复习' : '专项练习' }} →</button>
    <details class="coach-review-drawer" :open="reviewOpen" @toggle="reviewOpen=$event.target.open">
    <summary><b>错题复盘与专项训练</b><span>{{ hub.wrong.length }} 道原题 · {{ hub.sessions.length }} 次专项记录</span></summary>
    <div class="coach-heading"><div><small>练习 · 复盘 · 再挑战</small><h3>错题专项训练</h3></div><button type="button" :disabled="busy" @click="load">刷新记录</button></div>
    <p v-if="!hub.wrong.length" class="coach-note">{{ busy ? '正在读取学习记录…' : '暂无可复盘的自动判分错题。完成题库练习后，这里会列出原题和针对性训练。' }}</p>
    <div class="coach-wrong-list">
      <button v-for="item in (showAllWrong ? hub.wrong : hub.wrong.slice(0,4))" :key="item.attempt_id + ':' + item.index" type="button" :class="{ selected: selected?.attempt_id === item.attempt_id && selected?.index === item.index }" @click="choose(item)">
        <b>{{ item.answer.knowledge_point }}</b><span>{{ item.question.question }}</span><small>{{ item.practice?.result ? '已完成专项练习 · 可查看对照' : item.practice?.due_at ? '已安排稍后复习' : '待复盘' }}</small>
      </button>
    </div>
    <button v-if="hub.wrong.length>4" type="button" @click="showAllWrong=!showAllWrong">{{ showAllWrong ? '收起错题' : '展开全部 ' + hub.wrong.length + ' 道错题' }}</button>
    <details v-if="hub.sessions.length" class="coach-history"><summary>专项练习记录 · {{ hub.sessions.length }} 次</summary><button v-for="item in hub.sessions" :key="item.id" type="button" :disabled="busy || !!reviewUnavailable(item)" :title="reviewUnavailable(item)" @click="resume(item)">{{ item.question.knowledge_point }} · {{ item.result ? '查看判分' : reviewUnavailable(item) ? '复习已暂停或重新安排' : '继续作答' }} · {{ item.kind }}</button></details>
    <div v-if="selected" ref="detailSection" class="coach-detail">
      <h4>原题复盘</h4><p>{{ selected.question.question }}</p>
      <p>原题作答：{{ selected.answer.student_answer || '未作答' }}</p>
      <button type="button" @click="explanation = !explanation">{{ explanation ? '收起讲解' : '讲解这道题' }}</button>
      <div v-if="explanation" class="coach-explanation"><QuestionSupport :key="'source:'+selected.attempt_id+':'+selected.index" :question="selected.question" :request="props.request" :plan-id="selected.plan_id" :question-index="selected.index" :allow-solution="true" :reference-answer="selected.answer.correct_answer" :reason="reason" :feedback="hub.question_feedback?.find(item=>item.plan_id===selected.plan_id && !item.practice_id && item.question_index===selected.index)" @changed="feedbackChanged" /></div>
      <div class="coach-actions"><label>这次为什么做错？<select v-model="reason" :disabled="busy || (!!practice && !practice.result)"><option v-for="value in reasons" :key="value">{{ value }}</option></select></label><button type="button" :disabled="busy" @click="start()">{{ practice ? '查看本次专项练习' : '练一道针对性题目' }}</button><button type="button" :disabled="busy || !!practice?.result || practice?.purpose==='review'" @click="defer">明天再复习</button></div>
      <p class="coach-note">选择错因后分别进行概念辨析、代码追踪或边界检查。链表、二叉树遍历和冒泡排序支持规则变式；其他知识点保留原题并提供对应学习步骤。</p>
    </div>
    <div v-if="practice" ref="practiceSection" class="coach-practice">
      <div class="coach-heading"><h4>{{ practice.kind }}</h4><small>{{ practice.reason }} · 与原题分别记录</small></div>
      <div v-if="practice.question.training" class="training-guide"><b>{{ practice.purpose==='review' ? '到期复查 · ' : '' }}{{ practice.question.training.title }}</b><p>{{ practice.question.training.goal }}</p><ol><li v-for="step in practice.question.training.steps" :key="step">{{ step }}</li></ol></div>
      <p v-if="practice.purpose==='review'" class="coach-note">{{ practice.hint_level ? '本次已查看提示，答对会记录为提示后答对，不增加独立复习通过次数。' : '先尝试不打开提示完成本次复习；确有困难时仍可查看分层提示。' }}</p>
      <p class="practice-question">{{ practice.question.question }}</p>
      <p v-if="reviewUnavailable(practice)" class="coach-note" role="status">{{ reviewUnavailable(practice) }}</p>
      <div v-if="practice.question.options?.length" class="coach-options"><button v-for="(option,index) in practice.question.options" :key="index" type="button" :disabled="!!practice.result || !!pending || busy || !!reviewUnavailable(practice)" :class="{selected: answer === option}" @click="answer=option;saveLocal()">{{ String.fromCharCode(65+index) }}. {{ option }}</button></div>
      <textarea v-else v-model="answer" :disabled="!!practice.result || !!pending || busy || !!reviewUnavailable(practice)" @input="saveLocal" placeholder="输入答案" />
      <QuestionSupport v-if="!reviewUnavailable(practice)" :key="'practice:'+practice.id" :question="practice.question" :request="props.request" :plan-id="practice.plan_id" :practice-id="practice.id" :question-index="0" :allow-solution="!!practice.result" :reference-answer="practice.result?.answers?.[0]?.correct_answer" :reason="practice.reason" @hint-used="practice.hint_level=$event" :feedback="hub.question_feedback?.find(item=>item.practice_id===practice.id)" @changed="feedbackChanged" />
      <button v-if="!practice.result" type="button" :disabled="busy || !answer.trim() || !!reviewUnavailable(practice)" @click="submit">{{ busy ? '正在保存…' : pending ? '重试保存' : '提交专项练习' }}</button>
      <div v-else class="coach-explanation"><b>{{ practice.purpose==='review' ? '间隔复习' : '原题：答错 → ' + practice.kind }}：{{ practice.result.total_score ? (practice.result.score ? (practice.result.hint_level ? '提示后答对' : '回答正确') : '仍需复盘') : '待人工核验' }}</b><p class="coach-note">一次答对不代表已经掌握，建议换题或间隔复习。</p><button v-if="selected" type="button" :disabled="busy" @click="start(true)">再练一道</button></div>
      <p class="coach-note">{{ notice }}</p>
    </div>
    </details>
  </section>
</template>

<script setup>
import QuestionSupport from './QuestionSupport.vue'
import { ref, nextTick, onMounted, onBeforeUnmount } from 'vue'
const props = defineProps({ request: Function, studentId: String })
const emit = defineEmits(['updated','open-quiz','open-animation','open-programming','generate','today'])
const hub = ref({wrong:[],sessions:[]}), selected = ref(null), practice = ref(null)
const busy = ref(false), error = ref(''), notice = ref(''), explanation = ref(false)
const feedbackNotice = ref('')
const showAllWrong = ref(false)
const reviewOpen = ref(false), detailSection = ref(null), practiceSection = ref(null)
const reason = ref('不确定'), answer = ref(''), pending = ref(null)
const reasons = ['概念不清','代码看不懂','粗心','不确定']
let disposed = false
async function request(url, body) {
  const response = await props.request(url, body === undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
  if (!response.ok) {
    let detail = ''; try { detail = (await response.json()).detail } catch {}
    throw new Error(typeof detail === 'string' ? detail : '请求失败，请稍后重试。')
  }
  return response.json()
}
async function load() {
  busy.value = true; error.value = ''
  try { const data = await request('/api/learning/hub'); if (!disposed) { hub.value = data; emit('today',data.today || null) } }
  catch (err) { if (!disposed) { error.value = err.message; emit('today',null) } }
  finally { if (!disposed) busy.value = false }
}
function localKey() { return `eduagent.practice.v1:${props.studentId}:${practice.value?.id}` }
function saveLocal() {
  try { localStorage.setItem(localKey(),JSON.stringify({answer:answer.value,pending:pending.value})); notice.value='作答草稿已保存在本浏览器。' }
  catch { notice.value='无法保存本地草稿，请勿刷新。' }
}
function openPractice(item) {
  practice.value=item;answer.value=item?.result?.answers?.[0]?.student_answer || '';pending.value=null;notice.value=''
  if (item && !item.result) {
    try { const draft=JSON.parse(localStorage.getItem(localKey()) || 'null');if(draft){answer.value=typeof draft.answer==='string'?draft.answer:'';pending.value=draft.pending?.practice_id===item.id?draft.pending:null} } catch {}
  }
}
function choose(item) {
  if(busy.value)return
  reviewOpen.value=true
  selected.value=item;explanation.value=false;reason.value=item.practice?.reason || '不确定';openPractice(item.practice || null)
}
function reviewUnavailable(item) {
  if(!item || item.purpose!=='review' || item.result)return ''
  const pendingFeedback=hub.value.question_feedback?.some(feedback=>(feedback.status || 'pending')==='pending' &&
    ((!!item.id && feedback.practice_id===item.id) || (!feedback.practice_id && feedback.plan_id===item.plan_id && feedback.question_index===item.question_index)))
  const entry=hub.value.review_queue?.find(value=>value.plan_id===item.plan_id && value.question_index===item.question_index)
  if(pendingFeedback || entry?.suspended)return '这道题正在核实，复习已暂停。核实后可在待核实题目中撤回反馈。'
  if(!entry || !entry.is_due || entry.due_at!==item.review_due_at)return '这次复习已重新安排，请从间隔复习列表查看最新到期时间。'
  return ''
}
function unfinishedPractice() {
  return hub.value.sessions.find(item=>!item.result && !reviewUnavailable(item))
}
function resume(item) {
  if(busy.value || !item)return
  const unavailable=reviewUnavailable(item)
  if(unavailable){error.value=unavailable;return}
  reviewOpen.value=true
  selected.value=hub.value.wrong.find(w=>w.attempt_id===item.source_attempt_id && w.index===item.question_index) || null
  reason.value=item.reason;explanation.value=false;openPractice(item)
}
async function start(fresh = false) {
  if (busy.value || !selected.value) return
  if (practice.value && !fresh) return
  busy.value=true;error.value=''
  try {
    const item=await request('/api/practice/start',{attempt_id:selected.value.attempt_id,question_index:selected.value.index,reason:reason.value})
    if(!disposed){selected.value.practice=item;hub.value.sessions=[item,...hub.value.sessions.filter(s=>s.id!==item.id)];openPractice(item)}
  } catch(err){if(!disposed)error.value=err.message}
  finally{if(!disposed)busy.value=false}
}
function reviewDate(value) {
  if(!value)return '待安排'
  const date=new Date(value.replace(' ','T')+'Z')
  return Number.isNaN(date.getTime()) ? '待安排' : date.toLocaleDateString('zh-CN',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit'})
}
async function startReview(item) {
  if(busy.value)return
  const entry=hub.value.review_queue?.find(value=>value.plan_id===item.plan_id && value.question_index===item.question_index)
  const unavailable=reviewUnavailable({...item,purpose:'review',result:null,review_due_at:item.due_at || item.review_due_at || entry?.due_at})
  if(unavailable){error.value=unavailable;return}
  busy.value=true;error.value=''
  try {
    const session=await request('/api/reviews/start',{plan_id:item.plan_id,question_index:item.question_index})
    if(disposed)return
    reviewOpen.value=true
    selected.value=hub.value.wrong.find(value=>value.attempt_id===session.source_attempt_id && value.index===session.question_index) || null
    explanation.value=false;reason.value=session.reason;openPractice(session)
    hub.value.sessions=[session,...hub.value.sessions.filter(value=>value.id!==session.id)]
    await nextTick()
    if(!disposed)practiceSection.value?.scrollIntoView({behavior:'smooth',block:'start'})
  }catch(err){if(!disposed)error.value=err.message}
  finally{if(!disposed)busy.value=false}
}
async function defer() {
  await start()
  if(disposed || !practice.value || practice.value.result || busy.value)return
  busy.value=true
  try {const data=await request(`/api/practice/${practice.value.id}/defer`,{});if(!disposed){practice.value.due_at=data.due_at;notice.value='已安排明天复习。';const task=hub.value.today?.tasks.find(item=>item.kind==='practice' && item.attempt_id===practice.value.source_attempt_id && item.index===practice.value.question_index);if(task)task.deferred_until=data.due_at}}
  catch(err){if(!disposed)error.value=err.message}
  finally{if(!disposed)busy.value=false}
}
async function submit() {
  if(busy.value || !practice.value || practice.value.result || !answer.value.trim())return
  const unavailable=reviewUnavailable(practice.value)
  if(unavailable){error.value=unavailable;return}
  pending.value ||= {plan_id:practice.value.plan_id,practice_id:practice.value.id,submission_id:crypto.randomUUID(),answers:[{question_index:0,answer:answer.value}]}
  saveLocal();busy.value=true;error.value=''
  try {
    const result=await request('/api/quiz/submit',pending.value)
    if(disposed)return
    practice.value.result=result;pending.value=null;notice.value='专项练习已保存，学习画像已更新。'
    try{localStorage.removeItem(localKey())}catch{}
    emit('updated')
    const data=await request('/api/learning/hub')
    if(disposed)return
    hub.value=data
    emit('today',data.today || null)
    const saved=data.sessions.find(item=>item.id===practice.value.id)
    if(saved)practice.value=saved
  } catch(err){if(!disposed)error.value=err.message}
  finally{if(!disposed)busy.value=false}
}
async function feedbackChanged() {
  const id=practice.value?.id
  await load()
  if(disposed)return
  if(id)practice.value=hub.value.sessions.find(item=>item.id===id) || practice.value
  emit('updated')
}
function openFeedbackQuestion(item) {
  if(busy.value)return
  if(!item.practice_id){emit('open-quiz',item.plan_id);return}
  const session=hub.value.sessions.find(value=>value.id===item.practice_id)
  if(!session){error.value='专项记录未加载，请刷新记录后重试。';return}
  resume(session)
}
async function withdrawFeedback(item) {
  if(busy.value)return
  busy.value=true;error.value='';feedbackNotice.value=''
  try {
    await request('/api/questions/feedback',{plan_id:item.plan_id,practice_id:item.practice_id || null,
      question_index:item.question_index,category:item.category,note:item.note,status:'withdrawn'})
    if(disposed)return
    await feedbackChanged()
    if(!disposed)feedbackNotice.value=error.value ? '反馈已撤回，但记录刷新失败，请刷新重试。' : '反馈已撤回，题目已恢复参与统计。'
  } catch(err){if(!disposed)error.value=err.message}
  finally{if(!disposed)busy.value=false}
}
async function rebuild() {
  if(busy.value)return
  busy.value=true;error.value=''
  try{const today=await request('/api/learning/today/rebuild',{});if(!disposed){hub.value.today=today;emit('today',today)}}
  catch(err){if(!disposed)error.value=err.message}
  finally{if(!disposed)busy.value=false}
}
async function markRead() {
  if(busy.value)return
  busy.value=true
  try{const today=await request('/api/learning/today/explanation',{});if(!disposed){hub.value.today=today;emit('today',today)}}
  catch(err){if(!disposed)error.value=err.message}
  finally{if(!disposed)busy.value=false}
}
async function act(task) {
  if(busy.value || disposed)return
  if(task.blocked && !task.done){error.value=task.blocked_reason || '这道题正在核实，请稍后继续。';return}
  if(task.kind==='programming'){
    emit('open-programming',{questionId:task.question_id,attemptId:task.done ? task.attempt_id : null,planId:task.plan_id || null});return
  }
  if(task.kind==='review') {
    const saved=task.done && hub.value.sessions.find(item=>item.purpose==='review' && item.plan_id===task.plan_id && item.question_index===task.index && item.review_due_at===task.review_due_at && item.result)
    if(saved){resume(saved);return}
    if(task.done){error.value='这次复习记录尚未加载，请刷新记录后查看。';return}
    await startReview({plan_id:task.plan_id,question_index:task.index,review_due_at:task.review_due_at});return
  }
  if(task.kind==='quiz'){emit('open-quiz',task.plan_id);return}
  if(task.kind==='animation'){emit('open-animation',{planId:task.plan_id,topic:task.topic});return}
  if(task.kind==='generate'){emit('generate');return}
  const item=hub.value.wrong.find(item=>item.attempt_id===task.attempt_id && item.index===task.index)
  if(!item){error.value='原题状态已更新，请重新安排今日任务。';return}
  choose(item)
  if(task.kind==='explain')explanation.value=true
  if(task.kind==='practice')await start(!!practice.value?.result)
}
async function focusQuestion(target) {
  await load()
  if(disposed)return
  reviewOpen.value=true
  const item=hub.value.wrong.find(item=>item.attempt_id===target.attemptId && item.index===target.index)
  if(!item){error.value='这道题的状态已变化，请查看最新错题记录。';return}
  choose(item)
  explanation.value=true
  await nextTick()
  if(!disposed)detailSection.value?.scrollIntoView({behavior:'smooth',block:'start'})
}
defineExpose({focusQuestion})
onMounted(load)
onBeforeUnmount(()=>{disposed=true})
</script>

<style scoped>
.practice-question{white-space:pre-wrap;overflow-wrap:anywhere}
.review-calendar{border:1px solid #dce6d8;background:#f5f8f1;border-radius:12px;padding:16px;margin:16px 0}.review-calendar>summary{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;cursor:pointer}.review-calendar>summary span{font-size:12px;color:#72866e}.review-entry{display:flex;align-items:center;justify-content:space-between;gap:14px;padding:14px 0;border-top:1px solid #e0e8dc}.review-entry small{display:block;color:#7d8c76;font-size:11px;margin-top:5px}.review-entry p{margin:7px 0;font-size:12px}.review-entry.due b{color:#956b30}.review-entry button{flex-shrink:0}.training-guide{padding:14px 16px;background:#edf4e9;border-left:3px solid #71a288;border-radius:8px;font-size:13px;line-height:1.8;margin:14px 0}.training-guide ol{margin-bottom:0;padding-left:22px}.coach-practice{scroll-margin-top:20px}@media(max-width:560px){.review-entry{align-items:flex-start;flex-direction:column}}
.learning-coach{padding:24px;border:1px solid #dce6da;border-radius:18px;background:#fcfdf9;margin:20px 0;color:#415e4e}.coach-heading,.coach-actions{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}.coach-heading h3{margin:5px 0;font-size:20px}.coach-heading small,.coach-note{color:#7b8d7e;font-size:12px;line-height:1.8}button,select,textarea{font:inherit;color:inherit;border:1px solid #ceddcc;border-radius:9px;padding:9px 12px;background:#fff}button{cursor:pointer}button:disabled{opacity:.55;cursor:default}.coach-wrong-list{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:10px;margin:18px 0}.coach-wrong-list button{text-align:left;display:grid;gap:7px}.coach-wrong-list span{font-size:12px;line-height:1.6;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}.coach-wrong-list small{font-size:11px;color:#869282}.selected{border-color:#528f76!important;background:#edf5ee!important}.coach-detail,.coach-practice{border-top:1px solid #e1e9df;padding-top:18px;margin-top:18px}.coach-detail p,.coach-practice p{line-height:1.8;font-size:13px}.coach-explanation{padding:14px;background:#f0f5eb;border-radius:10px;margin:12px 0}.coach-explanation pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;line-height:1.8}.coach-actions{justify-content:flex-start;margin:15px 0}.coach-actions label{font-size:12px}.coach-options{display:grid;gap:8px;margin:12px 0}.coach-options button{text-align:left}.coach-practice textarea{width:100%;min-height:100px;margin-bottom:12px}.coach-error{color:#a2493f}
.today-learning{padding-bottom:20px;margin-bottom:20px;border-bottom:1px solid #dce6da}.today-tasks{list-style:none;padding:0;display:grid;gap:10px}.today-tasks li{display:flex;align-items:center;gap:12px;padding:14px;background:#f1f6eb;border-radius:12px;flex-wrap:wrap}.today-tasks li>div{flex:1;min-width:160px;display:grid;gap:5px}.today-tasks small{font-size:11px;color:#81917c}.today-tasks b{font-size:14px}.today-tasks .done>span{color:#43826b}.today-tasks .done{background:#edf5ef}
.coach-history{margin:14px 0;font-size:12px}.coach-history summary{cursor:pointer;padding:8px 0}.coach-history button{display:block;margin:6px 0;text-align:left;width:100%}
.coach-review-drawer{margin-top:16px;border-top:1px solid #dfe8dc;padding-top:14px}.coach-review-drawer>summary{cursor:pointer;display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;padding:10px 0;color:#536f5b}.coach-review-drawer>summary span{font-size:12px;color:#8a9787}.coach-review-drawer[open]>summary{margin-bottom:16px}.continue-practice{margin:8px 0;background:#edf5ee;color:#40785c}.coach-detail{scroll-margin-top:24px}
</style>

<style scoped>
.coach-feedback{margin:16px 0;padding:14px 16px;border:1px solid #eadfbc;border-radius:12px;background:#fffdf5}.coach-feedback summary{cursor:pointer;display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap}.coach-feedback summary span{font-size:12px;color:#8a7953}.feedback-entry{padding:14px 0;border-top:1px solid #eee6d2}.feedback-entry>div:first-child{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap}.feedback-entry small{font-size:12px;color:#8a7953}.feedback-entry p{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px;line-height:1.8}.feedback-entry .coach-actions{margin-bottom:0}
</style>
