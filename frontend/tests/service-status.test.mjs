import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'
import test from 'node:test'
import { computed, ref } from 'vue'
import { parse } from '@vue/compiler-sfc'

const { descriptor } = parse(readFileSync(new URL('../src/ServiceStatus.vue', import.meta.url), 'utf8'))
const script = descriptor.scriptSetup.content.replace(/^import .* from 'vue'\s*$/m, '')
const response = (data = { status: 'ok', day: '2026-10-06' }, ok = true) => ({ ok, json: async () => data })
const tick = () => new Promise(resolve => setImmediate(resolve))
function deferred() {
  let resolve, reject
  const promise = new Promise((yes, no) => { resolve = yes; reject = no })
  return { promise, resolve, reject }
}
function harness(request) {
  let mounted, dispose, now = 0, nextTimer = 0
  const timers = new Map(), calls = [], events = []
  const context = vm.createContext({
    computed, ref, AbortController, DOMException,
    defineProps: () => ({ request: (...args) => { calls.push(args); return request(...args) } }),
    defineEmits: () => ((...event) => events.push(event)),
    onMounted: fn => { mounted = fn }, onBeforeUnmount: fn => { dispose = fn },
    setTimeout: (fn, delay) => { const id = ++nextTimer; timers.set(id, { fn, at: now + delay }); return id },
    clearTimeout: id => timers.delete(id),
  })
  vm.runInContext(script, context)
  return {
    run: code => vm.runInContext(code, context), mount: () => mounted(), dispose: () => dispose(), calls, events, timers,
    async advance(ms) {
      const until = now + ms
      for (;;) {
        const next = [...timers.entries()].filter(([, timer]) => timer.at <= until).sort((a, b) => a[1].at - b[1].at)[0]
        if (!next) break
        now = next[1].at
        timers.delete(next[0])
        next[1].fn()
        await tick()
      }
      now = until
      await tick()
    },
  }
}

test('mount checks the backend, publishes the server day and polls after completion', async t => {
  const delayed = deferred()
  const h = harness(() => h.calls.length === 1 ? delayed.promise : response()); t.after(h.dispose)
  assert.equal(h.run('label.value'), '正在检查连接')
  const first = h.mount()
  assert.equal(h.calls[0][0], '/api/health')
  assert.equal(h.calls[0][1].method, 'GET')
  assert.equal(h.calls[0][1].cache, 'no-store')
  assert.equal(h.run('busy.value'), true)
  await h.advance(7000)
  assert.equal(h.calls.length, 1)
  delayed.resolve(response()); await first
  assert.equal(h.run('label.value'), '后端连接正常')
  assert.equal(h.events[0][0], 'status')
  assert.equal(h.events[0][1].state, 'online')
  assert.equal(h.events[0][1].day, '2026-10-06')
  await h.advance(29999)
  assert.equal(h.calls.length, 1)
  await h.advance(1)
  assert.equal(h.calls.length, 2)
  assert.equal(h.events.length, 2)
})

for (const [name, request] of [
  ['network rejection', () => Promise.reject(new Error('connection refused'))],
  ['HTTP error', () => response({ status: 'ok' }, false)],
  ['unhealthy payload', () => response({ status: 'error' })],
  ['invalid JSON', () => ({ ok: true, json: async () => { throw new SyntaxError('bad JSON') } })],
]) test(`${name} displays offline and schedules another check`, async t => {
  const h = harness(request); t.after(h.dispose)
  await h.mount()
  assert.equal(h.run('label.value'), '连接异常，点击重试')
  assert.equal(h.run('busy.value'), false)
  assert.equal(h.events[0][1].state, 'offline')
  assert.equal(h.events[0][1].day, null)
  assert.equal(h.timers.size, 1)
  await h.advance(30000)
  assert.equal(h.calls.length, 2)
})

test('manual retry cancels the pending poll and cannot overlap a busy check', async t => {
  const retry = deferred()
  const h = harness(() => h.calls.length === 1 ? response({}, false) : retry.promise); t.after(h.dispose)
  await h.mount()
  await h.advance(15000)
  const pending = h.run('check()')
  await h.run('check()')
  assert.equal(h.calls.length, 2)
  assert.equal(h.run('busy.value'), true)
  retry.resolve(response()); await pending
  await h.advance(15000)
  assert.equal(h.calls.length, 2)
  await h.advance(15000)
  assert.equal(h.calls.length, 3)
})

test('timeout aborts the request, allows retry and ignores its late success', async t => {
  const late = deferred()
  const h = harness(() => h.calls.length === 1 ? late.promise : response()); t.after(h.dispose)
  const pending = h.mount()
  await h.advance(7999)
  assert.equal(h.events.length, 0)
  await h.advance(1); await pending
  assert.equal(h.calls[0][1].signal.aborted, true)
  assert.equal(h.events[0][1].state, 'offline')
  assert.equal(h.run('busy.value'), false)
  await h.run('check()')
  assert.equal(h.events[1][1].state, 'online')
  late.resolve(response({ status: 'ok', day: '2026-10-05' })); await tick()
  assert.equal(h.events.length, 2)
})

for (const phase of ['request', 'body']) test(`unmount during ${phase} aborts and suppresses late results and polling`, async () => {
  const late = deferred()
  const h = harness(() => phase === 'request' ? late.promise : { ok: true, json: () => late.promise })
  const pending = h.mount(); await tick()
  h.dispose(); await pending
  assert.equal(h.calls[0][1].signal.aborted, true)
  late.resolve(phase === 'request' ? response() : { status: 'ok', day: '2026-10-06' })
  await tick(); await h.advance(60000)
  assert.equal(h.events.length, 0)
  assert.equal(h.calls.length, 1)
  assert.equal(h.timers.size, 0)
})

test('account cancellation is not reported as a backend failure', async t => {
  const h = harness(() => Promise.reject(new DOMException('Account changed', 'AbortError'))); t.after(h.dispose)
  await h.mount()
  assert.equal(h.events.length, 0)
  assert.equal(h.run('busy.value'), false)
})

test('body decoding shares the timeout and missing server dates are not guessed', async t => {
  const body = deferred()
  const h = harness(() => h.calls.length === 1 ? { ok: true, json: () => body.promise } : response({ status: 'ok' })); t.after(h.dispose)
  const pending = h.mount(); await tick()
  await h.advance(8000); await pending
  assert.equal(h.events[0][1].state, 'offline')
  await h.run('check()')
  assert.equal(h.events[1][1].state, 'online')
  assert.equal(h.events[1][1].day, null)
})
