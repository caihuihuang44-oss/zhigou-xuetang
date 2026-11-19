<template>
  <main class="pack">
    <header class="hero">
      <div class="hero-main">
        <span class="pack-mark">知</span>
        <div>
          <p class="eyebrow"></p>
          <h1>课程库</h1>
          <p>上传一本课程讲义，生成课程画像与知识索引；智能体随后就能围绕这本教材生成学习方案。</p>
        </div>
      </div>
      <div class="hero-actions">
        <span v-if="token" class="session-chip">已连接工作台账号 {{ studentName || ('#' + studentId) }}</span>
        <a class="ghost" href="/">返回学习工作台</a>
      </div>
    </header>

    <section v-if="!token" class="card narrow">
      <h2>登录</h2>
      <p class="muted">未检测到学习工作台的登录状态。从主页“课程库”进入时无需重复登录；直接打开本页时请登录一次（账号与主站相同）。</p>
      <label>账号<input v-model.trim="username" autocomplete="username" @keyup.enter="login"></label>
      <label>密码<input v-model="password" type="password" autocomplete="current-password" @keyup.enter="login"></label>
      <div class="actions">
        <button :disabled="busy" @click="login">登录</button>
      </div>
      <p v-if="error" class="error">{{ error }}</p>
    </section>

    <template v-else>
      <section class="card">
        <div class="row">
          <h2>① 上传教材</h2>
          <span class="muted">推荐 .md / .txt（UTF-8）；PDF/DOCX 需带文字层且 ≤ 15 MB；扫描版 PDF 暂不支持 OCR</span>
        </div>
        <div class="grid">
          <label>课程名称<input v-model.trim="form.name" placeholder="例如：操作系统"></label>
          <label>选择文件<input type="file" accept=".md,.markdown,.txt,.pdf,.docx" @change="onFile"></label>
          <label class="wide">或直接粘贴教材内容
            <textarea v-model="form.content" rows="6" placeholder="粘贴讲义全文，至少 200 字"></textarea>
          </label>
        </div>
        <p class="file-rule">单次上限：文本 200 万字符；PDF/DOCX 15 MB；PDF 最多 800 页。扫描版 PDF 暂无 OCR，请先转为带文字层的 PDF 或 Markdown。</p>
        <details class="format-guide">
          <summary>教材格式与转换说明</summary>
          <ul>
            <li><b>推荐格式：</b>优先上传 <code>.md</code>，其次 <code>.txt</code>，统一使用 UTF-8 编码，避免 GBK 乱码。</li>
            <li><b>章节结构：</b>使用 <code># 课程名</code>、<code>## 第1章 …</code>、<code>### 1.1 …</code> 标题。系统会按标题切分知识块，标题越清晰，检索和生成方案越准确。</li>
            <li><b>体积限制：</b>单次文本最多 200 万字符；建议按章节拆成多个文件分别上传，或合并成一个不超过上限的文件。</li>
            <li><b>扫描版 PDF：</b>当前不支持 OCR。请先用 Adobe Acrobat、ABBYY、PaddleOCR 等工具转成文本，检查乱码、页眉页脚和断行后再上传。</li>
            <li><b>公式与图片：</b>当前知识检索只使用文字，关键公式建议转成文字或 LaTeX 描述，图片内容无法被检索。</li>
          </ul>
        </details>
        <label class="check">
          <input v-model="form.buildProfile" type="checkbox">
          调用大模型生成课程画像（关闭则使用本地画像，上传瞬间完成）
        </label>
        <div class="actions">
          <button :disabled="busy || (!form.content.trim() && !form.contentBase64)" @click="upload">生成课程包</button>
          <span class="muted">{{ form.filename || '未选择文件' }} · {{ fileSummary }}</span>
        </div>
        <div v-if="progress.active" class="progress">
          <div class="progress-bar"><span :style="{ width: progress.percent + '%' }"></span></div>
          <span class="muted">{{ stageLabel(progress.stage) }} · {{ progress.percent }}%</span>
        </div>
        <p v-if="notice" class="ok">{{ notice }}</p>
        <p v-if="error" class="error">{{ error }}</p>
      </section>

      <section class="card">
        <div class="row">
          <h2>② 我的课程</h2>
          <button class="ghost" :disabled="busy" @click="loadCourses">刷新</button>
        </div>
        <p v-if="!courses.length" class="muted">还没有课程，先上传一本教材。</p>
        <ul class="list">
          <li v-for="course in courses" :key="course.id"
              :class="{ active: detail && detail.id === course.id }">
            <button class="link" @click="selectCourse(course)">{{ course.name }}</button>
            <span v-if="course.status === 'processing'" class="chip">{{ stageLabel(course.stage) }} {{ course.percent || 0 }}%</span>
            <span v-else-if="course.status === 'failed'" class="chip">解析失败</span>
            <span class="muted">#{{ course.id }} · {{ course.chunk_count }} 块 · 画像 {{ course.profile_source || '未生成' }}</span>
            <button class="danger" :disabled="busy" @click="removeCourse(course)">删除</button>
          </li>
        </ul>
      </section>

      <section v-if="detail" class="card">
        <div class="row">
          <h2>③ {{ detail.name }}</h2>
          <span class="muted">{{ detail.chunk_count }} 个知识块 · {{ detail.char_count }} 字 · 状态 {{ detail.status }}</span>
        </div>

        <div class="chips" v-if="profile">
          <span class="chip">语言：{{ profile.code_language }}</span>
          <span class="chip">编程题：{{ profile.question_mix?.coding ?? 0 }}</span>
          <span class="chip">动画：{{ profile.supports_animation ? '是' : '否' }}</span>
          <span class="chip">画像来源：{{ profile.source }}</span>
        </div>
        <p class="summary" v-if="profile?.summary">{{ profile.summary }}</p>

        <h3>章节</h3>
        <ol class="chapters">
          <li v-for="chapter in profile?.chapters || []" :key="chapter.title">
            <strong>{{ chapter.title }}</strong>
            <span v-if="chapter.knowledge_points?.length" class="muted">
              — {{ chapter.knowledge_points.join('、') }}
            </span>
          </li>
        </ol>

        <h3>术语</h3>
        <div class="chips">
          <span v-for="term in profile?.terminology || []" :key="term" class="chip">{{ term }}</span>
        </div>

        <h3>知识块预览</h3>
        <ul class="chunks">
          <li v-for="chunk in chunks" :key="chunk.seq">
            <strong>{{ chunk.title }}</strong>
            <span class="muted">{{ chunk.preview }}</span>
          </li>
        </ul>

        <h3>检索试跑</h3>
        <div class="query-row">
          <input v-model.trim="query" placeholder="例如：死锁的四个必要条件" @keyup.enter="runQuery">
          <button :disabled="busy || !query" @click="runQuery">检索</button>
        </div>
        <p v-if="queryError" class="error">{{ queryError }}</p>
        <div v-if="queryResult" class="query-result">
          <p class="muted">命中 {{ queryResult.matched_chunks }} 块，返回 {{ queryResult.sources.length }} 条 · 置信度 {{ percent(queryResult.confidence) }}</p>
          <p v-if="queryResult.low_confidence" class="error">
            当前课程知识库依据不足（置信度低于 {{ percent(0.2) }}），已不返回弱相关内容。
          </p>
          <div class="chips" v-if="queryResult.chapters && queryResult.chapters.length">
            <span v-for="row in queryResult.chapters" :key="row.chapter" class="chip">
              重点章节：{{ row.chapter }} · {{ row.score }}
            </span>
          </div>
          <article v-for="source in queryResult.sources" :key="source.chunk_id">
            <header>
              <strong>{{ source.title }}</strong>
              <span>score {{ source.score }} · 覆盖 {{ percent(source.coverage) }}</span>
            </header>
            <p>{{ source.preview }}</p>
          </article>
        </div>
      </section>

      <section v-if="detail" class="card">
        <div class="row">
          <h2>④ 智能辅导试跑</h2>
          <span class="muted">基于当前课程教材回答（course_id = {{ detail.id }}）</span>
        </div>
        <div class="query-row">
          <input v-model.trim="tutorQuestion" placeholder="例如：删除节点时为什么先改指针再释放内存？" @keyup.enter="askTutor">
          <button :disabled="tutorBusy || !tutorQuestion" @click="askTutor">提问</button>
        </div>
        <p v-if="tutorError" class="error">{{ tutorError }}</p>
        <div v-if="tutorAnswer" class="answer">{{ tutorAnswer }}</div>
        <div class="chips" v-if="tutorSources.length">
          <span v-for="source in tutorSources" :key="source.chunk_id" class="chip">{{ source.title }}</span>
        </div>
      </section>

      <section class="card hint">
        <h3>如何在学习方案里使用这门课</h3>
        <p>生成方案时把 <code>course_id</code> 一起提交即可：</p>
        <pre>POST /api/agent/full-generate
{ "student_id": "1", "message": "复习死锁", "course_id": {{ detail?.id || '课程ID' }} }</pre>
        <p class="muted">不传 <code>course_id</code> 时，仍使用内置《数据结构》课程，行为与之前完全一致。</p>
      </section>
    </template>
  </main>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref } from 'vue'
