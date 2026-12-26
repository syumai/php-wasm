import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { run } from './php.mjs';

const wasm = readFileSync(new URL('./php.wasm', import.meta.url));
test('mixed HTML and PHP', async () => {
  assert.deepEqual(await run('Result ✓ <?= 6 * 7 ?>', wasm),
    { status: 0, stdout: 'Result ✓ 42', stderr: '' });
});
test('syntax error', async () => {
  const result = await run('<?php echo ;', wasm);
  assert.notEqual(result.status, 0);
  assert.match(result.stderr, /Parse error/);
});
test('invalid wasm rejects', async () => {
  await assert.rejects(run('', new Uint8Array()), WebAssembly.CompileError);
});
test('Playground PHP release', async () => {
  assert.deepEqual(await run('<?= PHP_VERSION ?>', wasm),
    { status: 0, stdout: '8.6.2-dev', stderr: '' });
});
