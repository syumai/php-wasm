import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {run} from '../wasi.mjs';

const source = readFileSync(new URL('./smoke.php', import.meta.url), 'utf8');
const modules = 'igbinary,msgpack,ds,redis,brotli,timezonedb';
const result = run(source, {GPHP_BUILTINS: modules});
assert.equal(result.status, 0, result.stderr);
assert.equal(result.stderr, '');
assert.match(result.stdout, /PECL checks passed/);
process.stdout.write(result.stdout);

const cli = run(`<?php
if (PHP_SAPI !== 'cli' || headers_sent()) throw new Exception('CLI startup');
if (ini_set('session.serialize_handler', 'msgpack') === false) throw new Exception('session');
ob_start();
phpinfo(INFO_MODULES);
if (!str_contains(ob_get_clean(), 'igbinary support => enabled')) throw new Exception('module info');
trigger_error('cli notice');
`, {GPHP_CLI: '1', GPHP_BUILTINS: modules});
assert.equal(cli.status, 0, cli.stderr);
assert.match(cli.stderr, /cli notice/);
assert.doesNotMatch(cli.stderr, /PHP Request Startup/);

const sdk = run(`<?php

if (extension_loaded('redis') || !extension_loaded('ds')) throw new Exception('selection');
if (!extension_loaded('demo') || phpversion('demo') !== '1.2') throw new Exception('sdk');
if ((new ReflectionFunction('demo_join'))->getExtensionName() !== 'demo') throw new Exception('reflection');
if (demo_join("a", 3) !== 45) throw new Exception('arguments');
if (DEMO_TEST !== 42 || Demo::test(1) !== 43) throw new Exception('class');
echo "Zend SDK passed";
`, {GPHP_BUILTINS: 'ds', GPHP_SDK_MODULES: 'demo|1.2|demo_join|DEMO_TEST=42|Demo:test'}, (memory, ptr) => {
  const [name, len, count, args, result] = new Uint32Array(memory.buffer, ptr, 7);
  const symbol = Buffer.from(memory.buffer, name, len).toString();
  assert.equal(symbol, count === 2 ? 'demo_join' : 'Demo::test');
  const view = new DataView(memory.buffer);
  const last = args + (count-1)*16;
  assert.equal(view.getUint8(last+8), 4);
  view.setInt32(result, view.getInt32(last,true)+42, true);
  view.setUint32(result+8, 4, true);
  return 0;
});
assert.equal(sdk.status, 0, sdk.stderr);
assert.equal(sdk.stdout, 'Zend SDK passed');

const refs = run(`<?php
$x = 40;
if (!update_total(2, $x) || $x !== 42) throw new Exception('reference');
echo 'ok';
`, {GPHP_SDK_MODULES: 'counter|1|update_total~2||'}, (memory, ptr) => {
  const [, , argc, args, result] = new Uint32Array(memory.buffer, ptr, 7);
  assert.equal(argc, 2);
  const view = new DataView(memory.buffer);
  assert.equal(view.getUint8(args + 24), 10); // IS_REFERENCE
  const value = view.getUint32(args + 16, true) + 8;
  assert.equal(view.getUint8(value + 8), 4); // IS_LONG
  view.setInt32(value, view.getInt32(value, true) + view.getInt32(args, true), true);
  view.setUint32(result + 8, 3, true); // IS_TRUE
  return 0;
});
assert.equal(refs.status, 0, refs.stderr);
assert.equal(refs.stdout, 'ok');