import { MAX_TEXT_CHARS, describeApiError, validateSelectedFile, validateUploadPayload } from './courseUpload'

const token = ref('')
const username = ref('')
const password = ref('')
const error = ref('')
const notice = ref('')
const busy = ref(false)

const courses = ref([])
const detail = ref(null)
const chunks = ref([])
const query = ref('')
const queryResult = ref(null)
const queryError = ref('')

const studentId = ref('')
const studentName = ref('')
const conversationId = ref(null)
const tutorQuestion = ref('')
const tutorAnswer = ref('')
const tutorSources = ref([])
const tutorBusy = ref(false)
const tutorError = ref('')

// 主界面登录后会把 token 写入同一标签页的 sessionStorage，从主页进入时无需二次登录。
try {
  const savedToken = sessionStorage.getItem('eduagent.accessToken') || ''
  const savedStudent = sessionStorage.getItem('eduagent.studentId') || ''
  const savedName = sessionStorage.getItem('eduagent.username') || ''
  if (savedToken) {
    token.value = savedToken
    studentId.value = savedStudent
    studentName.value = savedName
  }
} catch { /* 隐私模式下不可用 */ }

const form = reactive({ name: '', filename: '', content: '', contentBase64: '', fileSize: 0, binary: false, buildProfile: false })
const progress = reactive({ active: false, stage: '', percent: 0 })
const STAGE_LABELS = { parsing: '解析教材', chunking: '切分知识块', profiling: '生成课程画像', ready: '完成', failed: '失败' }
let pollTimer = 0

