import assert from 'node:assert/strict';
import { run } from './wasi.mjs';

assert.deepEqual(run('<?= PHP_VERSION ?> Total ✓ <?= 6*7 ?>'),
  {status: 0, stdout: '8.6.1 Total ✓ 42', stderr: ''});
assert.match(run('<?php echo ;').stderr, /Parse error/);
assert.match(run('<?php throw new Exception("oops");').stderr, /oops/);
assert.equal(run('<?php echo strlen(random_bytes(32));').stdout, '32');
// PHP 8.6 partial function application uses the request-local cache.
assert.deepEqual(run('<?php $twice = str_repeat(?, 2); echo $twice("go");'),
  {status: 0, stdout: 'gogo', stderr: ''});
for (const length of [127, 128, 16383, 16384, 2097152]) {
  const source = '<?= 42 ?>'.padStart(length - 2, ' ');
  assert.equal(run(source).stdout, source.slice(0, -9) + '42');
}
console.log('PHP WASI smoke tests passed');
assert.equal(run('<?php exit(42);').status, 256 + 42);
assert.equal(run('<?php exit;').status, 0);
