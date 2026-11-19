import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'
import test from 'node:test'
import { webcrypto } from 'node:crypto'
import { computed, ref, watch, nextTick } from 'vue'
import { parse } from '@vue/compiler-sfc'

const { descriptor } = parse(readFileSync(new URL('../src/AnimationPlayer.vue', import.meta.url), 'utf8'))
const script = descriptor.scriptSetup.content.replace(/^import .* from 'vue'\s*$/m, '')
const trace = {topic:'list-insert', steps:[0,1,2,3].map(i => ({nodes:[],edges:[],text:String(i)}))}
function harness(request = async () => ({ok:true,json:async () => trace})) {
  let dispose, mount, next, delay
  const stops = []
  const context = vm.createContext({
    crypto: webcrypto, computed, ref, watch: (...args) => stops.push(watch(...args)),
    defineProps: () => ({request,context:{student_id:'1'}}), defineEmits: () => (()=>{}),
    onMounted: fn => {mount=fn}, onBeforeUnmount: fn => {dispose=fn},
    setTimeout: (fn, ms) => {next=fn;delay=ms;return 1}, clearTimeout: () => {next=null}
  })
  vm.runInContext(script, context)
  return {run: code => vm.runInContext(code,context),mount: () => mount(),
    tick: () => {const fn=next;next=null;fn?.()}, delay: () => delay,
    scheduled: () => !!next, dispose: () => {dispose();stops.forEach(fn=>fn())}}
}

test('play, pause, seek, speed, end and replay obey the same bounded steps', async t => {
  const h=harness();t.after(h.dispose);await h.mount()
  h.run('toggle()'); assert.equal(h.scheduled(),true)
  h.tick(); assert.equal(h.run('index.value'),1)
  h.run('pause()');h.tick();assert.equal(h.run('index.value'),1)
  h.run('seek(99)');assert.equal(h.run('index.value'),3)
  h.run('toggle()');assert.equal(h.run('index.value'),0)
  h.run('speed.value=2');await nextTick();assert.equal(h.delay(),750)
  h.tick();h.tick();h.tick();assert.equal(h.run('index.value'),3)
  assert.equal(h.run('playing.value'),false);assert.equal(h.scheduled(),false)
  h.run('restart()');assert.equal(h.run('index.value'),0)
  h.run('toggle()');h.dispose();assert.equal(h.scheduled(),false)
})

test('changing topic and unmounting discard stale network responses', async t => {
  const pending=[]
  const h=harness(() => new Promise(resolve => pending.push(resolve)));t.after(h.dispose)
  const first=h.mount()
  const second=h.run("topic.value='tree-inorder'; loadTrace()")
  pending[1]({ok:true,json:async()=>({...trace,topic:'tree-inorder'})});await second
  pending[0]({ok:true,json:async()=>trace});await first
  assert.equal(h.run('trace.value.topic'),'tree-inorder')
  const third=h.run('loadTrace()');h.dispose()
  pending[2]({ok:true,json:async()=>trace});await third
  assert.equal(h.run('trace.value'),null)
})


test('prediction gates autoplay and forward seeking; server feedback unlocks the next step', async t => {
  const sample={...trace,checkpoints:[{id:'test-check',before_step:1,question:'predict',options:['yes','no']}]}
  let submissions=0
  const h=harness(async url=>({ok:true,json:async()=>url.includes('/predict') ? (submissions++,{checkpoint:'test-check',is_correct:true,explanation:'why'}) : sample}))
  t.after(h.dispose);await h.mount()
  h.run('toggle()');h.tick()
  assert.equal(h.run('index.value'),1)
  assert.equal(h.run('playing.value'),false)
  h.run('seek(3)');assert.equal(h.run('index.value'),1)
  h.run('toggle()');assert.equal(h.scheduled(),false)
  await h.run("predictionAnswer.value='yes';submitPrediction()")
  assert.equal(submissions,1)
  h.run('seek(2)');assert.equal(h.run('index.value'),2)
  h.run('restart();seek(3)');assert.equal(h.run('index.value'),1)
  h.run('skipPrediction()');assert.equal(h.run('index.value'),2)
  assert.equal(submissions,1)
})