const stageLabel = stage => STAGE_LABELS[stage] || '处理中'

function stopPolling() {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = 0
  }
}

onBeforeUnmount(stopPolling)
const profile = computed(() => detail.value?.profile || null)
const fileSummary = computed(() => form.binary
  ? `二进制文件 ${(form.fileSize / 1024 / 1024).toFixed(2)} MB`
  : `已读取 ${form.content.length} 字`)
const percent = value => `${Math.round((Number(value) || 0) * 100)}%`

function describe(value) {
  return describeApiError(value)
}

async function api(path, { method = 'GET', body } = {}) {
  const headers = {}
  if (body) headers['Content-Type'] = 'application/json'
  if (token.value) headers.Authorization = `Bearer ${token.value}`

  const response = await fetch(path, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  })
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) {
    if (response.status === 401) {
      token.value = ''
      try { sessionStorage.removeItem('eduagent.accessToken') } catch { /* 隐私模式 */ }
    }
    throw new Error(describe(payload.detail) || `请求失败（${response.status}）`)
  }
  return payload
}

async function login() {
  if (!username.value || !password.value) return
  busy.value = true
  error.value = ''
  try {
    const payload = await api('/api/login', {
      method: 'POST',
      body: { username: username.value, password: password.value },
    })
    token.value = payload.access_token || ''
    studentId.value = String(payload.student_id || '')
    studentName.value = username.value
    password.value = ''
    await loadCourses()
  } catch (err) {
    error.value = err.message
  } finally {
    busy.value = false
  }
}

async function loadCourses() {
  try {
    const payload = await api('/api/courses')
    courses.value = payload.data || []
    const processing = courses.value.find(course => course.status === 'processing')
    if (processing && !pollTimer) {
      progress.active = true
      progress.stage = processing.stage || 'parsing'
      progress.percent = processing.percent || 0
      pollCourse(processing.id)
    }
  } catch (err) {
    error.value = err.message
  }
}

