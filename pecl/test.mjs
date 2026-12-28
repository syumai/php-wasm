import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {run} from '../wasi.mjs';

const source = readFileSync(new URL('./smoke.php', import.meta.url), 'utf8');
const result = run(source);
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
`, {GPHP_CLI: '1'});
assert.equal(cli.status, 0, cli.stderr);
assert.match(cli.stderr, /cli notice/);
assert.doesNotMatch(cli.stderr, /PHP Request Startup/);
