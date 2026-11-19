<template>
  <button
    type="button"
    class="service-status"
    :class="`service-status--${state}`"
    :disabled="busy"
    :aria-busy="busy"
    title="后端连接状态：仅检查后端连接，不代表模型可用性或剩余额度。"
    @click="check"
  >
    <span class="service-status-dot" aria-hidden="true"></span>
    <span aria-live="polite">{{ label }}</span>
  </button>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

const props = defineProps({ request: { type: Function, required: true } })
const emit = defineEmits(['status'])
const state = ref('checking')
const busy = ref(false)
const label = computed(() => busy.value || state.value === 'checking'
  ? '正在检查连接'
  : state.value === 'online' ? '后端连接正常' : '连接异常，点击重试')

let disposed = false
let pollTimer = null
let activeController = null

async function check() {
  if (disposed || busy.value) return
  clearTimeout(pollTimer)
  pollTimer = null
  busy.value = true
  const controller = new AbortController()
  activeController = controller
  let timedOut = false
  let timeoutTimer
  let onAbort
  try {
    const cancelled = new Promise((resolve, reject) => {
      onAbort = () => reject(new DOMException('Health check aborted', 'AbortError'))
      controller.signal.addEventListener('abort', onAbort, { once: true })
      timeoutTimer = setTimeout(() => {
        timedOut = true
        controller.abort()
      }, 8000)
    })
    // Include body decoding in the deadline, even if a request ignores its signal.
    const request = (async () => {
      const response = await props.request('/api/health', {
        method: 'GET', cache: 'no-store', signal: controller.signal,
      })
      if (!response.ok) throw new Error('Health check failed')
      const body = await response.json()
      if (body?.status !== 'ok') throw new Error('Backend is unavailable')
      return body
    })()
    const body = await Promise.race([request, cancelled])
    if (disposed || controller.signal.aborted) return
    state.value = 'online'
    emit('status', {
      state: 'online',
      day: typeof body.day === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(body.day) ? body.day : null,
    })
  } catch (error) {
    if (disposed || (!timedOut && (controller.signal.aborted || error?.name === 'AbortError'))) return
    state.value = 'offline'
    emit('status', { state: 'offline', day: null })
  } finally {
    clearTimeout(timeoutTimer)
    controller.signal.removeEventListener('abort', onAbort)
    if (activeController === controller) activeController = null
    if (!disposed) {
      busy.value = false
      // Wait after completion so slow checks never create overlapping requests.
      pollTimer = setTimeout(check, 30000)
    }
  }
}

onMounted(check)
onBeforeUnmount(() => {
  disposed = true
  clearTimeout(pollTimer)
  activeController?.abort()
})
</script>

<style scoped>
.service-status {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 6px 9px;
  border: 1px solid transparent;
  border-radius: 8px;
  background: transparent;
  color: #667085;
  font: inherit;
  font-size: 12px;
  line-height: 1.5;
  cursor: pointer;
}
.service-status:disabled { cursor: wait; }
.service-status:focus-visible { outline: 2px solid #5d8a75; outline-offset: 2px; }
.service-status:not(:disabled):hover { background: #f2f6f3; }
.service-status-dot { width: 7px; height: 7px; flex: 0 0 7px; border-radius: 50%; background: #98a2b3; }
.service-status--online { color: #42725a; }
.service-status--online .service-status-dot { background: #469469; }
.service-status--offline { color: #94621b; }
.service-status--offline .service-status-dot { background: #d69a31; }
</style>
