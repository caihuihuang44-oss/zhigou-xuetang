<template>
  <section class="programming-lab">
    <div class="coding-intro">
      <div><h2>C 语言训练</h2><p>一边读题，一边实现。保存后可运行用例、查看评阅与版本记录。</p></div>
      <span class="language-pill">循序渐进 · 动手实践</span>
    </div>
    <p v-if="error" class="coding-error" role="alert">{{ error }}</p>
    <div v-if="loading" class="coding-card coding-loading">正在读取编程题与提交记录…</div>
    <button v-else-if="!questions.length" type="button" @click="load">重新读取编程题</button>
    <template v-else>
      <div class="coding-selector">
        <label><span>当前练习</span><select :value="selectedId" :disabled="busy || reviewing || running" @change="selectQuestion($event.target.value)"><option v-for="question in questions" :key="question.id" :value="question.id">{{ question.title }} · {{ question.source }}</option></select></label>
        <button type="button" :disabled="busy || reviewing || running" @click="load(true)">刷新记录</button>
      </div>
      <nav v-if="trainingStages.length" class="training-stages" aria-label="循序渐进的编程训练">
        <button v-for="stage in trainingStages" :key="stage.id" type="button" :class="{active:selectedId===stage.id}" :aria-current="selectedId===stage.id ? 'step' : undefined" :disabled="busy || reviewing || running" @click="selectQuestion(stage.id)">
          <span class="stage-number">{{ stage.stage_order }}</span>
          <span><b>{{ stage.stage_label }}</b><small>{{ stage.submission_count ? '已保存 '+stage.submission_count+' 版' : stage.stage==='completion' ? '补齐关键步骤' : stage.stage==='debug' ? '定位并修复错误' : '独立完成实现' }}</small></span>
          <span v-if="selectedId===stage.id" class="stage-current">当前</span>
        </button>
      </nav>
      <p class="coding-status" role="status">{{ notice || '选择左侧示例查看输入输出，在右侧编写代码。' }}</p>
      <div v-if="activeQuestion" class="coding-layout">
        <article class="coding-card problem-card">
          <header class="problem-heading">
            <div class="coding-tags"><span>{{ activeQuestion.knowledge_point }}</span><span>{{ activeQuestion.difficulty }}</span><span>{{ activeQuestion.source }}</span></div>
            <h3>{{ activeQuestion.title }}</h3>
          </header>
          <nav class="panel-tabs" aria-label="题目内容">
            <button v-for="tab in problemTabs" :key="tab.id" type="button" :class="{active:problemTab===tab.id}" :aria-pressed="problemTab===tab.id" :aria-controls="'problem-'+tab.id" @click="problemTab=tab.id">{{ tab.label }}<span v-if="tab.id==='examples'">{{ examples.length }}</span></button>
          </nav>
          <div v-show="problemTab==='description'" id="problem-description" class="panel-content" role="region" aria-label="题目说明" tabindex="0">
            <p class="problem-text">{{ activeQuestion.question }}</p>
            <template v-if="activeQuestion.requirements?.length"><h4>实现要求</h4><ul><li v-for="item in activeQuestion.requirements" :key="item">{{ item }}</li></ul></template>
            <button v-if="examples.length" type="button" class="text-action" @click="problemTab='examples'">查看输入输出示例 →</button>
          </div>
          <div v-show="problemTab==='examples'" id="problem-examples" class="examples-pane">
            <div class="panel-content" role="region" aria-label="当前调用示例" tabindex="0">
              <div v-if="activeExample" class="coding-example">
                <div class="example-title"><b>示例 {{ examplePage+1 }}</b><span>输入与预期输出</span></div>
                <small>输入 / 调用条件</small><pre>{{ activeExample.input }}</pre>
                <small>预期结果</small><pre>{{ activeExample.output }}</pre>
                <div v-if="activeExample.explanation" class="example-explanation"><b>说明</b><p>{{ activeExample.explanation }}</p></div>
              </div>
              <p v-else class="coding-muted">这道题暂未提供示例，请按题目说明和实现要求完成。</p>
            </div>
            <nav v-if="examples.length" class="example-pagination" aria-label="示例分页">
              <button type="button" :disabled="examplePage===0" @click="changeExample(-1)">‹ 上一页</button>
              <span role="status" aria-live="polite">示例 <b>{{ examplePage+1 }}</b> / {{ examples.length }}</span>
              <button type="button" :disabled="examplePage>=examples.length-1" @click="changeExample(1)">下一页 ›</button>
            </nav>
          </div>
          <div v-show="problemTab==='checklist'" id="problem-checklist" class="panel-content" role="region" aria-label="提交前自查" tabindex="0">
            <h4>提交前，检查一下</h4>
            <ul v-if="activeQuestion.checklist?.length" class="coding-checklist"><li v-for="item in activeQuestion.checklist" :key="item">{{ item }}</li></ul>
            <p v-else class="coding-muted">核对函数接口、边界情况与预期输出，再保存并验证代码。</p>
            <p class="coding-muted">自查用于梳理思路，实际结果请在保存后通过运行用例验证。</p>
          </div>
        </article>
        <div class="coding-card coding-workbench">
          <nav class="panel-tabs workbench-tabs" aria-label="编程工作区">
            <button v-for="tab in workbenchTabs" :key="tab.id" type="button" :class="{active:workbenchTab===tab.id}" :aria-pressed="workbenchTab===tab.id" :aria-controls="'workbench-'+tab.id" @click="workbenchTab=tab.id">
              {{ tab.label }}<span v-if="tab.id==='history'">{{ historyTotal }}</span><span v-if="(tab.id==='review' && reviewing) || (tab.id==='run' && running)" class="tab-progress">进行中</span>
            </button>
          </nav>
          <!-- Keep every pane mounted: changing pages must not cancel an in-flight run or reset the editor. -->
          <article v-show="workbenchTab==='code'" id="workbench-code" class="workbench-pane editor-pane" aria-label="代码编辑">
            <div class="coding-card-heading"><div><h3>{{ viewing ? '第 '+viewing.version+' 版 · 已保存' : '我的代码' }}</h3><small>{{ viewing ? '提交于 '+formatTime(viewing.created_at) : '草稿按账号与题目自动保留' }}</small></div><button v-if="!viewing && activeQuestion.starter_code" type="button" :disabled="busy || !!pending || !historyReady" @click="prepareTemplate">使用代码框架</button></div>
            <div v-if="templateConfirm" class="template-confirm"><span>替换当前草稿为初始框架？已提交记录不受影响。</span><button type="button" @click="useTemplate">替换草稿</button><button type="button" @click="templateConfirm=false">保留当前代码</button></div>
            <p v-if="feedbackPending" class="coding-notice">这道题正在核实，提交和 AI 评阅暂时暂停。已保存的代码仍可查看。</p>
            <CodeEditor :key="selectedId+':'+(viewing?.id || 'draft')" :model-value="viewing ? viewing.code : code" :language="activeQuestion.language" :disabled="!!viewing || busy || !!pending || !historyReady" :status="viewing ? 'saved' : busy ? 'saving' : pending ? 'pending' : !historyReady ? 'readonly' : 'editing'" @update:model-value="updateCode" />
            <div v-if="!viewing" class="coding-actions"><button class="coding-primary" type="button" :disabled="busy || !historyReady || !code.trim() || feedbackPending" @click="submit">{{ busy ? '正在保存代码…' : pending ? '重试保存这份代码' : '提交并保存代码' }}</button><span>{{ pending ? '等待确认，重试不会重复提交。' : '保存后可运行用例与请求评阅' }}</span></div>
            <div v-else class="coding-actions"><button class="coding-primary" type="button" :disabled="reviewing || running" @click="returnToDraft">{{ hasDraft ? '继续我的草稿' : '继续修改' }}</button><button type="button" @click="workbenchTab='run'">运行与验证 →</button><button type="button" @click="workbenchTab='review'">查看评阅</button></div>
          </article>
          <article v-show="workbenchTab==='review'" id="workbench-review" class="workbench-pane panel-content saved-feedback" aria-label="AI 评阅">
            <template v-if="viewing">
              <div class="coding-card-heading"><div><h3>复盘第 {{ viewing.version }} 版</h3><small>逐项修改，再保存新版本验证</small></div><button v-if="!viewing.review" class="coding-primary" type="button" :disabled="reviewing || running || feedbackPending" @click="review">{{ reviewing ? 'AI 正在分析…' : '请求 AI 代码评阅' }}</button></div>
              <CodeReviewPanel v-if="viewing.review" :details="viewing.review_details" :legacy-review="viewing.review" :render-markdown="renderMarkdown" @edit="returnToDraft" />
              <p v-else class="coding-muted">{{ reviewing ? '正在分析问题位置、修改提示与待验证用例，你可以切回代码页查看实现。' : '代码已保存。先自行对照参考解法，或请求 AI 帮你分析具体问题。' }}</p>
              <p class="coding-disclaimer">AI 评阅提供静态建议；实际输出与测试结果请查看“运行结果”。</p>
              <details class="reference-details"><summary>对照参考实现与思路</summary><p>{{ viewing.analysis || '该题未保存解析。请结合题目要求核对。' }}</p><pre>{{ viewing.reference_answer || '该题未保存参考代码。' }}</pre></details>
            </template>
            <div v-else class="pane-empty"><span class="empty-symbol" aria-hidden="true">✧</span><h3>保存第一版，再一起复盘</h3><p>提交代码后，可查看问题位置、修改建议与参考实现。</p><button type="button" @click="workbenchTab='code'">返回编写代码</button></div>
          </article>
          <article v-show="workbenchTab==='run'" id="workbench-run" class="workbench-pane panel-content run-card" aria-label="运行结果">
            <CodeRunPanel v-if="viewing" :key="viewing.id" :request="props.request" :attempt-id="viewing.id" :feedback-pending="feedbackPending" @busy="running=$event" @updated="emit('updated')" />
            <div v-else class="pane-empty"><span class="empty-symbol" aria-hidden="true">▷</span><h3>保存代码，验证你的思路</h3><p>课程内置题支持运行 C 代码，查看编译信息、实际输出与用例结果。</p><button type="button" @click="workbenchTab='code'">返回编写代码</button></div>
          </article>
          <article v-show="workbenchTab==='history'" id="workbench-history" class="workbench-pane panel-content coding-history" aria-label="版本记录">
            <div class="coding-card-heading"><div><h3>本题提交记录</h3><small>已加载 {{ questionAttempts.length }} / {{ historyTotal }} 版 · 点击版本查看代码</small></div></div>
            <p v-if="historyLoading" class="coding-muted" role="status">正在读取本题记录…</p>
            <p v-else-if="!historyReady" class="coding-muted">读取失败，草稿仍保留。请点击“刷新记录”重试。</p>
            <div v-else-if="!questionAttempts.length" class="pane-empty"><span class="empty-symbol" aria-hidden="true">↺</span><h3>每一次修改，都有迹可循</h3><p>提交第一版代码后，这里会保留版本记录，并支持比较两版代码。</p><button type="button" @click="workbenchTab='code'">开始编写</button></div>
            <button v-for="attempt in questionAttempts" :key="attempt.id" type="button" :class="{selected:viewing?.id===attempt.id}" :disabled="busy || reviewing || running || !historyReady" @click="viewAttempt(attempt)"><span><b>第 {{ attempt.version }} 版</b><small>{{ formatTime(attempt.created_at) }}</small></span><span class="history-review-label">{{ attempt.review ? '已有 AI 评阅' : '代码已保存' }}</span><b>查看 →</b></button>
            <button v-if="historyMore" type="button" :disabled="historyLoading || busy || reviewing || running" @click="loadMore">{{ historyLoading ? '正在加载…' : '加载更早的版本 ↓' }}</button>
            <details v-if="questionAttempts.length >= 2" class="version-comparison">
              <summary>对比两版代码</summary>
              <div class="comparison-selectors"><label>修改前<select v-model.number="compareOld"><option v-for="attempt in questionAttempts" :key="attempt.id" :value="attempt.id">第 {{ attempt.version }} 版 · {{ formatTime(attempt.created_at) }}</option></select></label><label>修改后<select v-model.number="compareNew"><option v-for="attempt in questionAttempts" :key="attempt.id" :value="attempt.id">第 {{ attempt.version }} 版 · {{ formatTime(attempt.created_at) }}</option></select></label></div>
              <template v-if="comparison">
                <p class="comparison-stats"><span>＋新增 {{ comparison.added }} 行</span><span>−移除 {{ comparison.removed }} 行</span></p>
                <p v-if="!comparison.added && !comparison.removed" class="coding-muted">两版代码内容相同。</p>
                <p v-if="comparison.simplified" class="coding-muted">改动较多，按代码段展示移除和新增内容。</p>
                <div class="code-diff" tabindex="0" role="region" aria-label="代码版本差异，左列旧行号，右列新行号"><div v-for="(line,index) in comparison.rows" :key="index" class="diff-row" :class="'diff-'+line.kind"><span class="diff-number">{{ line.oldLine ?? '' }}</span><span class="diff-number">{{ line.newLine ?? '' }}</span><span class="diff-sign">{{ line.kind==='added' ? '+' : line.kind==='removed' ? '−' : ' ' }}</span><code>{{ line.text || ' ' }}</code></div></div>
              </template>
              <p class="coding-muted">仅对比已保存版本。需要更早的代码时，先加载历史记录；当前草稿保留。</p>
            </details>
          </article>
        </div>
      </div>
    </template>
  </section>
