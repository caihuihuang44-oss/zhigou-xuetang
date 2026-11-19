<template>
  <div class="question-support">
    <p v-if="pending" class="question-pending" role="status">此题已标记待核实，暂不计入画像评分。原始作答保留；这不代表已确认题目有错。</p>
    <div class="support-actions">
      <button type="button" :disabled="hintBusy" @click="showHint(1)">① 思路提示</button>
      <button type="button" :disabled="hintBusy || level<1" @click="showHint(2)">② 关键步骤</button>
      <button type="button" :disabled="level<2 || !allowSolution" @click="showHint(3)">③ 完整解析{{ allowSolution ? '' : '（提交后）' }}</button>
      <button type="button" @click="reportOpen=!reportOpen">{{ reportOpen ? '收起反馈' : pending ? '查看题目反馈' : '题目有疑问' }}</button>
    </div>
    <div v-if="level" class="support-hint"><small>学习提示 · 先独立思考，再逐层查看</small><p>{{ hints[0] }}</p><p v-if="level>=2">{{ hints[1] }}</p><template v-if="level>=3 && allowSolution"><p><b>参考答案：</b>{{ referenceAnswer ?? question.answer ?? '暂无参考答案' }}</p><pre>{{ question.analysis || '本题未保存完整解析，可带着题目进入智能辅导。' }}</pre></template></div>
    <div v-if="reportOpen" class="support-report">
      <label>问题类型 <select v-model="category" :disabled="busy"><option>答案有疑问</option><option>题干不清楚</option><option>选项或解析有问题</option></select></label>
      <textarea v-model="note" maxlength="1000" :disabled="busy" placeholder="描述疑点，例如哪条条件缺失、哪一步解析不一致（选填）" />
      <div class="support-actions"><button type="button" :disabled="busy || !planId" @click="report('pending')">{{ busy ? '保存中…' : pending ? '更新反馈' : '标记待核实' }}</button><button v-if="pending" type="button" :disabled="busy" @click="report('withdrawn')">撤回我的反馈</button></div>
      <p class="support-note">反馈保存在当前账号下，不会自动改写题目或参考答案。请结合教材、课程资料或教师意见核实。</p>
    </div>
    <p v-if="message" role="status" class="support-note">{{ message }}</p>
  </div>
</template>

<script setup>
import { computed, ref, watch, onBeforeUnmount } from 'vue'
const props=defineProps({question:{type:Object,default:()=>({})},request:Function,planId:Number,practiceId:Number,questionIndex:Number,allowSolution:Boolean,referenceAnswer:String,feedback:Object,reason:String})
const emit=defineEmits(['changed','hint-used'])
const level=ref(0),reportOpen=ref(false),busy=ref(false),message=ref(''),status=ref(null)
const category=ref(props.feedback?.category || '答案有疑问'),note=ref(props.feedback?.note || '')
const hintBusy=ref(false)
let disposed=false
watch(()=>props.feedback, feedback=>{
  status.value=null
  category.value=feedback?.category || '答案有疑问'
  note.value=feedback?.note || ''
  message.value=''
})
const pending=computed(()=>(status.value ?? props.feedback?.status)==='pending')
const hints=computed(()=>{
  if(Array.isArray(props.question.hints) && props.question.hints.length>=2 && props.question.hints.every(item=>typeof item==='string'))return props.question.hints
  const point=String(props.question.knowledge_point || '')
  if(props.reason==='概念不清')return ['先用自己的话解释题目中的概念，区分它与相近概念。','逐项检查题目条件是否满足定义，再用一个反例排除不符合定义的结论。']
  if(props.reason==='代码看不懂')return ['把题目中的变量、指针或递归参数写成一张状态表。','逐行执行题目代码；每执行一次赋值或调用就更新状态，再核对题目所问的位置。']
  if(props.reason==='粗心')return ['先圈出题目的顺序、范围以及“第几轮”等限制。','重点检查空结构、单元素、首尾位置和循环边界，再回看是否答的是题目所问结果。']
  if(/链表/.test(point))return ['先画出前驱、目标节点和后继，区分“改变指针变量”和“改变节点的 next”。','检查每条语句执行后还有哪些节点可达；插入时避免丢失原后继，删除时避免释放后再访问。']
  if(/树|递归/.test(point))return ['先确认题目使用哪种遍历或递归规则，区分“进入节点”和“输出节点”。','画出根、左、右子树；逐层展开调用，把输出动作放到规则指定的位置，再按返回顺序核对。']
  if(/排序|查找/.test(point))return ['先确认算法、升降序和题目要求的轮次，不要直接写最终结果。','把每次比较前后的序列列出来，检查循环边界、交换条件以及已经确定的位置。']
  return ['先列出已知条件、所求结果和题目限制，找出对应的数据结构操作。','用一个小例子逐步推演，检查边界情况，再逐项验证选项或你的结论。']
})
async function showHint(nextLevel) {
  if(hintBusy.value || (nextLevel===3 && (!props.allowSolution || level.value<2)) || (nextLevel===2 && level.value<1))return
  if(props.practiceId && !props.allowSolution && nextLevel<=2) {
    hintBusy.value=true
    try {
      const response=await props.request(`/api/practice/${props.practiceId}/hint`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({level:nextLevel})})
      if(!response.ok)throw new Error('提示记录未保存，请重试或刷新练习状态。')
      const data=await response.json()
      if(disposed)return
      emit('hint-used',data.hint_level)
    } catch(err){if(!disposed)message.value=err.message;return}
    finally{if(!disposed)hintBusy.value=false}
  }
  if(!disposed)level.value=Math.max(level.value,nextLevel)
}
async function report(nextStatus) {
  if(busy.value || !props.planId)return
  busy.value=true;message.value=''
  try{
    const response=await props.request('/api/questions/feedback',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({plan_id:props.planId,practice_id:props.practiceId || null,question_index:props.questionIndex,category:category.value,note:note.value,status:nextStatus})})
    if(!response.ok)throw new Error('反馈保存失败，请稍后重试。')
    const result=await response.json()
    if(disposed)return
    status.value=result.status;message.value=result.status==='pending'?'反馈已保存，正在更新评估依据。':'已撤回反馈，正在恢复评估统计。'
    emit('changed')
  }catch(err){if(!disposed)message.value=err.message}
  finally{if(!disposed)busy.value=false}
}
onBeforeUnmount(()=>{disposed=true})
</script>

<style scoped>
.question-support{margin:14px 0;padding:14px;border:1px solid #dfe7d9;border-radius:12px;background:#fafcf7}.support-actions{display:flex;gap:8px;flex-wrap:wrap}button,select,textarea{font:inherit;font-size:12px;padding:8px 10px;border:1px solid #ccd9c7;border-radius:8px;color:#4e6c54;background:white}button{cursor:pointer}button:disabled{opacity:.5;cursor:default}.support-hint{padding:12px;margin-top:12px;background:#edf4e8;border-radius:8px}.support-hint p,.support-hint pre{font:inherit;font-size:13px;line-height:1.8;white-space:pre-wrap;overflow-wrap:anywhere}.support-hint small,.support-note{font-size:11px;line-height:1.8;color:#7f8c79}.support-report{margin-top:14px}.support-report textarea{display:block;width:100%;min-height:80px;margin:10px 0}.question-pending{color:#98762f;background:#fff6de;border-radius:8px;padding:10px;font-size:12px;line-height:1.7}
</style>
