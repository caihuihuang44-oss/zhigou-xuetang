<template>
  <section class="code-review-panel" aria-label="AI 代码修改建议">
    <div class="review-heading"><span class="review-badge">AI 静态建议</span><button v-if="reviewData || legacyText" type="button" @click="emit('edit')">继续修改代码 →</button></div>
    <p class="review-boundary">以下建议来自代码阅读，不表示已经运行或测试通过。运行证据请查看真实判题结果。</p>
    <template v-if="reviewData">
      <p class="review-summary">{{ reviewData.summary }}</p>
      <section v-if="reviewData.previous.length" class="previous-review" aria-label="前版问题跟进">
        <div class="review-section-heading"><h4>前版问题跟进</h4><small>{{ reviewData.baseLabel }}</small></div>
        <p class="review-muted">下面的代码位置和片段来自前版，修改情况是 AI 对本版代码的判断。</p>
        <article v-for="(issue,index) in reviewData.previous" :key="issue.key" class="previous-issue">
          <div class="issue-heading"><b>前版问题 {{ index + 1 }}</b><span class="review-status" :class="'status-'+issue.status">{{ issue.statusLabel }}</span></div>
          <p class="issue-location">{{ issue.location }}<span v-if="issue.lineLabel"> · {{ issue.lineLabel }}</span></p>
          <p><span class="field-label">原问题：</span>{{ issue.originalReason || '原问题说明未记录。' }}</p>
          <p><span class="field-label">本次核查：</span>{{ issue.reason || '本次未提供判断依据，请结合代码核查。' }}</p>
          <details v-if="issue.excerpt" class="review-fold"><summary>查看前版代码片段</summary><pre><code>{{ issue.excerpt }}</code></pre></details>
        </article>
      </section>
      <section class="current-review" aria-label="本版修改建议">
        <div class="review-section-heading"><h4>本版需要关注</h4><small>{{ reviewData.issues.length }} 项建议</small></div>
        <p v-if="!reviewData.issues.length" class="review-muted">本次静态分析未列出具体问题，仍需通过编译和测试核对实现。</p>
        <article v-for="(issue,index) in reviewData.issues" :key="issue.key" class="review-issue">
          <div class="issue-heading"><span class="issue-number">{{ String(index + 1).padStart(2,'0') }}</span><h5>{{ issue.location }}</h5><small v-if="issue.lineLabel">{{ issue.lineLabel }}</small></div>
          <pre v-if="issue.excerpt" class="source-excerpt"><code>{{ issue.excerpt }}</code></pre>
          <p class="issue-reason"><span class="field-label">原因：</span>{{ issue.reason || '具体原因未记录，请结合题意核查。' }}</p>
          <details v-if="issue.hint" class="review-fold"><summary>展开修改提示</summary><p>{{ issue.hint }}</p></details>
          <details v-if="issue.cases.length" class="review-fold"><summary>查看待验证用例 · {{ issue.cases.length }} 项</summary>
            <p class="review-muted">这些用例由 AI 建议，尚未执行；预期结果也需按题意核对。</p>
            <div v-for="(sample,sampleIndex) in issue.cases" :key="sampleIndex" class="verification-case">
              <b>用例 {{ sampleIndex + 1 }}</b>
              <dl><dt>输入 / 调用条件</dt><dd><pre>{{ sample.input || '未提供具体输入' }}</pre></dd><dt>预期结果（待核对）</dt><dd><pre>{{ sample.expected || '未提供预期结果' }}</pre></dd><dt>检查目的</dt><dd>{{ sample.reason || '请结合题意检查边界条件。' }}</dd></dl>
            </div>
          </details>
        </article>
      </section>
      <section v-if="reviewData.nextSteps.length" class="review-next" aria-label="建议的下一步"><h4>下一步</h4><ol><li v-for="(step,index) in reviewData.nextSteps" :key="index">{{ step }}</li></ol></section>
    </template>
    <div v-else-if="legacyText" class="legacy-review">
      <p class="review-muted">历史评阅保留原有内容。</p>
      <div v-if="legacyHtml !== null" class="markdown-content" v-html="legacyHtml"></div>
      <pre v-else>{{ legacyText }}</pre>
    </div>
    <p v-else class="review-muted">还没有可展示的评阅建议。</p>
  </section>
</template>

