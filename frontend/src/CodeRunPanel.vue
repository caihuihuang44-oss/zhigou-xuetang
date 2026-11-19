<template>
  <section class="code-run-panel" aria-label="已保存代码的真实运行结果">
    <div class="run-heading"><div><h4>编译与运行</h4><p>运行当前已保存的代码版本，编辑区草稿保持原样。</p></div><button type="button" :disabled="loading || running" @click="load">{{ loading ? '正在刷新…' : '刷新运行记录' }}</button></div>
    <p v-if="error" class="run-error" role="alert">{{ error }}</p>
    <p v-if="feedbackPending" class="run-note">这道题正在核实，暂时暂停运行。已有运行记录仍可查看。</p>
    <p v-if="supported === false" class="run-note">这道题尚无可靠的运行用例，可先结合参考实现和 AI 静态建议修改。</p>
    <p v-else-if="supported === null" class="run-muted">{{ loading ? '正在读取当前版本与运行环境…' : '当前版本的运行信息尚未读取成功，请刷新重试。' }}</p>
    <template v-if="supported === true">
      <p v-if="!runner.available" class="run-note">{{ runner.message || '运行环境暂不可用，请刷新后重试。' }}<span v-if="result"> 下方保留上次运行记录。</span></p>
      <div class="run-actions"><button class="run-primary" type="button" :disabled="!runner.available || loading || running || feedbackPending" @click="runCode">{{ running ? '正在编译与运行…' : result ? '查看本版已保存结果' : '运行已保存代码' }}</button><small v-if="runner.runtime">{{ runner.runtime }}</small></div>
    </template>
    <div v-if="runData" class="run-result">
      <div class="result-heading"><strong>{{ runData.statusLabel }}</strong><span v-if="runData.countLabel">{{ runData.countLabel }}</span><small>{{ formatTime(runData.createdAt) }}</small></div>
      <p v-if="runData.message" class="run-result-message">{{ runData.message }}</p>
      <p v-if="runData.scope" class="run-muted">用例范围：{{ runData.scope }}</p>
      <p class="run-boundary">通过数只对应本次列出的测试用例，不代表程序在所有输入下都正确，也不直接证明已经掌握知识点。</p>
      <details v-if="runData.compilerOutput" class="run-diagnostics" :open="runData.status !== 'tested'"><summary>编译诊断</summary><pre>{{ runData.compilerOutput }}</pre></details>
      <div v-if="runData.cases.length" class="run-cases">
        <details v-for="(sample,index) in runData.cases" :key="index" class="run-case">
          <summary><span>{{ sample.title }}</span><b :class="sample.tone">{{ sample.statusLabel }}</b></summary>
          <p v-if="sample.message" class="case-message">{{ sample.message }}</p>
          <dl><dt>输入 / 调用条件</dt><dd><pre>{{ sample.input }}</pre></dd><dt>预期输出</dt><dd><pre>{{ sample.expected }}</pre></dd><dt>实际输出</dt><dd><pre>{{ sample.actual || '（无输出）' }}</pre></dd></dl>
          <details v-if="sample.stderr" class="run-diagnostics"><summary>运行诊断（标准错误）</summary><pre>{{ sample.stderr }}</pre></details>
        </details>
      </div>
    </div>
    <p v-else-if="supported === true && !loading" class="run-muted">这一版还没有运行记录。点击运行后，这里会展示实际编译诊断和用例结果。</p>
  </section>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
