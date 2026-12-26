import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { WASI } from 'node:wasi';

const mod = new WebAssembly.Module(readFileSync(process.argv[2] || 'php-wasi.wasm'));
assert.deepEqual(WebAssembly.Module.imports(mod).filter(
  i => i.module !== 'wasi_snapshot_preview1'), []);

// Protobuf field 1 holds the document as a length-delimited UTF-8 string.
// Each instance owns one embedded interpreter.
export function run(source) {
  const wasi = new WASI({ version: 'preview1', returnOnExit: true });
  const instance = new WebAssembly.Instance(mod, wasi.getImportObject());
  wasi.initialize(instance);
  const { memory, wasm_init, wasm_alloc, w_0_0 } = instance.exports;
  wasm_init();
  const code = Buffer.from('?>' + source);
  const header = [10];
  let size = code.length;
  while (size >= 128) {
    header.push((size & 127) | 128);
    size >>>= 7;
  }
  header.push(size);
  const req = Buffer.concat([Buffer.from(header), code]);
  const ptr = wasm_alloc(req.length);
  Buffer.from(memory.buffer).set(req, ptr);
  const result = w_0_0(ptr, req.length);
  const bytes = Buffer.from(memory.buffer, Number(result >> 32n), Number(result & 0xffffffffn));
  assert.equal(bytes[0], 10);
  let pos = 1;
  while (bytes[pos++] & 128) {}
  const status = bytes.readUInt32LE(pos);
  const n = bytes.readUInt32LE(pos + 4);
  return { status, stdout: bytes.toString('utf8', pos + 8, pos + 8 + n),
    stderr: bytes.toString('utf8', pos + 8 + n) };
}
