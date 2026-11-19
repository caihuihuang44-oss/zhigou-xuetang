import assert from 'node:assert/strict'
import test from 'node:test'
import {
  MAX_BINARY_BYTES,
  MAX_TEXT_CHARS,
  describeApiError,
  fileKind,
  validateSelectedFile,
  validateUploadPayload,
} from '../src/courseUpload.js'

test('file kinds and the 15 MB binary limit are enforced before reading the file', () => {
  assert.equal(fileKind('notes.md'), 'text')
  assert.equal(fileKind('book.PDF'), 'binary')
  assert.equal(fileKind('slides.docx'), 'binary')
  assert.equal(fileKind('book.epub'), null)

  const text = validateSelectedFile({ name: 'notes.txt', size: 1024 })
  assert.deepEqual(text, { ok: true, kind: 'text', error: '' })

  const oversized = validateSelectedFile({ name: 'textbook.pdf', size: MAX_BINARY_BYTES + 1 })
  assert.equal(oversized.ok, false)
  assert.match(oversized.error, /15 MB/)
  assert.match(oversized.error, /按章节拆分/)

  const unsupported = validateSelectedFile({ name: 'textbook.epub', size: 1024 })
  assert.equal(unsupported.ok, false)
  assert.match(unsupported.error, /仅支持/)
})

test('pasted text and base64 payloads are checked against backend limits', () => {
  assert.equal(validateUploadPayload({ binary: false, content: '' }), '请先选择文件或粘贴教材内容。')
  assert.match(
    validateUploadPayload({ binary: false, content: 'x'.repeat(MAX_TEXT_CHARS + 1) }),
    /200 万字符/,
  )
  assert.equal(validateUploadPayload({ binary: false, content: '讲义内容' }), '')
  assert.match(
    validateUploadPayload({ binary: true, contentBase64: 'a'.repeat(21_000_001) }),
    /15 MB/,
  )
  assert.equal(validateUploadPayload({ binary: true, contentBase64: 'aGVsbG8=' }), '')
})

test('backend validation errors are translated into actionable Chinese messages', () => {
  assert.equal(
    describeApiError([
      {
        loc: ['body', 'content_base64'],
        msg: 'String should have at most 21000000 characters',
        type: 'string_too_long',
      },
    ]),
    '文件内容超过后端允许的最大长度（约 15 MB），请压缩或按章节拆分后再上传。',
  )
  assert.equal(
    describeApiError([{ loc: ['body', 'name'], msg: 'too long', type: 'string_too_long' }]),
    '课程名称超过允许的最大长度。',
  )
  assert.equal(
    describeApiError([{ loc: ['body', 'content'], msg: 'too short', type: 'string_too_short' }]),
    '教材文本过短。',
  )
  assert.equal(describeApiError('课程不存在'), '课程不存在')
})