function pollCourse(courseId) {
  stopPolling()
  progress.active = true
  pollTimer = setInterval(async () => {
    try {
      const payload = await api(`/api/courses/${courseId}/status`)
      const status = payload.data
      progress.stage = status.stage || ''
      progress.percent = status.percent || 0
      if (status.status === 'ready') {
        stopPolling()
        progress.active = false
        notice.value = `课程包已生成：#${courseId}，${status.chunk_count} 个知识块（画像来源：${status.profile_source}）`
        await loadCourses()
        await selectCourse({ id: courseId })
      } else if (status.status === 'failed') {
        stopPolling()
        progress.active = false
        error.value = status.error || '课程包生成失败，请检查教材格式后重试'
        await loadCourses()
      }
    } catch (err) {
      stopPolling()
      progress.active = false
      error.value = err.message
    }
  }, 1500)
}

function toBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result || '').split(',')[1] || '')
    reader.onerror = () => reject(new Error('文件读取失败，请重试'))
    reader.readAsDataURL(file)
  })
}

function clearSelectedFile() {
  form.filename = ''
  form.fileSize = 0
  form.binary = false
  form.content = ''
  form.contentBase64 = ''
}

async function onFile(event) {
  const file = event.target.files && event.target.files[0]
  if (!file) return
  error.value = ''
  notice.value = ''
  const check = validateSelectedFile(file)
  if (!check.ok) {
    error.value = check.error
    clearSelectedFile()
    event.target.value = ''
    return
  }
  form.filename = file.name
  form.fileSize = file.size
  form.binary = check.kind === 'binary'
  form.content = ''
  form.contentBase64 = ''
  try {
    if (form.binary) {
      form.contentBase64 = await toBase64(file)
    } else {
      form.content = await file.text()
      if (form.content.length > MAX_TEXT_CHARS) {
        error.value = `文本内容过长：${form.content.length} 字符，最多 200 万字符。请按章节拆分后再上传。`
        clearSelectedFile()
        event.target.value = ''
        return
      }
    }
  } catch (err) {
    error.value = err.message
  }
  if (!form.name) form.name = file.name.replace(/\.[^.]+$/, '')
}
async function upload() {
  const payloadError = validateUploadPayload({
    binary: form.binary,
    content: form.content,
    contentBase64: form.contentBase64,
  })
  if (payloadError) {
    error.value = payloadError
    return
  }
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    const payload = await api('/api/courses', {
      method: 'POST',
      body: {
        name: form.name || undefined,
        filename: form.filename || 'textbook.md',
        content: form.binary ? undefined : form.content,
        content_base64: form.binary ? form.contentBase64 : undefined,
        build_profile: form.buildProfile,
        async_build: true,
      },
    })
    const created = payload.data
    form.content = ''
    form.contentBase64 = ''
    form.binary = false
    form.fileSize = 0
    form.filename = ''

    if (created.status === 'ready') {
      progress.active = false
      notice.value = `课程包已生成：#${created.course_id}，${created.chunk_count} 个知识块`
      await loadCourses()
      await selectCourse({ id: created.course_id })
      return
    }

    progress.active = true
    progress.stage = created.stage || 'parsing'
    progress.percent = created.percent || 5
    notice.value = `已提交后台解析：#${created.course_id}（可以离开页面，稍后回到列表查看）`
    await loadCourses()
    pollCourse(created.course_id)
  } catch (err) {
    error.value = err.message
  } finally {
    busy.value = false
  }
}

async function selectCourse(course) {
  busy.value = true
  error.value = ''
  queryResult.value = null
  queryError.value = ''
  conversationId.value = null
  tutorAnswer.value = ''
  tutorSources.value = []
  tutorError.value = ''
  try {
    const payload = await api(`/api/courses/${course.id}`)
    detail.value = payload.data
    const preview = await api(`/api/courses/${course.id}/chunks?limit=6`)
    chunks.value = preview.data || []
  } catch (err) {
    error.value = err.message
  } finally {
    busy.value = false
  }
}

async function removeCourse(course) {
  if (!window.confirm(`确定删除课程「${course.name}」及其全部知识块吗？`)) return
  busy.value = true
  try {
    await api(`/api/courses/${course.id}`, { method: 'DELETE' })
    if (detail.value && detail.value.id === course.id) {
      detail.value = null
      chunks.value = []
      queryResult.value = null
    }
    await loadCourses()
  } catch (err) {
    error.value = err.message
  } finally {
    busy.value = false
  }
}

