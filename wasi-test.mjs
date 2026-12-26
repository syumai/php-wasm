import assert from 'node:assert/strict';
import { run } from './wasi.mjs';

assert.deepEqual(run('<?= PHP_VERSION ?> Total ✓ <?= 6*7 ?>'),
  {status: 0, stdout: '8.5.0 Total ✓ 42', stderr: ''});
assert.match(run('<?php echo ;').stderr, /Parse error/);
assert.match(run('<?php throw new Exception("oops");').stderr, /oops/);
assert.equal(run('<?php echo strlen(random_bytes(32));').stdout, '32');
for (const length of [127, 128, 16383, 16384, 2097152]) {
  const source = '<?= 42 ?>'.padStart(length - 2, ' ');
  assert.equal(run(source).stdout, source.slice(0, -9) + '42');
}
console.log('PHP WASI smoke tests passed');
