"""Bound the toolchain's own WebAssembly memories before compiling student input."""
import base64
import json
import shutil
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent / 'wasm_toolchain'
HEADER = b'\0asm\x01\0\0\0'


def uint(value):
    result = bytearray()
    while True:
        low = value & 127
        value >>= 7
        result.append(low | (128 if value else 0))
        if not value:
            return bytes(result)


def section(kind, body):
    return bytes([kind]) + uint(len(body)) + body


def module(memories, export=True):
    body = uint(len(memories))
    for flags, minimum, maximum in memories:
        body += uint(flags) + uint(minimum)
        if flags & 1:
            body += uint(maximum)
    result = HEADER + section(5, body)
    if export:
        result += section(7, b'\x01\x06memory\x02\x00')
    return result


@unittest.skipUnless(shutil.which('node'), 'Node.js is needed for the isolated WASM runner')
class WasmMemoryLimitTests(unittest.TestCase):
    def node(self, script, payload=None):
        prelude = "const {limitMemory} = require('./limits.cjs'); const fs = require('node:fs');\n"
        prelude += "const input = JSON.parse(fs.readFileSync(0,'utf8'));\n"
        result = subprocess.run([shutil.which('node'), '-e', prelude + script], cwd=ROOT,
                                input=json.dumps(payload or {}), text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_unbounded_memory_is_capped_and_actual_growth_cannot_exceed_it(self):
        encoded = base64.b64encode(module([(0, 1, None)])).decode()
        data = self.node("""
const source = Buffer.from(input.wasm, 'base64');
const original = Buffer.from(source);
const limited = limitMemory(source, 3);
const memory = new WebAssembly.Instance(new WebAssembly.Module(limited)).exports.memory;
const first = memory.grow(2);
let blocked = false; try { memory.grow(1); } catch (error) { blocked = error instanceof RangeError; }
process.stdout.write(JSON.stringify({first,blocked,pages:memory.buffer.byteLength/65536,unchanged:source.equals(original)}));
""", {'wasm': encoded})
        self.assertEqual(data, {'first': 1, 'blocked': True, 'pages': 3, 'unchanged': True})

    def test_existing_lower_maximum_is_kept_and_larger_one_is_reduced(self):
        data = self.node("""
const results = input.modules.map(text => {
  const memory = new WebAssembly.Instance(new WebAssembly.Module(limitMemory(Buffer.from(text,'base64'),3))).exports.memory;
  let grows=0; while (true) { try {memory.grow(1);grows++;} catch {break;} }
  return {grows,pages:memory.buffer.byteLength/65536};
}); process.stdout.write(JSON.stringify(results));
""", {'modules': [base64.b64encode(module([(1, 1, cap)])).decode() for cap in [2, 6]]})
        self.assertEqual(data, [{'grows': 1, 'pages': 2}, {'grows': 2, 'pages': 3}])

    def test_multiple_memories_and_custom_sections_keep_their_structure(self):
        custom = section(0, b'\x04notehello')
        source = HEADER + custom + module([(0, 0, None), (1, 1, 2)], export=False)[8:]
        expected = HEADER + custom + module([(1, 0, 3), (1, 1, 2)], export=False)[8:]
        data = self.node("""
const source = Buffer.from(input.wasm,'base64');
const surrounded = Buffer.concat([Buffer.from([99]),source,Buffer.from([98])]);
const sliced = new Uint8Array(surrounded.buffer,surrounded.byteOffset+1,source.length);
const asArrayBuffer = sliced.slice().buffer;
process.stdout.write(JSON.stringify({view:limitMemory(sliced,3).toString('base64'),arrayBuffer:limitMemory(asArrayBuffer,3).toString('base64')}));
""", {'wasm': base64.b64encode(source).decode()})
        self.assertEqual(data, {'view': base64.b64encode(expected).decode(),
                                'arrayBuffer': base64.b64encode(expected).decode()})

    def test_rejects_memory64_imported_memory_invalid_limits_and_truncated_data(self):
        imports = section(2, b'\x01\x03env\x06memory\x02\x00\x01')
        invalid = [
            b'bad', HEADER[:-1], HEADER + b'\x05\x7f\x00',
            HEADER + b'\x05\xff\xff\xff\xff\x10',
            module([(4, 1, None)]), module([(2, 1, None)]), module([(8, 1, None)]),
            module([(0, 4, None)]), module([(1, 2, 1)]), module([(1, 1, 65537)]),
            HEADER + section(5, b'\x01\x00'), HEADER + section(5, b'\x00\x00'),
            HEADER + section(5, b'\x00') + section(5, b'\x00'),
            HEADER + section(5, b'\x01\x80\x80\x80\x80\x80\x00\x01'),
            HEADER + imports, HEADER + section(2, b'\x01\xff'),
        ]
        data = self.node("""
const rejected=input.modules.map(text=>{try {limitMemory(Buffer.from(text,'base64'),3);return false;}catch{return true;}});
const badCaps=[-1,1.5,65537,'3',null,Infinity,NaN].map(cap=>{try {limitMemory(Buffer.from(input.valid,'base64'),cap);return false;}catch{return true;}});
process.stdout.write(JSON.stringify({rejected,badCaps}));
""", {'modules': [base64.b64encode(item).decode() for item in invalid],
          'valid': base64.b64encode(module([(0, 1, None)])).decode()})
        self.assertTrue(all(data['rejected']), data)
        self.assertTrue(all(data['badCaps']), data)

    def test_wasm_memory_grow_instruction_returns_minus_one_at_limit(self):
        # () -> i32; memory.grow(1), returning the instruction result directly.
        source = (HEADER + section(1, b'\x01\x60\x00\x01\x7f')
                  + section(3, b'\x01\x00') + section(5, b'\x01\x00\x01')
                  + section(7, b'\x01\x04grow\x00\x00')
                  + section(10, b'\x01\x06\x00\x41\x01\x40\x00\x0b'))
        data = self.node("""
const app = new WebAssembly.Instance(new WebAssembly.Module(limitMemory(Buffer.from(input.wasm,'base64'),2)));
process.stdout.write(JSON.stringify([app.exports.grow(),app.exports.grow()]));
""", {'wasm': base64.b64encode(source).decode()})
        self.assertEqual(data, [1, -1])

    @unittest.skipUnless((ROOT / '.runtime' / 'memfs').exists(), 'Optional verified toolchain is not installed')
    def test_real_memfs_memory_has_enforced_maximum_after_rewrite(self):
        data = self.node("""
const raw = fs.readFileSync('.runtime/memfs');
const imports = {env:{abort(){throw Error('abort');},host_write(){},host_read(){},memfs_log(){},copy_in(){},copy_out(){}}};
const limited = limitMemory(raw,16);
const instance = new WebAssembly.Instance(new WebAssembly.Module(limited),imports);
const memory = instance.exports.memory;
const initial=memory.buffer.byteLength/65536;
memory.grow(16-initial);
let blocked=false;try {memory.grow(1);}catch(error){blocked=error instanceof RangeError;}
process.stdout.write(JSON.stringify({initial,pages:memory.buffer.byteLength/65536,blocked}));
""")
        self.assertLessEqual(data['initial'], 16)
        self.assertEqual(data['pages'], 16)
        self.assertTrue(data['blocked'])


if __name__ == '__main__':
    unittest.main()
