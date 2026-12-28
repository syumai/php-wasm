import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {run} from '../wasi.mjs';

const source = readFileSync(new URL('./smoke.php', import.meta.url), 'utf8');
const modules = 'igbinary,msgpack,ds,redis,brotli,timezonedb';
const result = run(source, {GPHP_ZEND_MODULES: modules});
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
`, {GPHP_CLI: '1', GPHP_ZEND_MODULES: modules});
assert.equal(cli.status, 0, cli.stderr);
assert.match(cli.stderr, /cli notice/);
assert.doesNotMatch(cli.stderr, /PHP Request Startup/);

const sdk = run(`<?php
function __gphp_native($name, ...$args) { return [$name, $args]; }
if (extension_loaded('redis') || !extension_loaded('ds')) throw new Exception('selection');
if (!extension_loaded('demo') || phpversion('demo') !== '1.2') throw new Exception('sdk');
if ((new ReflectionFunction('demo_join'))->getExtensionName() !== 'demo') throw new Exception('reflection');
if (demo_join("a", 3) !== ['demo_join', ["a", 3]]) throw new Exception('arguments');
if (DEMO_TEST !== 42 || Demo::test(1) !== ['Demo::test', [1]]) throw new Exception('class');
echo "Zend SDK passed";
`, {GPHP_ZEND_MODULES: 'ds', GPHP_SDK_MODULES: 'demo|1.2|demo_join|DEMO_TEST=42|Demo:test'});
assert.equal(sdk.status, 0, sdk.stderr);
assert.equal(sdk.stdout, 'Zend SDK passed');