async function runQuery() {
  if (!detail.value || !query.value) return
  busy.value = true
  queryError.value = ''
  try {
    const payload = await api(`/api/courses/${detail.value.id}/query`, {
      method: 'POST',
      body: { query: query.value, top_k: 3 },
    })
    queryResult.value = payload.data
  } catch (err) {
    queryError.value = err.message
  } finally {
    busy.value = false
  }
}
async function askTutor() {
  if (!detail.value || !tutorQuestion.value) return
  tutorBusy.value = true
  tutorError.value = ''
  try {
    const payload = await api('/api/agent/tutor-chat', {
      method: 'POST',
      body: {
        question: tutorQuestion.value,
        student_id: studentId.value || undefined,
        course_id: detail.value.id,
        conversation_id: conversationId.value || undefined,
      },
    })
    conversationId.value = payload.conversation_id
    tutorAnswer.value = payload.data?.answer || ''
    tutorSources.value = payload.data?.sources || []
    tutorQuestion.value = ''
  } catch (err) {
    tutorError.value = err.message
  } finally {
    tutorBusy.value = false
  }
}

if (token.value) loadCourses()
</script>

<style scoped>
.pack {
  min-height: 100vh;
  max-width: 1080px;
  margin: 0 auto;
  padding: 34px 20px 64px;
  color: #17223b;
}

