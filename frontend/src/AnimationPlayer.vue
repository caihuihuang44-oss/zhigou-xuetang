<template>
  <section class="animation-player" aria-label="交互式教学动画">
    <div class="animation-toolbar">
      <label>演示主题
        <select v-model="topic" :disabled="predictionBusy" @change="loadTrace">
          <option value="">按当前方案推荐</option>
          <option v-for="(title, key) in topics" :key="key" :value="key">{{ title }}</option>
        </select>
      </label>
      <button type="button" :disabled="!trace || busy || exporting" @click="$emit('export', trace.topic)">下载当前主题 GIF</button>
    </div>
    <p v-if="busy" role="status">正在加载演示步骤…</p>
    <p v-else-if="error" role="alert">{{ error }} <button type="button" @click="loadTrace">重试</button></p>
    <template v-else-if="frame">
      <h4>{{ trace.title }}</h4>
      <p class="animation-note">{{ trace.note }}</p>
      <svg viewBox="0 0 940 390" role="img" :aria-label="frame.text">
        <defs><marker id="teaching-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#64867b" /></marker></defs>
        <line v-for="(edge, i) in drawnEdges" :key="'e'+i" v-bind="edge" stroke="#64867b" stroke-width="3" :marker-end="trace.topic.startsWith('list-') ? 'url(#teaching-arrow)' : undefined" />
        <g v-for="node in frame.nodes" :key="node.id" :class="{ active: frame.active.includes(node.id) }">
          <rect v-if="node.height" :x="node.x-38" :y="node.y-node.height" width="76" :height="node.height" rx="7" />
          <rect v-else :x="node.x-45" :y="node.y-25" width="90" height="50" rx="14" />
          <text :x="node.x" :y="node.height ? node.y+28 : node.y+7" text-anchor="middle">{{ node.label }}</text>
        </g>
      </svg>
      <p class="animation-explanation" aria-live="polite">第 {{ index+1 }} / {{ trace.steps.length }} 步：{{ frame.text }}</p>
      <p v-if="trace.topic.startsWith('tree-')">调用栈（底 → 顶）：{{ frame.stack.join(' → ') || '空' }}</p>
      <p>输出序列：{{ frame.output.join(' → ') || '尚未输出' }}</p>
      <div v-if="checkpoint" class="prediction-card">
        <b>先预测，再看下一步</b><p>{{ checkpoint.question }}</p>
        <div class="animation-controls"><button v-for="option in checkpoint.options" :key="option" type="button" :disabled="predictionBusy || !!predictionPending || !!predictionResults[checkpoint.id]" :class="{chosen:predictionAnswer===option}" @click="predictionAnswer=option">{{ option }}</button></div>
        <p v-if="predictionResults[checkpoint.id]" role="status">{{ predictionResults[checkpoint.id].is_correct ? '预测正确。' : '这次预测不正确。' }}{{ predictionResults[checkpoint.id].explanation }}</p>
        <template v-else><button type="button" :disabled="predictionBusy || !predictionAnswer" @click="submitPrediction">{{ predictionBusy ? '保存中…' : predictionPending ? '重试保存预测' : '确认预测' }}</button><button type="button" :disabled="predictionBusy" @click="skipPrediction">先看演示（不计作答）</button></template>
        <p v-if="predictionError" role="alert">{{ predictionError }}</p>
        <small>预测结果单独保存，不计入正式题库分数。</small>
      </div>
      <p v-if="trace.previous_prediction" class="animation-note">上次预测：{{ trace.previous_prediction.is_correct ? '回答正确' : '需要复盘' }}。本轮可以重新预测。</p>
      <div class="animation-controls">
        <button type="button" @click="restart">重置</button>
        <button type="button" :disabled="index === 0" @click="seek(index-1)">上一步</button>
        <button type="button" @click="toggle">{{ playing ? '暂停' : index === trace.steps.length-1 ? '重播' : '播放' }}</button>
        <button type="button" :disabled="index === trace.steps.length-1" @click="seek(index+1)">下一步</button>
        <label>速度 <select v-model.number="speed"><option :value="0.5">0.5×</option><option :value="1">1×</option><option :value="2">2×</option></select></label>
      </div>
      <input class="animation-seek" type="range" min="0" :max="trace.steps.length-1" :value="index" aria-label="动画步骤" @input="seek(Number($event.target.value))" />
      <ol class="animation-code"><li v-for="(line, i) in trace.code" :key="i" :class="{ current: frame.line === i }"><code>{{ line }}</code></li></ol>
    </template>
  </section>
</template>

