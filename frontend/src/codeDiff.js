const MAX_MIDDLE_CELLS = 250000

// Keep every line exactly as written, including indentation and trailing blanks.
export function compareCodeVersions(oldCode = '', newCode = '') {
  const oldLines = oldCode === '' ? [] : oldCode.split('\n')
  const newLines = newCode === '' ? [] : newCode.split('\n')
  let prefix = 0
  while (prefix < oldLines.length && prefix < newLines.length && oldLines[prefix] === newLines[prefix]) prefix++
  let suffix = 0
  while (suffix < oldLines.length - prefix && suffix < newLines.length - prefix
    && oldLines[oldLines.length - suffix - 1] === newLines[newLines.length - suffix - 1]) suffix++

  const rows = []
  let oldLine = 1, newLine = 1, added = 0, removed = 0, simplified = false
  function append(kind, text) {
    rows.push({kind, oldLine: kind === 'added' ? null : oldLine++, newLine: kind === 'removed' ? null : newLine++, text})
    if (kind === 'added') added++
    if (kind === 'removed') removed++
  }
  for (let i = 0; i < prefix; i++) append('same', oldLines[i])

  const oldEnd = oldLines.length - suffix, newEnd = newLines.length - suffix
  const oldCount = oldEnd - prefix, newCount = newEnd - prefix
  if (!oldCount || !newCount || oldCount * newCount > MAX_MIDDLE_CELLS) {
    simplified = oldCount * newCount > MAX_MIDDLE_CELLS
    for (let i = prefix; i < oldEnd; i++) append('removed', oldLines[i])
    for (let i = prefix; i < newEnd; i++) append('added', newLines[i])
  } else {
    // Bound the LCS middle so large, mostly different submissions stay responsive.
    const width = newCount + 1
    const lengths = new Uint32Array((oldCount + 1) * width)
    for (let i = oldCount - 1; i >= 0; i--) {
      for (let j = newCount - 1; j >= 0; j--) {
        lengths[i * width + j] = oldLines[prefix + i] === newLines[prefix + j]
          ? lengths[(i + 1) * width + j + 1] + 1
          : Math.max(lengths[(i + 1) * width + j], lengths[i * width + j + 1])
      }
    }
    let i = 0, j = 0
    while (i < oldCount && j < newCount) {
      if (oldLines[prefix + i] === newLines[prefix + j]) {
        append('same', oldLines[prefix + i]); i++; j++
      } else if (lengths[(i + 1) * width + j] >= lengths[i * width + j + 1]) {
        append('removed', oldLines[prefix + i++])
      } else {
        append('added', newLines[prefix + j++])
      }
    }
    while (i < oldCount) append('removed', oldLines[prefix + i++])
    while (j < newCount) append('added', newLines[prefix + j++])
  }
  for (let i = oldEnd; i < oldLines.length; i++) append('same', oldLines[i])
  return {rows, added, removed, simplified}
}
