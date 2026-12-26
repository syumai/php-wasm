import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { WASI } from 'node:wasi';

const mod = new WebAssembly.Module(readFileSync(process.argv[2] || 'php-wasi.wasm'));
assert.deepEqual(WebAssembly.Module.imports(mod).filter(
  i => i.module !== 'wasi_snapshot_preview1'), []);

// Exercise the generated service (service 0, method 0) with a short
// protobuf string. Each instance owns one embedded interpreter.
function run(source) {
  const wasi = new WASI({ version: 'preview1', returnOnExit: true });
  const instance = new WebAssembly.Instance(mod, wasi.getImportObject());
  wasi.initialize(instance);
  const { memory, wasm_init, wasm_alloc, w_0_0 } = instance.exports;
  wasm_init();
  const code = Buffer.from('?>' + source);
  assert.ok(code.length < 128);
  const req = Buffer.concat([Buffer.from([10, code.length]), code]);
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
assert.deepEqual(run('<?= PHP_VERSION ?> Total ✓ <?= 6*7 ?>'),
  {status: 0, stdout: '8.5.0 Total ✓ 42', stderr: ''});
assert.match(run('<?php echo ;').stderr, /Parse error/);
assert.match(run('<?php throw new Exception("oops");').stderr, /oops/);
assert.equal(run('<?php echo strlen(random_bytes(32));').stdout, '32');
console.log('PHP WASI smoke tests passed');