<script setup>
import { computed } from 'vue'
const props=defineProps({details:{type:Object,default:null},legacyReview:{type:String,default:''},renderMarkdown:Function})
const emit=defineEmits(['edit'])
const text=value=>typeof value==='string'?value:''
const object=value=>value!==null && typeof value==='object' && !Array.isArray(value)
const list=value=>Array.isArray(value)?value:[]
function lineLabel(start,end) {
  if(!Number.isInteger(start) || !Number.isInteger(end) || start<1 || end<start)return ''
  return start===end?`第 ${start} 行`:`第 ${start}–${end} 行`
}
function locationFields(item) {
  return {location:text(item.location).trim() || '整体实现',lineLabel:lineLabel(item.line_start,item.line_end),excerpt:text(item.source_excerpt)}
}
const reviewData=computed(()=>{
  const data=props.details
  if(!object(data) || !text(data.summary).trim())return null
  const issues=list(data.issues).filter(object).slice(0,8).map((item,index)=>({
    ...locationFields(item),key:`${text(item.id)}:${index}`,reason:text(item.reason),hint:text(item.hint),
    cases:list(item.verification_cases).filter(object).slice(0,3).map(sample=>({input:text(sample.input),expected:text(sample.expected),reason:text(sample.reason)})),
  }))
  const labels={addressed:'AI认为已调整',unresolved:'仍需修改',uncertain:'待核查'}
  const previous=list(data.previous_issues).filter(object).slice(0,8).map((item,index)=>{
    const status=typeof item.status==='string' && Object.hasOwn(labels,item.status)?item.status:'uncertain'
    return {...locationFields(item),key:`${text(item.issue_id)}:${index}`,status,statusLabel:labels[status],originalReason:text(item.original_reason),reason:text(item.reason)}
  })
  return {summary:text(data.summary),issues,previous,
    baseLabel:Number.isInteger(data.base_version) && data.base_version>0?`对照第 ${data.base_version} 版`:'对照前版（版本号未记录）',
    nextSteps:list(data.next_steps).filter(item=>typeof item==='string' && item.trim()).slice(0,8)}
})
const legacyText=computed(()=>text(props.legacyReview))
const legacyHtml=computed(()=>{
  if(reviewData.value || !legacyText.value || typeof props.renderMarkdown!=='function')return null
  // The parent supplies the application's existing escaped Markdown renderer.
  try {const rendered=props.renderMarkdown(legacyText.value);return typeof rendered==='string'?rendered:null}catch{return null}
})
</script>

<style scoped>
.code-review-panel{color:#38564b;min-width:0}.review-heading,.review-section-heading,.issue-heading{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.review-heading{justify-content:space-between}.review-badge{font-size:11px;color:#587d58;background:#edf4e7;border-radius:6px;padding:7px 10px}.review-heading button{font:inherit;font-size:12px;border:1px solid #cbdccd;border-radius:9px;background:#f7fbf4;color:#557d63;padding:8px 12px;cursor:pointer}.review-heading button:focus-visible,summary:focus-visible{outline:2px solid #598a72;outline-offset:3px}.review-boundary,.review-muted{font-size:12px;color:#7d8d7d;line-height:1.8}.review-boundary{margin:12px 0 18px}.review-summary{font-size:14px;line-height:1.9;background:#f1f7ee;border-left:3px solid #7fa88a;border-radius:0 10px 10px 0;padding:14px 16px;white-space:pre-wrap;overflow-wrap:anywhere}.review-section-heading{justify-content:space-between;margin-top:24px;margin-bottom:12px}.review-section-heading h4,.review-next h4{margin:0;font-size:15px;font-weight:500}.review-section-heading small,.issue-heading small{color:#809180;font-size:11px}.review-issue,.previous-issue{border:1px solid #dfe8d9;border-radius:12px;background:#fcfdf9;padding:16px;margin-top:12px;min-width:0}.issue-heading h5{font-size:14px;font-weight:500;margin:0;flex:1;overflow-wrap:anywhere}.issue-number{font-size:12px;background:#eaf2e7;color:#648665;border-radius:6px;padding:5px 7px}.issue-reason,.previous-issue p,.review-fold p{font-size:13px;line-height:1.85;white-space:pre-wrap;overflow-wrap:anywhere}.field-label{color:#6b816c}.source-excerpt,.review-fold pre{font:12px/1.8 Consolas,'Courier New',monospace;tab-size:4;background:#f0f5eb;border-radius:8px;padding:12px;overflow:auto;max-height:250px;white-space:pre;margin:12px 0}.source-excerpt code,.review-fold pre code{font:inherit}.review-fold{border-top:1px solid #e6ecdf;padding-top:12px;margin-top:12px}summary{font-size:12px;color:#568066;cursor:pointer;line-height:1.8}.verification-case{margin-top:12px;background:#f5f8ef;border-radius:8px;padding:12px}.verification-case>b{font-size:12px;font-weight:500}.verification-case dl{margin:10px 0 0;font-size:12px;line-height:1.8}.verification-case dt{color:#83907c;margin-top:8px}.verification-case dd{margin:3px 0 0;white-space:pre-wrap;overflow-wrap:anywhere}.verification-case pre{margin:0;padding:0;background:transparent;white-space:pre-wrap;overflow-wrap:anywhere;max-height:none}.previous-issue{background:#fafcf7}.previous-issue .issue-heading b{font-size:12px;font-weight:500}.review-status{font-size:11px;border-radius:6px;padding:4px 8px}.status-addressed{background:#e9f3e6;color:#578261}.status-unresolved{background:#fbefdf;color:#98744b}.status-uncertain{background:#eef1e9;color:#758270}.previous-issue .issue-location{font-size:12px;color:#84917d}.review-next{border-radius:10px;background:#f0f6eb;padding:16px;margin-top:20px}.review-next ol{padding-left:21px;margin-bottom:0}.review-next li{font-size:13px;line-height:1.85;padding-left:3px;margin-top:7px;white-space:pre-wrap;overflow-wrap:anywhere}.legacy-review>pre{font-family:inherit;font-size:13px;line-height:1.85;white-space:pre-wrap;overflow-wrap:anywhere}.legacy-review{font-size:13px;line-height:1.85;overflow-wrap:anywhere}@media(max-width:650px){.review-issue,.previous-issue{padding:12px}.review-summary{padding:12px}.issue-heading{gap:8px}.issue-heading small{flex-basis:100%;padding-left:36px}.review-heading{align-items:flex-start}.review-section-heading{gap:6px}.source-excerpt,.review-fold pre{font-size:11px;padding:10px}}
</style>
