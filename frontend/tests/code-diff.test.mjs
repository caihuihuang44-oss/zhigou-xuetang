import assert from 'node:assert/strict'
import test from 'node:test'
import {compareCodeVersions} from '../src/codeDiff.js'

function compare(oldCode, newCode) {
  const result = compareCodeVersions(oldCode, newCode)
  assert.equal(result.rows.filter(row => row.kind !== 'added').map(row => row.text).join('\n'), oldCode)
  assert.equal(result.rows.filter(row => row.kind !== 'removed').map(row => row.text).join('\n'), newCode)
  let oldLine = 1, newLine = 1
  for (const row of result.rows) {
    assert.equal(row.oldLine, row.kind === 'added' ? null : oldLine++)
    assert.equal(row.newLine, row.kind === 'removed' ? null : newLine++)
  }
  assert.equal(result.added, result.rows.filter(row => row.kind === 'added').length)
  assert.equal(result.removed, result.rows.filter(row => row.kind === 'removed').length)
  return result
}

test('unchanged code has paired line numbers without changes', () => {
  const code = 'int main() {\n    return 0;\n}\n'
  const result = compare(code, code)
  assert.equal(result.added, 0)
  assert.equal(result.removed, 0)
  assert.equal(result.simplified, false)
  assert.equal(result.rows.length, 4)
  assert.ok(result.rows.every(row => row.kind === 'same'))
})

test('a single replacement is an old deletion followed by a new addition', () => {
  const result = compare('int x = 0;', 'int x = 1;')
  assert.deepEqual(result, {
    rows: [
      {kind: 'removed', oldLine: 1, newLine: null, text: 'int x = 0;'},
      {kind: 'added', oldLine: null, newLine: 1, text: 'int x = 1;'},
    ], added: 1, removed: 1, simplified: false,
  })
})

test('empty code can be compared with empty code, added code, and deleted code', () => {
  assert.deepEqual(compare('', ''), {rows: [], added: 0, removed: 0, simplified: false})
  assert.equal(compare('', 'int x;\n').added, 2)
  assert.equal(compare('int x;\n', '').removed, 2)
  assert.deepEqual(compareCodeVersions(), {rows: [], added: 0, removed: 0, simplified: false})
})

test('blank lines, tabs, spaces and trailing newlines are never trimmed', () => {
  const result = compare('void f() {\n\tint x;\n\n  \n}', 'void f() {\n    int x;\n\n  \n}\n')
  assert.equal(result.removed, 1)
  assert.equal(result.added, 2)
  assert.ok(result.rows.some(row => row.kind === 'same' && row.text === '  '))
  assert.equal(compare('', '\n').added, 2)
  assert.equal(compare('a\n', 'a').removed, 1)
})

test('prefix and suffix remain paired around a changed middle', () => {
  const result = compare('start\nold\nkeep\nold2\nend', 'start\nnew\nkeep\nnew2\nend')
  assert.deepEqual(result.rows.filter(row => row.kind === 'same').map(row => row.text), ['start', 'keep', 'end'])
  assert.equal(result.added, 2)
  assert.equal(result.removed, 2)
})

test('insertions and deletions at both ends preserve the common middle', () => {
  const added = compare('a\nb', 'before\na\nb\nafter')
  assert.equal(added.added, 2)
  assert.equal(added.removed, 0)
  const removed = compare('before\na\nb\nafter', 'a\nb')
  assert.equal(removed.added, 0)
  assert.equal(removed.removed, 2)
})

test('repeated code lines are retained once per original occurrence', () => {
  const result = compare('a\nb\na\nb\na', 'b\na\nb\na\nb')
  assert.equal(result.added, 1)
  assert.equal(result.removed, 1)
  assert.equal(result.rows.filter(row => row.kind === 'same').length, 4)
})

test('a large different middle uses bounded fallback while preserving prefix and suffix', () => {
  const oldCode = 'head\n' + Array(501).fill('x').join('\n') + '\ntail'
  const newCode = 'head\n' + Array(501).fill('y').join('\n') + '\ntail'
  const result = compare(oldCode, newCode)
  assert.equal(result.simplified, true)
  assert.equal(result.added, 501)
  assert.equal(result.removed, 501)
  assert.deepEqual(result.rows.filter(row => row.kind === 'same').map(row => row.text), ['head', 'tail'])
})

test('LCS is retained at the middle size boundary and common prefixes reduce its cost', () => {
  const result = compare(Array(500).fill('x').join('\n'), Array(500).fill('y').join('\n'))
  assert.equal(result.simplified, false)
  const prefix = Array(2000).fill('same').join('\n') + '\n'
  const smallMiddle = compare(prefix + 'old', prefix + 'new')
  assert.equal(smallMiddle.simplified, false)
  assert.equal(smallMiddle.added, 1)
})

test('near-limit submissions with thousands of short lines reconstruct exactly using fallback', () => {
  const result = compare('a\n'.repeat(4999), 'b\n'.repeat(4999))
  assert.equal(result.simplified, true)
  assert.equal(result.added, 4999)
  assert.equal(result.removed, 4999)
  assert.equal(result.rows.at(-1).text, '')
  assert.equal(result.rows.at(-1).kind, 'same')
})