const props=defineProps({request:Function,attemptId:Number,feedbackPending:Boolean})
const emit=defineEmits(['busy','updated'])
const runner=ref({available:false,message:'',runtime:''}),supported=ref(null),result=ref(null)
const loading=ref(false),running=ref(false),error=ref('')
let disposed=false,version=0
const text=value=>typeof value==='string'?value:''
const object=value=>value!==null && typeof value==='object' && !Array.isArray(value)
const validResult=value=>object(value) && ['tested','compile_error','compile_timeout','output_limit','runtime_error'].includes(value.status)
async function request(url,body,timeout=15000) {
  const options={signal:AbortSignal.timeout(timeout)}
  if(body!==undefined)Object.assign(options,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
  const response=await props.request(url,options)
  let payload
  try{payload=await response.json()}catch{throw new Error('运行服务返回内容无法读取，请刷新重试。')}
  if(!response.ok)throw new Error(text(payload?.detail) || '运行服务暂不可用，请稍后重试。')
  return payload
}
async function load() {
  if(disposed || running.value)return
  const token=++version
  loading.value=true;error.value=''
  const [environment,history]=await Promise.allSettled([
    request('/api/programming/runner-status'),
    request(`/api/programming/attempts/${props.attemptId}/run`),
  ])
  if(disposed || token!==version)return
  const errors=[]
  if(environment.status==='fulfilled' && object(environment.value) && typeof environment.value.available==='boolean') {
    runner.value={available:environment.value.available,message:text(environment.value.message),runtime:text(environment.value.runtime)}
  } else {
    runner.value={available:false,message:'暂时无法确认运行环境，请刷新重试。',runtime:''}
    errors.push(environment.status==='rejected'?environment.reason?.message:'运行环境信息不完整。')
  }
  if(history.status==='fulfilled' && object(history.value) && typeof history.value.supported==='boolean'
    && (history.value.result===null || validResult(history.value.result))) {
    supported.value=history.value.supported
    result.value=history.value.supported?history.value.result:null
  } else errors.push(history.status==='rejected'?history.reason?.message:'运行记录内容不完整，请刷新重试。')
  error.value=errors.filter(Boolean).join(' ')
  loading.value=false
}
async function runCode() {
  if(disposed || running.value || loading.value || supported.value!==true || !runner.value.available || props.feedbackPending)return
  const token=++version
  running.value=true;error.value='';emit('busy',true)
  try {
    const payload=await request(`/api/programming/attempts/${props.attemptId}/run`,{},70000)
    if(disposed || token!==version)return
    if(!validResult(payload))throw new Error('运行结果内容不完整，请刷新运行记录确认。')
    result.value=payload;emit('updated')
  }catch(err){
    if(!disposed && token===version)error.value=`本次运行未确认完成：${err.name==='TimeoutError'?'等待超时，请刷新记录查看结果或重试':err.message}${result.value?' 上次运行记录仍保留。':''}`
  }finally{
    if(!disposed && token===version){running.value=false;emit('busy',false)}
  }
}
const runData=computed(()=>{
  const value=result.value
  if(supported.value!==true || !validResult(value))return null
  const labels={tested:'用例运行完成',compile_error:'编译未通过',compile_timeout:'编译超时',output_limit:'输出超过限制',runtime_error:'运行异常'}
  const countValid=Number.isInteger(value.passed) && Number.isInteger(value.total) && value.total>0 && value.passed>=0 && value.passed<=value.total
  const cases=(Array.isArray(value.cases)?value.cases:[]).filter(object).map((sample,index)=>{
    let statusLabel='结果待核查',tone='case-unknown'
    if(sample.status==='timeout'){statusLabel='运行超时';tone='case-failed'}
    else if(sample.status==='runtime_error'){statusLabel='运行异常';tone='case-failed'}
    else if(sample.status==='output_limit'){statusLabel='输出超限';tone='case-failed'}
    else if(sample.status==='finished' && typeof sample.passed==='boolean'){statusLabel=sample.passed?'通过':'未通过';tone=sample.passed?'case-passed':'case-failed'}
    return {title:text(sample.title) || `用例 ${Number.isInteger(sample.number) && sample.number>0?sample.number:index+1}`,statusLabel,tone,
      input:text(sample.input),expected:text(sample.expected),actual:text(sample.actual),stderr:text(sample.stderr),message:text(sample.message)}
  })
  return {status:value.status,statusLabel:labels[value.status],countLabel:countValid?`${value.passed} / ${value.total} 项通过`:'',
    createdAt:value.created_at,message:text(value.message),scope:text(value.scope),compilerOutput:text(value.compiler_output),cases}
})
function formatTime(value) {
  const raw=text(value).trim().replace(' ','T'),date=new Date(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(raw)?raw:raw+'Z')
  if(Number.isNaN(date.getTime()))return '时间未记录'
  const parts=Object.fromEntries(new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).formatToParts(date).map(part=>[part.type,part.value]))
  return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}`
}
onMounted(load)
onBeforeUnmount(()=>{disposed=true;version++;emit('busy',false)})
</script>

<style scoped>
.code-run-panel{margin-top:22px;padding-top:20px;border-top:1px solid #dfe7d8;color:#3b594c;min-width:0}.run-heading,.run-actions,.result-heading{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.run-heading{justify-content:space-between;align-items:flex-start}.run-heading h4{font-size:17px;font-weight:500;margin:0}.run-heading p,.run-muted,.run-boundary,.run-actions small{font-size:11px;line-height:1.8;color:#80907c}.run-heading p{margin:7px 0 0}.run-heading button,.run-actions button{font:inherit;font-size:12px;border:1px solid #cfddce;border-radius:9px;background:#f8fbf4;color:#587d62;padding:9px 12px;cursor:pointer}.run-heading button:disabled,.run-actions button:disabled{opacity:.5;cursor:default}.run-actions{margin:14px 0}.run-actions .run-primary{background:#568d72;color:white;border-color:#568d72}.run-error,.run-note{font-size:12px;line-height:1.85;padding:11px 13px;border-radius:9px;overflow-wrap:anywhere}.run-error{background:#fff0e7;color:#9b5b43}.run-note{background:#f3f5e8;color:#78845f}.run-result{border:1px solid #dce6d5;border-radius:12px;padding:16px;background:#fbfdf7;margin-top:16px}.result-heading strong{font-size:14px;font-weight:500}.result-heading span{font-size:12px;color:#5e825c;background:#eaf3e3;padding:5px 8px;border-radius:6px}.result-heading small{margin-left:auto;font-size:11px;color:#8b9786}.run-result-message,.case-message{font-size:12px;line-height:1.8;white-space:pre-wrap;overflow-wrap:anywhere}.run-boundary{padding-bottom:10px;margin-bottom:10px;border-bottom:1px solid #e7ecdf}.run-diagnostics summary,.run-case summary{font-size:12px;line-height:1.8;color:#5b7d63;cursor:pointer}.run-case{border:1px solid #dfe7d8;border-radius:9px;padding:11px 12px;margin-top:9px;background:#fffffb}.run-case summary span{margin-right:12px;overflow-wrap:anywhere}.run-case summary b{font-size:11px;font-weight:500;white-space:nowrap}.case-passed{color:#528164}.case-failed{color:#a07149}.case-unknown{color:#86917b}.run-case dl{font-size:11px;line-height:1.8;margin:12px 0 0}.run-case dt{color:#8b9583;margin-top:8px}.run-case dd{margin:3px 0}.run-case pre,.run-diagnostics pre{font:12px/1.8 Consolas,'Courier New',monospace;tab-size:4;padding:10px;border-radius:7px;background:#f2f6ed;white-space:pre-wrap;overflow-wrap:anywhere;max-height:220px;overflow:auto;margin:6px 0}.run-heading button:focus-visible,.run-actions button:focus-visible,summary:focus-visible{outline:2px solid #5b8d70;outline-offset:3px}@media(max-width:650px){.run-result{padding:12px}.run-heading{gap:10px}.result-heading{gap:8px}.result-heading small{margin-left:0;flex-basis:100%}.run-case{padding:10px}.run-case pre,.run-diagnostics pre{font-size:11px}}
</style>