</template>

<script setup>
import CodeEditor from './CodeEditor.vue'
import CodeReviewPanel from './CodeReviewPanel.vue'
import CodeRunPanel from './CodeRunPanel.vue'
import { compareCodeVersions } from './codeDiff.js'
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
const props=defineProps({request:Function,studentId:String,planId:Number,initialQuestionId:{type:String,default:''},initialCode:{type:String,default:''},initialAttemptId:{type:Number,default:null},renderMarkdown:Function})
const emit=defineEmits(['updated'])
const questions=ref([]),attempts=ref([]),selectedId=ref(''),code=ref(''),pending=ref(null),viewing=ref(null)
const loading=ref(false),busy=ref(false),reviewing=ref(false),error=ref(''),notice=ref(''),templateConfirm=ref(false),hasDraft=ref(false)
const running=ref(false)
const problemTab=ref('description'),workbenchTab=ref('code'),exampleIndex=ref(0)
const problemTabs=[{id:'description',label:'题目说明'},{id:'examples',label:'调用示例'},{id:'checklist',label:'提交自查'}]
const workbenchTabs=[{id:'code',label:'编写代码'},{id:'review',label:'AI 评阅'},{id:'run',label:'运行结果'},{id:'history',label:'版本记录'}]
const historyLoading=ref(false),historyReady=ref(false),historyTotal=ref(0),historyMore=ref(false),historyCursor=ref(null)
const compareOld=ref(null),compareNew=ref(null)
let disposed=false,version=0,historyVersion=0
const currentQuestion=computed(()=>questions.value.find(item=>item.id===selectedId.value))
const trainingStages=computed(()=>currentQuestion.value?.topic_id ? questions.value.filter(item=>item.topic_id===currentQuestion.value.topic_id).sort((a,b)=>a.stage_order-b.stage_order) : [])
const activeQuestion=computed(()=>viewing.value?.question || currentQuestion.value)
const examples=computed(()=>activeQuestion.value?.examples || [])
const examplePage=computed(()=>Math.min(exampleIndex.value,Math.max(0,examples.value.length-1)))
const activeExample=computed(()=>examples.value[examplePage.value])
function changeExample(offset){exampleIndex.value=Math.max(0,Math.min(examplePage.value+offset,examples.value.length-1))}
function resetPages(){problemTab.value='description';workbenchTab.value='code';exampleIndex.value=0}
const questionAttempts=computed(()=>attempts.value.filter(item=>item.question_id===selectedId.value))
const feedbackPending=computed(()=>!!(currentQuestion.value?.feedback_pending || viewing.value?.feedback_pending))
const comparison=computed(()=>{
  const old=questionAttempts.value.find(item=>item.id===compareOld.value),next=questionAttempts.value.find(item=>item.id===compareNew.value)
  return old && next ? compareCodeVersions(old.code,next.code) : null
})
function draftKey(id=selectedId.value){return `eduagent.programming.v1:${props.studentId}:${id}`}
function latest(id=selectedId.value){return attempts.value.find(item=>item.question_id===id)}
async function request(url,body,timeout) {
  const options=body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}
  if(timeout)options.signal=AbortSignal.timeout(timeout)
  const response=await props.request(url,options)
  if(!response.ok){let detail;try{detail=(await response.json()).detail}catch{};throw new Error(typeof detail==='string'?detail:'请求失败，请稍后重试。')}
  return response.json()
}
function saveDraft(){
  if(!selectedId.value || viewing.value)return
  hasDraft.value=true
  try{localStorage.setItem(draftKey(),JSON.stringify({code:code.value,pending:pending.value,baseline:latest()?.id ?? null}));notice.value='代码草稿已保存在当前浏览器。'}
  catch{notice.value='浏览器无法保存草稿，请尽快提交代码并避免刷新。'}
}
function updateCode(value){if(disposed || viewing.value || busy.value || pending.value || !historyReady.value)return;code.value=value;saveDraft()}
function restoreDraft(){
  pending.value=null;viewing.value=null;code.value='';hasDraft.value=false;templateConfirm.value=false
  let draft;try{draft=JSON.parse(localStorage.getItem(draftKey()) || 'null')}catch{}
  const saved=latest()
  if(draft && typeof draft.code==='string' && draft.code.length<=10000){
    const frozen=draft.pending
    const validPending=frozen?.question_id===selectedId.value && typeof frozen.code==='string' && frozen.code.length<=10000 && typeof frozen.submission_id==='string'
    const confirmed=validPending && attempts.value.find(item=>item.submission_id===frozen.submission_id)
    if(confirmed){viewing.value=confirmed;try{localStorage.removeItem(draftKey())}catch{};notice.value='已恢复上次成功保存的代码。';return}
    // Never discard a user's draft because another tab submitted a newer attempt.
    code.value=validPending?frozen.code:draft.code;pending.value=validPending?frozen:null;hasDraft.value=true
    notice.value=pending.value?'已恢复待确认的提交，可重试保存。':'已恢复本题代码草稿。';return
  }
  if(saved){viewing.value=saved;notice.value='已恢复本题最近一次提交。'}
  else if(historyReady.value && currentQuestion.value?.stage && currentQuestion.value.stage!=='implementation'){
    code.value=currentQuestion.value.starter_code || '';saveDraft();notice.value='已准备本阶段代码，请按题目要求补全或改错。'
  }
}
function resetComparison(){
  const ids=questionAttempts.value.map(item=>item.id)
  if(!ids.includes(compareNew.value))compareNew.value=ids[0] ?? null
  if(!ids.includes(compareOld.value))compareOld.value=ids[1] ?? ids[0] ?? null
}
async function fetchHistory(append=false){
  const id=selectedId.value,token=++historyVersion
  historyLoading.value=true
  if(!append)historyReady.value=false
  try{
    const page=await request('/api/programming/attempts?question_id='+encodeURIComponent(id)+'&page_size=10'+(append && historyCursor.value?'&before_id='+historyCursor.value:''))
    if(disposed || token!==historyVersion || selectedId.value!==id)return false
    const records=page.attempts || []
    attempts.value=append?[...attempts.value,...records.filter(item=>!attempts.value.some(old=>old.id===item.id))]:records
    attempts.value.sort((a,b)=>b.id-a.id)
    historyTotal.value=Math.max(page.total ?? records.length,attempts.value.length,append?historyTotal.value:0)
    historyMore.value=!!page.has_more;historyCursor.value=page.next_before_id ?? null
    historyReady.value=true;resetComparison();return true
  }catch(err){if(!disposed && token===historyVersion)error.value=err.message;return false}
  finally{if(!disposed && token===historyVersion)historyLoading.value=false}
}
async function selectQuestion(id){
  if(busy.value || reviewing.value || running.value || !questions.value.some(item=>item.id===id))return
  if(!viewing.value && selectedId.value && (hasDraft.value || code.value || pending.value))saveDraft()
  resetPages();selectedId.value=id;error.value='';notice.value='';attempts.value=[];historyReady.value=false;historyTotal.value=0;historyMore.value=false;historyCursor.value=null
  compareOld.value=compareNew.value=null;restoreDraft()
  if(await fetchHistory())restoreDraft()
}
async function loadMore(){if(historyLoading.value || busy.value || reviewing.value || running.value || !historyMore.value)return;error.value='';await fetchHistory(true)}
async function load(preserve=false){
  if(busy.value || reviewing.value || running.value)return
  const token=++version;loading.value=true;error.value=''
  try{
    const catalog=await request('/api/programming/questions'+(props.planId?'?plan_id='+props.planId:''))
    if(disposed || token!==version)return
    questions.value=catalog.questions || []
    if(preserve && currentQuestion.value){
      if(await fetchHistory()){
        if(viewing.value){viewing.value=attempts.value.find(item=>item.id===viewing.value.id) || viewing.value;mergeAttempt(viewing.value)}
        notice.value='题目与记录已刷新，当前代码保留。'
      }
      return
    }
    const id=questions.value.find(item=>item.id===props.initialQuestionId)?.id || questions.value.find(item=>item.stage==='completion')?.id || questions.value[0]?.id || ''
    if(!id)return
    await selectQuestion(id)
    if(disposed || token!==version || !historyReady.value)return
    if(props.initialAttemptId){
      const saved=await request('/api/programming/attempts/'+props.initialAttemptId)
      if(disposed || token!==version || selectedId.value!==id)return
      if(saved.question_id!==id)throw new Error('这份记录不属于当前编程题，请从历史记录重新选择。')
      mergeAttempt(saved);viewAttempt(saved);notice.value='已打开完成今日任务时保存的代码。';return
    }
    if(props.initialCode && props.initialQuestionId===selectedId.value){
      if(!hasDraft.value){viewing.value=null;code.value=props.initialCode.slice(0,10000);saveDraft();notice.value='已带入题库中的代码，可以继续修改并单独提交。'}
      else if(code.value!==props.initialCode)notice.value='已恢复编程区草稿；题库中原有代码仍保留在题库中。'
    }
  }catch(err){if(!disposed && token===version)error.value=err.message}
  finally{if(!disposed && token===version)loading.value=false}
}
function prepareTemplate(){if(code.value.trim()){templateConfirm.value=true;return}useTemplate()}
function useTemplate(){if(viewing.value || busy.value || pending.value || !historyReady.value)return;code.value=currentQuestion.value?.starter_code || '';templateConfirm.value=false;saveDraft()}
function viewAttempt(attempt){if(busy.value || reviewing.value || running.value || !historyReady.value)return;if(!viewing.value && (hasDraft.value || code.value || pending.value))saveDraft();viewing.value=attempt;workbenchTab.value='code';exampleIndex.value=0;templateConfirm.value=false;error.value=''}
function returnToDraft(){
  if(reviewing.value || running.value || !viewing.value)return
  const saved=viewing.value;viewing.value=null;workbenchTab.value='code';exampleIndex.value=0;error.value=''
  if(!hasDraft.value){code.value=saved.code;pending.value=null;saveDraft();notice.value='已复制为新的草稿，原提交保留。'}
}
function mergeAttempt(attempt){attempts.value=[attempt,...attempts.value.filter(item=>item.id!==attempt.id)].sort((a,b)=>b.id-a.id);historyTotal.value=Math.max(historyTotal.value,attempt.version || attempts.value.length);const question=questions.value.find(item=>item.id===attempt.question_id);if(question)question.submission_count=Math.max(question.submission_count || 0,attempt.version || 1);resetComparison()}
async function submit(){
  if(busy.value || viewing.value || !historyReady.value || !code.value.trim() || feedbackPending.value)return
  pending.value ||= {question_id:selectedId.value,code:code.value,submission_id:crypto.randomUUID()}
  saveDraft();busy.value=true;error.value=''
  try{
    const saved=await request('/api/programming/submit',pending.value)
    if(disposed)return
    mergeAttempt(saved);viewing.value=saved;pending.value=null;hasDraft.value=false
    try{localStorage.removeItem(draftKey())}catch{}
    notice.value='代码已保存到服务器，可以对照参考实现或请求 AI 评阅。';emit('updated')
  }catch(err){if(!disposed)error.value=`代码尚未确认保存：${err.message}。草稿保留，可重试同一次提交。`}
  finally{if(!disposed)busy.value=false}
}
async function review(){
  if(reviewing.value || running.value || !viewing.value || viewing.value.review || feedbackPending.value)return
  const id=viewing.value.id;reviewing.value=true;error.value=''
  try{
    const saved=await request(`/api/programming/attempts/${id}/review`,{},120000)
    if(disposed)return
    mergeAttempt(saved);if(viewing.value?.id===id)viewing.value=saved
    notice.value='AI 评阅已保存。修改并保存新版本后，可在“运行结果”中验证。'
  }catch(err){if(!disposed)error.value=`代码已保存，AI 评阅尚未完成：${err.name==='TimeoutError'?'等待超时，可稍后刷新记录或重试':err.message}`}
  finally{if(!disposed)reviewing.value=false}
}
function formatTime(value){
  const text=String(value || '').trim().replace(' ','T'),date=new Date(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(text)?text:text+'Z')
  if(Number.isNaN(date.getTime()))return '时间未记录'
  const fields=Object.fromEntries(new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).formatToParts(date).map(part=>[part.type,part.value]))
  return `${fields.year}-${fields.month}-${fields.day} ${fields.hour}:${fields.minute}`
}
onMounted(load)
onBeforeUnmount(()=>{disposed=true;version++;historyVersion++})
</script>