.hero { display: flex; justify-content: space-between; align-items: flex-start; gap: 18px; margin-bottom: 22px; }
.hero-main { display: flex; align-items: flex-start; gap: 14px; }
.pack-mark {
  display: grid;
  flex: 0 0 auto;
  width: 42px;
  height: 42px;
  place-items: center;
  border-radius: 13px;
  color: #fff;
  font-size: 20px;
  font-weight: 800;
  letter-spacing: -1px;
  background: linear-gradient(135deg, #2f9d74, #6cc79b);
  box-shadow: 0 8px 18px rgba(47, 157, 116, .22);
}
.eyebrow { margin: 0 0 6px; color: #7f9189; font-size: 10px; font-weight: 800; letter-spacing: 1.3px; }
.hero h1 { margin: 0 0 6px; color: #1b2842; font-size: 25px; letter-spacing: -.6px; }
.hero p { margin: 0; color: #74857e; font-size: 14px; max-width: 640px; line-height: 1.7; }
.hero-actions { display: flex; align-items: center; gap: 10px; flex: 0 0 auto; }
.session-chip { padding: 6px 11px; border: 1px solid #d8e9df; border-radius: 999px; color: #3f7f68; font-size: 12px; font-weight: 700; background: #f3faf6; }

.card {
  margin-bottom: 18px;
  padding: 22px 24px;
  border: 1px solid #e3ebe6;
  border-radius: 16px;
  background: #fff;
  box-shadow: 0 10px 26px rgba(49, 99, 78, .055);
}
.card.narrow { max-width: 440px; }
.row { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
h2 { display: flex; align-items: center; gap: 9px; margin: 0 0 14px; color: #1f3a32; font-size: 17px; }
h2::before { width: 4px; height: 16px; border-radius: 2px; background: #42b883; content: ""; }
h3 { margin: 18px 0 8px; color: #315f57; font-size: 14px; }
label { display: flex; flex-direction: column; gap: 6px; color: #74857e; font-size: 13px; }
input, textarea { border: 1px solid #dfe9e3; border-radius: 10px; padding: 9px 11px; color: #17223b; font: inherit; font-size: 14px; background: #fff; }
input:focus, textarea:focus { outline: 2px solid rgba(66, 184, 131, .22); border-color: #42b883; }
textarea { resize: vertical; }
.grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin: 14px 0; }
.grid .wide { grid-column: 1 / -1; }
.file-rule { margin: -4px 0 12px; color: #7c8f88; font-size: 12px; line-height: 1.7; }
.format-guide { margin: 0 0 14px; padding: 10px 14px; border: 1px solid #dfeae3; border-radius: 10px; color: #5f736b; background: #f7fbf8; font-size: 12px; line-height: 1.8; }
.format-guide summary { color: #356b58; font-weight: 700; cursor: pointer; }
.format-guide ul { margin: 8px 0 0; padding-left: 18px; }
.format-guide b { color: #315f57; }
.format-guide code { padding: 1px 5px; border-radius: 4px; color: #356b58; background: #eaf3ed; font-size: 11px; }
.check { flex-direction: row; align-items: center; gap: 8px; margin-bottom: 12px; }
.actions { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
button { border: 0; border-radius: 10px; padding: 9px 16px; color: #fff; font: inherit; font-size: 14px; font-weight: 700; background: #2f9d74; cursor: pointer; transition: .18s ease; }
button:hover:not(:disabled) { background: #278562; }
button:disabled { opacity: .55; cursor: not-allowed; }
.ghost { display: inline-flex; align-items: center; border: 1px solid #dfe9e3; border-radius: 10px; padding: 7px 12px; color: #315f57; font-size: 13px; font-weight: 600; text-decoration: none; background: #fff; }
.ghost:hover, .ghost:hover:not(:disabled) { border-color: #c7e2d4; color: #2f8068; background: #f3faf6; }
.link { padding: 0; color: #2f8068; font-weight: 600; text-align: left; background: transparent; }
.link:hover:not(:disabled) { color: #236c58; background: transparent; text-decoration: underline; }
.danger { border: 1px solid #f0d3d0; padding: 4px 10px; color: #bf4a3f; font-size: 12px; background: transparent; }
.danger:hover:not(:disabled) { background: #fdf5f4; }
.list { margin: 0; padding: 0; list-style: none; }
.list li { display: flex; align-items: center; gap: 12px; padding: 10px 12px; border: 1px solid transparent; border-radius: 12px; }
.list li + li { margin-top: 6px; }
.list li.active { border-color: #cfe6d9; background: #f4fbf7; }
.list li .muted { flex: 1; }
.muted { color: #7c8f88; font-size: 13px; }
.summary { margin: 10px 0 0; font-size: 14px; line-height: 1.7; }
.chips { display: flex; flex-wrap: wrap; gap: 8px; }
.chip { padding: 4px 10px; border-radius: 999px; color: #477f73; font-size: 12px; background: #eef7f1; }
.chapters { margin: 0; padding-left: 20px; font-size: 14px; line-height: 1.9; }
.chunks { margin: 0; padding: 0; list-style: none; }
.chunks li { display: flex; flex-direction: column; gap: 3px; padding: 8px 0; border-bottom: 1px dashed #e8f0ea; font-size: 13px; }
.chunks li:last-child { border-bottom: 0; }
.chunks .muted { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.query-row { display: flex; gap: 10px; }
.query-row input { flex: 1; }
.query-result article { margin-top: 10px; border: 1px solid #e6efe9; border-radius: 12px; padding: 10px 12px; }
.query-result header { display: flex; justify-content: space-between; color: #7c8f88; font-size: 13px; }
.query-result p { margin: 6px 0 0; color: #44557a; font-size: 13px; line-height: 1.7; }
.answer { margin-top: 12px; padding: 12px 14px; border: 1px solid #e4eee7; border-radius: 12px; background: #f7fbf8; font-size: 14px; line-height: 1.8; white-space: pre-wrap; }
.progress { display: flex; align-items: center; gap: 12px; margin-top: 14px; }
.progress-bar { flex: 1; height: 8px; overflow: hidden; border-radius: 999px; background: #e8f1eb; }
.progress-bar span { display: block; height: 100%; background: linear-gradient(90deg, #42b883, #77c9a1); transition: width .4s ease; }
.hint pre { padding: 12px; overflow-x: auto; border: 1px solid #e6efe9; border-radius: 10px; background: #f7fbf8; font-size: 12px; }
code { padding: 1px 5px; border-radius: 4px; color: #356b58; background: #f0f7f2; font-size: 12px; }
.error { margin: 10px 0 0; color: #c0392b; font-size: 13px; }
.ok { margin: 10px 0 0; color: #2f8f65; font-size: 13px; }
@media (max-width: 720px) {
  .grid { grid-template-columns: 1fr; }
  .hero { flex-direction: column; }
  .hero-actions { align-items: stretch; flex-direction: column; }
}
</style>

