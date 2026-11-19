// 课程库上传规则与中文提示。
// 这些数字必须和后端保持一致：
// - backend/course_pack/models.py: MAX_TEXT_CHARS = 2_000_000、MAX_BASE64_CHARS = 21_000_000
// - backend/course_pack/parser.py: MAX_UPLOAD_BYTES = 15 MB、MAX_PAGES = 800
// MAX_BASE64_CHARS 约等于 15 MB 原文件经过 Base64 后的字符数，所以前端用 15 MB 作为二进制文件上限。
// 保持此模块不依赖框架，方便 node:test 直接覆盖规则。
export const MAX_BINARY_BYTES = 15 * 1024 * 1024
export const MAX_BASE64_CHARS = 21_000_000
export const MAX_TEXT_CHARS = 2_000_000
export const MAX_PDF_PAGES = 800

export const SUPPORTED_EXTENSIONS = /\.(md|markdown|txt|pdf|docx)$/i
export const BINARY_EXTENSIONS = /\.(pdf|docx)$/i

const FIELD_LABELS = {
  name: '课程名称',
  filename: '文件名',
  content: '教材文本',
  content_base64: '文件内容',
}

export function fileKind(filename) {
  if (!SUPPORTED_EXTENSIONS.test(String(filename || ''))) return null
  return BINARY_EXTENSIONS.test(filename) ? 'binary' : 'text'
}

export function validateSelectedFile(file) {
  const name = String(file?.name || '')
  const size = Number(file?.size) || 0
  const kind = fileKind(name)
  if (!kind) {
    return { ok: false, kind: null, error: '仅支持 .md / .markdown / .txt / .pdf / .docx 教材。' }
  }
  if (kind === 'binary' && size > MAX_BINARY_BYTES) {
    return {
      ok: false,
      kind,
      error: `文件过大：${(size / 1024 / 1024).toFixed(2)} MB，PDF/DOCX 单次最多 15 MB。请按章节拆分，或先转成 Markdown/TXT 再上传。`,
    }
  }
  return { ok: true, kind, error: '' }
}

export function validateUploadPayload({ binary, content, contentBase64 } = {}) {
  if (binary) {
    if (!contentBase64) return '请先选择要上传的 PDF 或 DOCX 文件。'
    if (contentBase64.length > MAX_BASE64_CHARS) {
      return '文件内容超过后端允许的最大长度（约 15 MB），请压缩或按章节拆分后再上传。'
    }
    return ''
  }
  if (!String(content || '').trim()) return '请先选择文件或粘贴教材内容。'
  if (String(content).length > MAX_TEXT_CHARS) {
    return `文本内容过长：${String(content).length} 字符，最多 200 万字符。请按章节拆分后再上传。`
  }
  return ''
}

function describeItem(item) {
  if (typeof item === 'string') return item
  const field = FIELD_LABELS[item?.loc?.at?.(-1)] || '请求参数'
  switch (item?.type) {
    case 'string_too_long':
      if (item?.loc?.includes('content_base64')) {
        return '文件内容超过后端允许的最大长度（约 15 MB），请压缩或按章节拆分后再上传。'
      }
      return `${field}超过允许的最大长度。`
    case 'string_too_short':
      return `${field}过短。`
    case 'missing':
      return `缺少${field}。`
    case 'value_error':
      return item.msg || `${field}不合法。`
    default:
      return item?.msg || `${field}不合法。`
  }
}

export function describeApiError(detail) {
  if (Array.isArray(detail)) return detail.map(describeItem).filter(Boolean).join('；')
  if (detail && typeof detail === 'object') return describeItem(detail)
  return String(detail || '')
}