<style scoped>
.programming-lab{display:flex;flex-direction:column;gap:10px;height:calc(100dvh - 152px);min-height:540px;padding-top:12px;color:#38564b}
.coding-intro{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-shrink:0}
.coding-intro h2{font-size:19px;font-weight:600;margin:0 0 3px;letter-spacing:.02em}
.coding-intro p{color:#7c8e83;font-size:12px;margin:0;line-height:1.6}
.language-pill{background:#e9f2ec;color:#548574;border-radius:20px;padding:7px 12px;font-size:11px;white-space:nowrap}
.coding-selector{display:flex;align-items:center;gap:12px;flex-shrink:0}
.coding-selector label{display:flex;gap:12px;align-items:center;flex:1;min-width:0;font-size:13px}
.coding-selector label>span{white-space:nowrap;color:#778a7e}
.coding-selector select{min-width:0;flex:1;width:100%;background:#fffefa}
button,select{font:inherit;font-size:13px;border:1px solid #d0dfd3;border-radius:9px;padding:9px 12px;background:#fbfdf9;color:#507662}
button{cursor:pointer;transition:background .15s,border-color .15s}
button:hover:not(:disabled){background:#edf5ef;border-color:#8db19b}
button:disabled{opacity:.48;cursor:default}
button:focus-visible,select:focus-visible,summary:focus-visible,[tabindex]:focus-visible{outline:2px solid #548f7a;outline-offset:3px}
.coding-primary{background:#548f7a;color:#fff;border-color:#548f7a}
.coding-primary:hover:not(:disabled){background:#447d69;color:#fff}
.training-stages{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;flex-shrink:0}
.training-stages button{display:flex;gap:10px;align-items:center;text-align:left;padding:7px 12px;background:#f8faf6}
.training-stages button.active{background:#eaf4ed;border-color:#6b9e86}
.stage-number{display:grid;place-items:center;flex-shrink:0;width:26px;height:26px;border-radius:50%;background:#e7eee5;color:#779381;font-size:13px}
.active .stage-number{background:#548f7a;color:#fff}
.training-stages b{display:block;font-size:13px;font-weight:600}
.training-stages small{display:block;font-size:11px;color:#809185;margin-top:2px}
.stage-current{margin-left:auto;color:#548f7a;font-size:11px}
.coding-status{flex-shrink:0;font-size:11px;color:#6c8573;line-height:1.6;margin:-2px 0;overflow-wrap:anywhere}
.coding-layout{display:grid;grid-template-columns:minmax(280px,.85fr) minmax(400px,1.35fr);gap:16px;flex:1;min-height:0}
.coding-card{background:#fffefa;border:1px solid #e0e7dd;border-radius:16px;box-shadow:0 5px 20px #254e3308;min-width:0}
.coding-loading{padding:28px}
.problem-card,.coding-workbench{display:flex;flex-direction:column;min-height:0;overflow:hidden}
.problem-heading{padding:18px 20px 14px;flex-shrink:0}
.coding-card h3{font-size:17px;font-weight:600;line-height:1.5;margin:0}
.coding-card h4{font-size:14px;margin:20px 0 10px}
.coding-tags{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px}
.coding-tags span{background:#eef4eb;color:#6e8c70;font-size:11px;padding:4px 7px;border-radius:5px}
.panel-tabs{display:flex;align-items:stretch;gap:4px;border-bottom:1px solid #e4ebe2;padding:0 12px;flex-shrink:0;background:#fbfcf8}
.panel-tabs button{position:relative;flex:1;display:flex;align-items:center;justify-content:center;gap:6px;border:0;border-radius:0;padding:13px 5px;background:transparent;white-space:nowrap;color:#829087;font-size:13px}
.panel-tabs button.active{color:#3f806c;font-weight:600;background:transparent}
.panel-tabs button.active::after{content:'';position:absolute;bottom:-1px;left:12px;right:12px;height:3px;background:#609984;border-radius:4px 4px 0 0}
.panel-tabs button:hover{background:#f0f6ef}
.panel-tabs button>span{padding:1px 5px;background:#eaf0e7;border-radius:5px;font-size:10px;font-weight:400}
.panel-tabs button .tab-progress{background:#e5f1e8;color:#3c7c58}
.panel-content{min-height:0;overflow:auto;padding:18px 20px;flex:1;scrollbar-width:thin;scrollbar-color:#c8d6c9 transparent;overflow-wrap:anywhere;overscroll-behavior:contain}
.problem-text{font-size:14px;line-height:1.85;white-space:pre-wrap;margin:0}
.coding-card li{font-size:13px;line-height:1.85;margin-bottom:9px}
.coding-card ul{padding-left:19px}
.text-action{margin-top:12px;font-size:12px;color:#4c8b73;background:#f3f8f0}
.examples-pane{display:flex;flex-direction:column;min-height:0;flex:1}
.example-title{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:20px}
.example-title b{font-size:14px;color:#43836d}
.example-title span{font-size:11px;color:#819381}
.coding-example small{display:block;color:#778b79;font-size:12px;margin:16px 0 8px}
.coding-example pre,.reference-details pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.8 Consolas,monospace;color:#3c5e4c;background:#f3f7ef;border:1px solid #e4ecdf;padding:12px 14px;border-radius:9px;margin:0}
.example-explanation{margin-top:22px;border-top:1px dashed #dce6d8;padding-top:15px}
.example-explanation b{font-size:12px;color:#63816a}
.coding-example p{font-size:13px;color:#7a8c79;line-height:1.8;margin:7px 0 0}
.example-pagination{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:12px 16px;border-top:1px solid #e4ebe2;flex-shrink:0;background:#fbfcf8}
.example-pagination>span{font-size:12px;color:#7a8d7e;white-space:nowrap}
.example-pagination b{color:#427e69}
.example-pagination button{font-size:12px;padding:8px 10px}
.coding-checklist{list-style:none;padding:0!important}
.coding-checklist li{position:relative;padding:12px 12px 12px 33px;background:#f5f8f1;border-radius:9px}
.coding-checklist li::before{content:'✓';position:absolute;left:12px;color:#6f9c7a}
.workbench-pane{min-height:0;flex:1}
.editor-pane{display:flex;flex-direction:column;padding:12px 14px;overflow:auto;scrollbar-width:thin}
.coding-card-heading{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:10px;flex-wrap:wrap;flex-shrink:0}
.coding-card-heading small{display:block;font-size:11px;color:#839486;margin-top:4px;line-height:1.6}
.coding-card-heading button{font-size:12px}
.editor-pane :deep(.code-editor){display:flex;flex-direction:column;flex:1;min-height:200px;border-radius:10px}
.editor-pane :deep(.editor-body){flex:1;height:auto;min-height:120px}
.editor-pane :deep(.editor-heading){padding:9px 12px;flex-shrink:0}
.editor-pane :deep(.editor-help){font-size:10px;line-height:1.6;padding:7px 10px;flex-shrink:0}
.coding-actions{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:10px;flex-shrink:0}
.coding-actions span,.coding-disclaimer{font-size:11px;color:#879582;line-height:1.8}
.coding-disclaimer{margin:14px 0}
.coding-error{flex-shrink:0;margin:0;padding:10px 14px;border-radius:10px;color:#a45242;background:#fff0e8;font-size:13px;line-height:1.7}
.coding-notice{padding:10px 12px;border-radius:9px;background:#edf4e8;color:#648463;font-size:12px;line-height:1.7;flex-shrink:0}
.coding-muted{font-size:13px;color:#7e907a;line-height:1.8}
.reference-details{padding-top:18px;margin-top:20px;border-top:1px solid #e3ebdc}
summary{cursor:pointer;font-size:13px;color:#547d68}
.reference-details p{font-size:13px;line-height:1.8}
.pane-empty{display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:250px;height:100%;text-align:center;padding:24px;box-sizing:border-box}
.empty-symbol{display:grid;place-items:center;width:54px;height:54px;border-radius:18px;background:#edf4e8;color:#7a9a76;font-size:28px;margin-bottom:18px}
.pane-empty p{font-size:13px;color:#85917f;line-height:1.9;max-width:340px;margin:10px 0 20px}
.coding-history>button{display:flex;align-items:center;justify-content:space-between;gap:10px;width:100%;margin-top:9px;text-align:left}
.coding-history>button small{display:block;color:#8a9a89;font-size:11px;margin-top:5px}
.coding-history .selected{border-color:#78a18a;background:#eff7ed}
.coding-history b{font-weight:500}
.history-review-label{margin-left:auto;font-size:11px;color:#7d947d}
.template-confirm{display:flex;flex-wrap:wrap;gap:8px;align-items:center;background:#fff5df;padding:10px;margin-bottom:12px;border-radius:9px;font-size:12px;flex-shrink:0}
.version-comparison{margin-top:22px;border-top:1px solid #dce7df;padding-top:18px}
.comparison-selectors{display:flex;gap:12px;margin-top:16px;flex-wrap:wrap}
.comparison-selectors label{display:grid;gap:7px;flex:1;min-width:150px;font-size:12px;color:#718575}
.comparison-selectors select{min-width:0;width:100%}
.comparison-stats{display:flex;gap:18px;font-size:12px}
.comparison-stats span:first-child{color:#337b53}
.comparison-stats span:last-child{color:#a35a44}
.code-diff{max-height:360px;overflow:auto;border:1px solid #dce5dc;border-radius:10px;background:#fcfdf9;padding:9px 0}
.diff-row{display:flex;min-width:max-content;font:12px/1.8 Consolas,monospace}
.diff-number{width:34px;flex-shrink:0;text-align:right;color:#849388;user-select:none}
.diff-sign{width:24px;flex-shrink:0;text-align:center;user-select:none}
.diff-row code{padding-right:16px;font:inherit;white-space:pre;tab-size:4}
.diff-added{background:#e6f4e7;color:#2c6541}
.diff-removed{background:#fff0e8;color:#95513f}
.run-card :deep(.code-run-panel){margin-top:0;padding-top:0;border-top:0}
@media(max-height:720px){
  .coding-intro p{display:none}
  .training-stages button{padding:6px 10px;gap:8px}
  .training-stages small{display:none}
  .stage-number{width:22px;height:22px;font-size:12px}
  .editor-pane :deep(.editor-help){display:none}
}
@media(max-width:1200px){
  .coding-layout{grid-template-columns:minmax(260px,1fr) minmax(360px,1.3fr);gap:12px}
  .stage-current{display:none}
  .problem-heading,.panel-content{padding:16px}
  .panel-tabs{padding:0 7px}
  .panel-tabs button{font-size:12px;gap:4px}
}
@media(max-width:1050px){
  .programming-lab{height:auto;min-height:0}
  .coding-layout{grid-template-columns:1fr;flex:none}
  .problem-card{height:430px}
  .coding-workbench{height:590px}
  .language-pill{display:none}
}
@media(max-width:650px){
  .programming-lab{gap:10px;padding-top:12px}
  .coding-intro h2{font-size:18px}
  .coding-intro p{font-size:12px}
  .coding-selector{gap:8px}
  .coding-selector label>span{display:none}
  .coding-selector button{white-space:nowrap}
  .training-stages{gap:6px}
  .training-stages button{padding:9px 6px;gap:6px;justify-content:center}
  .stage-number{width:21px;height:21px;font-size:11px}
  .training-stages b{font-size:12px;font-weight:500}
  .training-stages small{display:none}
  .problem-card{height:400px}
  .coding-workbench{height:580px}
  .editor-pane{padding:14px 12px}
  .panel-tabs{gap:0;padding:0 5px}
  .workbench-tabs button{flex-wrap:wrap;gap:3px}
  .coding-actions{gap:8px}
  .coding-actions button{font-size:12px}
  .coding-history>button{flex-wrap:wrap}
  .pane-empty{padding:15px}
}
@media(prefers-reduced-motion:reduce){button{transition:none}}
</style>
