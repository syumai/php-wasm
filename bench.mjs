import assert from 'node:assert/strict';
import { run } from './wasi.mjs';

console.log(process.version, process.platform, process.arch);
for (const [name, source, expected] of [
  ['Echo', '<?= 42 ?>', '42'],
  ['Loop', '<?php $s=0;for($i=0;$i<10000;$i++)$s+=$i;echo $s;', '49995000'],
  ['Fib', '<?php function f($n){return $n<2?$n:f($n-1)+f($n-2);}echo f(18);', '2584'],
]) {
  const check = () => assert.deepEqual(run(source),
    { status: 0, stdout: expected, stderr: '' });
  for (let i = 0; i < 100; i++) check();
  const times = [];
  for (let sample = 0; sample < 10; sample++) {
    const start = performance.now();
    for (let i = 0; i < 100; i++) check();
    times.push((performance.now() - start) / 100);
  }
  times.sort((a, b) => a - b);
  console.log(name, 'ms/request', times.map(t => t.toFixed(3)).join(' '),
    'median', ((times[4] + times[5]) / 2).toFixed(3));
}
