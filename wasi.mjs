import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { WASI } from 'node:wasi';

const mod = new WebAssembly.Module(readFileSync(process.argv[2] || 'php-wasi.wasm'));
assert.deepEqual(WebAssembly.Module.imports(mod).filter(
  i => i.module !== 'wasi_snapshot_preview1' && !(i.module === 'gphp' && i.name === 'invoke' && i.kind === 'function')), []);

function varint(n) {
  const bytes = [];
  for (n = BigInt(n); n >= 128n; n >>= 7n) bytes.push(Number(n & 127n) | 128);
  return [...bytes, Number(n)];
}

function readVarint(bytes, offset) {
  let n = 0n;
  for (let i = 0; i < 10 && offset < bytes.length; i++) {
    const b = bytes[offset++];
    n |= BigInt(b & 127) << BigInt(7 * i);
    if (!(b & 128)) return [n, offset];
  }
  throw new Error('Invalid protobuf varint');
}

function sourceField(tag, source) {
  if (source.includes('\0')) throw new Error('NUL in PHP source');
  const code = Buffer.from(source);
  return Buffer.concat([Buffer.from([tag, ...varint(code.length)]), code]);
}

function decode(bytes) {
  assert.equal(bytes[0], 10);
  const [len, pos] = readVarint(bytes, 1);
  assert.equal(Number(len), bytes.length - pos);
  const status = bytes.readUInt32LE(pos);
  const n = bytes.readUInt32LE(pos + 4);
  assert.ok(n + 8 <= len);
  return { status, stdout: bytes.toString('utf8', pos + 8, pos + 8 + n),
    stderr: bytes.toString('utf8', pos + 8 + n) };
}

// Low-level reactor API. Handles are local to the originating instance.
export function createReactor(env = {}, invoke, preopens = {}) {
  const wasi = new WASI({ version: 'preview1', returnOnExit: true, env, preopens });
  const imports = wasi.getImportObject();
  imports.gphp = {invoke: ptr => invoke ? invoke(instance.exports.memory, ptr) : -1};
  const instance = new WebAssembly.Instance(mod, imports);
  wasi.initialize(instance);
  const { memory, wasm_init, wasm_alloc, wasm_free, w_0_0, w_0_1, w_0_2 } = instance.exports;
  wasm_init();

  function call(method, request) {
    const ptr = request.length ? wasm_alloc(request.length) : 0;
    if (request.length && !ptr) throw new Error('Wasm allocation failed');
    Buffer.from(memory.buffer).set(request, ptr);
    const result = method(ptr, request.length);
    const out = Number(BigInt.asUintN(64, result) >> 32n);
    const size = Number(result & 0xffffffffn);
    // Either allocation can grow memory. Copy the response before freeing it.
    const bytes = Buffer.from(new Uint8Array(memory.buffer, out, size));
    wasm_free(ptr);
    wasm_free(out);
    return bytes;
  }

  return {
    memory,
    init(uploads = '') {
      const bytes = call(w_0_2, uploads ? sourceField(10, uploads) : Buffer.alloc(0));
      if (!bytes.length) return 0n;
      assert.equal(bytes[0], 8);
      return readVarint(bytes, 1)[0];
    },
    eval: (h, source) => decode(call(w_0_1, Buffer.concat([
      Buffer.from([8, ...varint(h)]), sourceField(18, source),
    ]))),
    close: h => decode(call(w_0_0, Buffer.from([8, ...varint(h)]))),
  };
}

export function run(source, env = {}, invoke) {
  const php = createReactor(env, invoke);
  const h = php.init();
  if (!h) return {status: 1, stdout: '', stderr: ''};
  const result = php.eval(h, '?>' + source);
  if (result.status === 0 || result.status === 2) {
    const end = php.close(h);
    const total = [result.stdout, result.stderr, end.stdout, end.stderr]
      .reduce((n, text) => n + Buffer.byteLength(text), 0);
    if (total > 8 << 20) return {...result, status: 3};
    result.stdout += end.stdout;
    result.stderr += end.stderr;
    if (end.status) result.status = end.status;
  } else if (result.status === 256) {
    result.status = 0;
  } else if (result.status === 4) {
    result.status = 2;
  }
  return result;
}