<script setup>
import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'
const props = defineProps({ request: Function, context: Object, exporting: Boolean, initialTopic: String })
const emit=defineEmits(['export','updated'])
const topics = { 'list-insert': '单链表插入', 'list-delete': '单链表删除', 'tree-preorder': '二叉树前序遍历', 'tree-inorder': '二叉树中序遍历', 'tree-postorder': '二叉树后序遍历', 'bubble-sort': '冒泡排序' }
const topic = ref(props.initialTopic || ''), trace = ref(null), index = ref(0), speed = ref(1), playing = ref(false), busy = ref(false), error = ref('')
const predictionAnswer = ref(''), predictionBusy = ref(false), predictionError = ref(''), predictionPending = ref(null)
const predictionResults = ref({}), skipped = ref({})
const checkpoint = computed(() => trace.value?.checkpoints?.find(item => item.before_step === index.value && !skipped.value[item.id]))
function unresolvedAt(step) { return trace.value?.checkpoints?.find(item => item.before_step === step && !skipped.value[item.id] && !predictionResults.value[item.id]) }
let timer = null, version = 0
const frame = computed(() => trace.value?.steps[index.value])
const drawnEdges = computed(() => (frame.value?.edges || []).map(([a, b]) => {
  const left = frame.value.nodes.find(n => n.id === a), right = frame.value.nodes.find(n => n.id === b)
  const dx = right.x-left.x, dy = right.y-left.y
  const distance = Math.hypot(dx, dy)
  const gap = trace.value.topic.startsWith('list-') ? 49 : 30
  return { x1: left.x+dx/distance*gap, y1: left.y+dy/distance*gap, x2: right.x-dx/distance*gap, y2: right.y-dy/distance*gap }
}))
function pause() { playing.value = false; clearTimeout(timer); timer = null }
function seek(value) {
  if(predictionBusy.value)return
  pause()
  let target=Math.max(0,Math.min(value,(trace.value?.steps.length || 1)-1))
  if(target>index.value) {
    const stop=(trace.value?.checkpoints || []).find(item => item.before_step>=index.value && item.before_step<target && unresolvedAt(item.before_step))
    if(stop)target=stop.before_step
  }
  index.value=target
}
function restart() { if(predictionBusy.value)return; predictionResults.value={};skipped.value={};predictionAnswer.value='';predictionPending.value=null;seek(0) }
function schedule() {
  clearTimeout(timer)
  if (!playing.value) return
  timer = setTimeout(() => {
    if (!playing.value) return
    if(unresolvedAt(index.value)){pause();return}
    index.value++
    if(unresolvedAt(index.value)){pause();return}
    if (index.value >= trace.value.steps.length-1) pause()
    else schedule()
  }, 1500/speed.value)
}
function toggle() {
  if (playing.value) return pause()
  if (!trace.value || predictionBusy.value || unresolvedAt(index.value)) return
  if (index.value === trace.value.steps.length-1) index.value = 0
  playing.value = true
  schedule()
}
watch(speed, schedule)
async function loadTrace() {
  const current = ++version
  pause(); index.value = 0; trace.value = null; busy.value = true; error.value = ''
  predictionResults.value={};skipped.value={};predictionAnswer.value='';predictionPending.value=null;predictionError.value=''
  try {
    const response = await props.request('/api/resources/animation/trace', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({...props.context, topic: topic.value || null})
    })
    if (!response.ok) throw new Error('演示加载失败，请稍后重试。')
    const payload = await response.json()
    if (current === version) trace.value = payload
  } catch (err) {
    if (current === version) error.value = err.message || '演示加载失败。'
  } finally { if (current === version) busy.value = false }
}
function skipPrediction() {
  if(predictionBusy.value || !checkpoint.value)return
  skipped.value[checkpoint.value.id]=true;predictionPending.value=null;predictionAnswer.value='';predictionError.value=''
  seek(index.value+1)
}
async function submitPrediction() {
  if(predictionBusy.value || !checkpoint.value || !predictionAnswer.value)return
  const current=version
  predictionPending.value ||= {topic:trace.value.topic,checkpoint:checkpoint.value.id,answer:predictionAnswer.value,submission_id:crypto.randomUUID()}
  predictionBusy.value=true;predictionError.value=''
  try {
    const response=await props.request('/api/animation/predict',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(predictionPending.value)})
    if(!response.ok)throw new Error('预测保存失败，请重试。')
    const result=await response.json()
    if(current!==version)return
    predictionResults.value[result.checkpoint]=result;predictionPending.value=null;emit('updated')
  }catch(err){if(current===version)predictionError.value=err.message}
  finally{if(current===version)predictionBusy.value=false}
}
onMounted(loadTrace)
onBeforeUnmount(() => { version++; pause() })
</script>

<style scoped>
.animation-player{border:1px solid #cdded5;border-radius:16px;padding:20px;margin:18px 0;background:#f6faf7;color:#234b3c}
.animation-toolbar,.animation-controls{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
label{display:flex;align-items:center;gap:8px}select,button{font:inherit;border:1px solid #bfd3c8;background:white;border-radius:8px;padding:8px 12px;color:inherit}button{cursor:pointer}button:disabled{opacity:.45;cursor:default}
svg{display:block;width:100%;background:white;border-radius:12px;margin-top:12px}rect{fill:#e5eee9;stroke:#64867b;stroke-width:2}.active rect{fill:#f8d774;stroke:#9b7315;stroke-width:4}text{font:20px sans-serif;fill:#234b3c}
.animation-note{font-size:13px;color:#667c70}.animation-explanation{font-weight:600;min-height:2.6em}.animation-seek{width:100%;margin:18px 0;accent-color:#327c61}.animation-code{background:#fff;padding:12px 12px 12px 40px;border-radius:10px;overflow:auto}.animation-code li{padding:6px;white-space:pre}.current{background:#fff0ba;color:#604a12}
@media(max-width:600px){.animation-player{padding:12px}.animation-controls{gap:6px}button,select{padding:7px 8px;font-size:13px}}
.prediction-card{padding:16px;background:#fff8df;border:1px solid #e1d399;border-radius:12px;margin:16px 0}.prediction-card button{margin:5px 5px 5px 0}.prediction-card small{display:block;color:#887643}.prediction-card .chosen{background:#efe4b3;border-color:#967c33}
</style>
