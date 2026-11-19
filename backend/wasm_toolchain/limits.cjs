'use strict';

// Apply this after verifying the toolchain hash, before WebAssembly.compile.
// This bounds each defined memory, not the total memory used by a process.
function limitMemory(input, maxPages) {
  if (!Number.isInteger(maxPages) || maxPages < 0 || maxPages > 65536) {
    throw new Error('Invalid WebAssembly memory cap');
  }
  let bytes;
  if (input instanceof ArrayBuffer) bytes = new Uint8Array(input);
  else if (input instanceof Uint8Array) bytes = input;
  else throw new Error('Expected WebAssembly bytes');
  const header = [0, 97, 115, 109, 1, 0, 0, 0];
  if (bytes.length < 8 || header.some((value, index) => bytes[index] !== value)) {
    throw new Error('Invalid WebAssembly header');
  }

  function reader(start, end) {
    let position = start;
    const byte = () => {
      if (position >= end) throw new Error('Truncated WebAssembly section');
      return bytes[position++];
    };
    const uint = () => {
      let value = 0;
      for (let index = 0; index < 5; index++) {
        const next = byte();
        if (index === 4 && (next & 0xf0)) throw new Error('Invalid WebAssembly u32');
        value += (next & 0x7f) * (2 ** (index * 7));
        if (!(next & 0x80)) return value;
      }
      throw new Error('Invalid WebAssembly u32');
    };
    const name = () => {
      const length = uint();
      if (length > end - position) throw new Error('Truncated WebAssembly name');
      position += length;
    };
    return {byte, uint, name, get position() {return position;}, get remaining() {return end - position;}};
  }
  function encode(value) {
    const result = [];
    do {
      const low = value % 128;
      value = Math.floor(value / 128);
      result.push(low | (value ? 0x80 : 0));
    } while (value);
    return result;
  }
  function rejectImportedMemory(start, end) {
    const source = reader(start, end);
    const count = source.uint();
    for (let index = 0; index < count; index++) {
      source.name(); source.name();
      const kind = source.byte();
      if (kind === 0) source.uint();
      else if (kind === 1) {
        const type = source.byte();
        if (type !== 0x70 && type !== 0x6f) throw new Error('Unsupported WebAssembly table type');
        const flags = source.uint();
        if (flags !== 0 && flags !== 1) throw new Error('Unsupported WebAssembly table limits');
        const minimum = source.uint();
        if (flags && source.uint() < minimum) throw new Error('Invalid WebAssembly table limits');
      } else if (kind === 2) {
        // An imported memory is created elsewhere and cannot be capped by rewriting section 5.
        throw new Error('Imported WebAssembly memory is not permitted');
      } else if (kind === 3) {
        const type = source.byte();
        if (![0x7f, 0x7e, 0x7d, 0x7c, 0x7b, 0x70, 0x6f].includes(type) || source.byte() > 1) {
          throw new Error('Unsupported WebAssembly global type');
        }
      } else if (kind === 4) {
        if (source.byte() !== 0) throw new Error('Unsupported WebAssembly tag');
        source.uint();
      } else throw new Error('Unsupported WebAssembly import');
    }
    if (source.remaining !== 0) throw new Error('Invalid WebAssembly import section');
  }

  const chunks = [Buffer.from(header)];
  const seen = new Set();
  let position = 8;
  while (position < bytes.length) {
    const start = position;
    const source = reader(position, bytes.length);
    const kind = source.byte();
    const size = source.uint();
    const body = source.position;
    if (size > bytes.length - body || kind > 13 || (kind !== 0 && seen.has(kind))) {
      throw new Error('Invalid WebAssembly section');
    }
    if (kind !== 0) seen.add(kind);
    const end = body + size;
    if (kind === 2) rejectImportedMemory(body, end);
    if (kind === 5) {
      const memories = reader(body, end);
      const count = memories.uint();
      if (count > Math.floor(memories.remaining / 2)) throw new Error('Invalid WebAssembly memory count');
      const limited = encode(count);
      for (let index = 0; index < count; index++) {
        const flags = memories.uint();
        if ((flags & 4) !== 0) throw new Error('WebAssembly memory64 is not permitted');
        if (flags > 3 || flags === 2) throw new Error('Unsupported WebAssembly memory flags');
        const minimum = memories.uint();
        const existingMax = flags & 1 ? memories.uint() : 65536;
        if (minimum > maxPages || existingMax > 65536 || minimum > existingMax) {
          throw new Error('WebAssembly memory exceeds its limit');
        }
        limited.push(...encode(flags | 1), ...encode(minimum), ...encode(Math.min(existingMax, maxPages)));
      }
      if (memories.remaining !== 0) throw new Error('Invalid WebAssembly memory section');
      chunks.push(Buffer.from([5, ...encode(limited.length)]), Buffer.from(limited));
    } else chunks.push(Buffer.from(bytes.subarray(start, end)));
    position = end;
  }
  return Buffer.concat(chunks);
}

module.exports = {limitMemory};
