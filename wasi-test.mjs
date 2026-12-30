import { mkdtempSync, readdirSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

import assert from 'node:assert/strict';
import { createReactor, run } from './wasi.mjs';

assert.deepEqual(run('<?= PHP_VERSION ?> Total ✓ <?= 6*7 ?>'),
  {status: 0, stdout: '8.6.1 Total ✓ 42', stderr: ''});
assert.match(run('<?php echo ;').stderr, /Parse error/);
assert.equal(run(`<?php echo json_encode([
    filter_var('42', FILTER_VALIDATE_INT),
    filter_var('42x', FILTER_VALIDATE_INT),
    filter_var('127.0.0.1', FILTER_VALIDATE_IP)
]);`).stdout, '[42,false,"127.0.0.1"]');
assert.match(run('<?php throw new Exception("oops");').stderr, /oops/);
assert.equal(run('<?php echo strlen(random_bytes(32));').stdout, '32');
// PHP 8.6 partial function application uses the request-local cache.
assert.deepEqual(run('<?php $twice = str_repeat(?, 2); echo $twice("go");'),
  {status: 0, stdout: 'gogo', stderr: ''});
for (const length of [127, 128, 16383, 16384, 2097152]) {
  const source = '<?= 42 ?>'.padStart(length - 2, ' ');
  assert.equal(run(source).stdout, source.slice(0, -9) + '42');
}
assert.equal(run('<?php exit(42);').status, 256 + 42);
assert.equal(run('<?php exit;').status, 0);

const ok = (stdout = '') => ({status: 0, stdout, stderr: ''});
assert.deepEqual(run(`<?php
$db = new SQLite3(':memory:');
if ($db->querySingle('SELECT sqlite_version()') !== SQLite3::version()['versionString']
    || $db->querySingle('SELECT 6 * 7') !== 42) {
    throw new Exception('SQLite3 query failed');
}
$db->close();
if (ICONV_IMPL !== 'libiconv' || iconv('UTF-8', 'UTF-8//IGNORE', "a\\xffb") !== 'ab'
    || iconv('UTF-8', 'ASCII//TRANSLIT', 'café') !== "caf'e") {
    throw new Exception('GNU iconv conversion failed');
}
$zip = new ZipArchive();
$zip->openString();
$zip->addFromString('doc.txt', '東京');
$bytes = $zip->closeString();
$zip->openString($bytes);
$text = $zip->getFromName('doc.txt');
echo iconv('UTF-16LE', 'UTF-8', iconv('UTF-8', 'UTF-16LE', $text)),
     ':', iconv_strlen($text, 'UTF-8'), ':',
     (new finfo(FILEINFO_MIME_TYPE))->buffer('%PDF-1.7');
`), ok('東京:2:application/pdf'));
const extensions = `
if (!extension_loaded('intl') || !extension_loaded('gmp')
    || !defined('INTL_ICU_VERSION') || !defined('GMP_VERSION')
    || Normalizer::normalize("e\\u{301}") !== 'é'
    || grapheme_strlen("A👩‍💻") !== 2
    || idn_to_ascii('bücher.de') !== 'xn--bcher-kva.de'
    || (new Collator('sv_SE'))->compare('Ö', 'Z') <= 0
    || (new NumberFormatter('de_DE', NumberFormatter::DECIMAL))->format(1234.5) !== '1.234,5'
    || (new IntlDateFormatter('ja_JP', 0, 0, 'UTC', null, 'yyyy年MM月dd日'))->format(0) !== '1970年01月01日'
    || transliterator_transliterate('Any-Latin; Latin-ASCII', 'Été') !== 'Ete'
    || gmp_strval(gmp_init('18446744073709551616') + 42) !== '18446744073709551658'
    || gmp_strval(gmp_fact(25)) !== '15511210043330985984000000'
    || gmp_strval(gmp_import(gmp_export(gmp_pow(2, 80)))) !== '1208925819614629174706176') {
    throw new Exception('ICU or GMP check failed');
}
if (!gd_info()['FreeType Support'] || !function_exists('imageftbbox') || !function_exists('imagettftext')) {
    throw new Exception('Missing FreeType support');
}
foreach ([PASSWORD_ARGON2I, PASSWORD_ARGON2ID] as $algorithm) {
    $options = ['memory_cost'=>1024, 'time_cost'=>2, 'threads'=>2];
    $hash = password_hash('fixture', $algorithm, $options);
    if (!password_verify('fixture', $hash) || password_verify('other', $hash)
        || password_needs_rehash($hash, $algorithm, $options)
        || password_get_info($hash)['options'] != $options) {
        throw new Exception('Argon2 round trip failed');
    }
}
$db = new PDO('sqlite::memory:');
$db->exec('CREATE TABLE posts(id INTEGER PRIMARY KEY, title TEXT UNIQUE)');
$stmt = $db->prepare('INSERT INTO posts(title) VALUES (?)');
$stmt->execute(['東京']);
$db->beginTransaction();
$stmt->execute(['rollback']);
$db->rollBack();
$rows = $db->query('SELECT title FROM posts')->fetchAll(PDO::FETCH_COLUMN);
$key = str_repeat("K", 32);
$iv = str_repeat("I", 16);
$encrypted = openssl_encrypt('cookie', 'aes-256-cbc', $key, 0, $iv);
$plain = openssl_decrypt($encrypted, 'aes-256-cbc', $key, 0, $iv);
$bytes = openssl_random_pseudo_bytes(32, $strong);
echo json_encode([PDO::getAvailableDrivers(), $rows, $encrypted, $plain, $strong, strlen($bytes), $bytes !== openssl_random_pseudo_bytes(32)], JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
`;
const expectedExtensions = ok('[["sqlite"],["東京"],"YSIgT/lPmtmCtl7bnSjCnQ==","cookie",true,32,true]');
assert.deepEqual(run('<?php ' + extensions), expectedExtensions);


assert.deepEqual(run('<?php $x = 41; echo $x; ?>'), ok('41'));
assert.deepEqual(run('<?= isset($x) ? "leak" : "fresh" ?>'), ok('fresh'));
assert.deepEqual(run('<?php register_shutdown_function(function(){echo "done";}); echo "a"; exit;'), ok('adone'));

{
  const a = createReactor();
  const b = createReactor();
  const h = a.init();
  const other = b.init();
  assert.notEqual(h, 0n);
  assert.notEqual(other, 0n);
  assert.equal(a.init(), 0n);
  assert.equal(a.eval(h + 1n, 'exit;').status, 1);
  assert.equal(a.close(h + 1n).status, 1);
  assert.deepEqual(a.eval(h, `
    $x = 41;
    function inc($n) { return $n + 1; }
    echo inc($x);
  `), ok('42'));
  const inspect = 'echo json_encode([isset($x), function_exists("inc")]);';
  assert.deepEqual(a.eval(h, inspect), ok('[true,true]'));
  assert.deepEqual(b.eval(other, inspect), ok('[false,false]'));
  assert.deepEqual(b.close(other), ok());

  assert.deepEqual(a.eval(h, `
    class Counter { public int $value = 0; }
    $counter = new Counter();
    register_shutdown_function(function () { echo "done"; });
    ob_start();
    echo ++$counter->value;
  `), ok('1'));
  assert.deepEqual(a.eval(h, 'echo ++$counter->value;'), ok('2'));
  const error = a.eval(h, 'echo ;');
  assert.equal(error.status, 2);
  assert.match(error.stderr, /Parse error/);
  assert.equal(error.stdout, '');
  assert.deepEqual(a.eval(h, 'try { throw new Exception(); } catch (Exception $e) { echo inc($x); }'), ok('42'));
  assert.match(a.eval(h, 'trigger_error("test warning", E_USER_WARNING);').stderr, /test warning/);
  assert.deepEqual(a.eval(h, 'echo $counter->value;'), ok('2'));
  for (let i = 0; i < 3; ++i) {
    const out = a.eval(h, 'echo str_repeat("x", 3 << 20);');
    assert.equal(out.status, 0);
    assert.equal(out.stdout.length, 3 << 20);
  }
  assert.deepEqual(a.close(h), ok('done'));
  assert.equal(a.eval(h, 'echo 1;').status, 1);
  const next = a.init();
  assert.notEqual(next, h);
  assert.equal(a.close(h).status, 1);
  assert.deepEqual(a.eval(next, inspect), ok('[false,false]'));
  assert.deepEqual(a.eval(next, extensions), expectedExtensions);
  assert.deepEqual(a.close(next), ok());
}

for (const [code, status] of [
  ['throw new Exception("uncaught");', 4],
  ['function dup() {} function dup() {}', 4],
  ['echo str_repeat("x", 8388609);', 3],
  ['exit;', 256], ['exit(42);', 298],
]) {
  const php = createReactor();
  const h = php.init();
  const result = php.eval(h, code);
  assert.equal(result.status, status, code);
  if (status === 4) assert.match(result.stderr, /Fatal error/);
  assert.equal(php.eval(h, 'echo 1;').status, 1);
  assert.equal(php.init(), 0n);
}

// Probe a memory-only continuation in a new, initialized instance of the
// same build. No handles to external resources are live at the boundary.
{
  const original = createReactor();
  const h = original.init();
  assert.deepEqual(original.eval(h, `
    class Box { public $value = 41; }
    function inc($box) { return ++$box->value; }
    $box = new Box;
    $data = str_repeat('z', 12 << 20);
  `), ok());
  const saved = new Uint8Array(original.memory.buffer).slice();
  const restored = createReactor();
  const pages = (saved.length - restored.memory.buffer.byteLength) / 65536;
  assert.ok(pages > 0);
  restored.memory.grow(pages);
  new Uint8Array(restored.memory.buffer).set(saved);
  assert.deepEqual(restored.eval(h, 'echo inc($box), ":", strlen($data), $data[-1];'), ok('42:12582912z'));
  assert.deepEqual(restored.eval(h, 'echo inc($box);'), ok('43'));
  assert.deepEqual(original.eval(h, 'echo $box->value;'), ok('41'));
  assert.deepEqual(restored.close(h), ok());
  assert.deepEqual(original.close(h), ok());
}


assert.deepEqual(run(`<?php
$xml = new XMLWriter();
$xml->openMemory();
$xml->writeElement("label", "東京");
$data = gzdecode(gzencode($xml->outputMemory()));
$doc = new DOMDocument();
$doc->loadXML($data);
$reader = XMLReader::XML($data);
$reader->read();
$parser = xml_parser_create();
echo json_encode([
    mb_strlen($doc->documentElement->textContent, "UTF-8"),
    (string) simplexml_load_string($data) === $reader->readString(),
    xml_parse($parser, $data, true),
    class_exists(Phar::class),
    session_status() === PHP_SESSION_NONE,
    isset(getrusage()['ru_utime.tv_usec']),
    headers_sent(),
]);`), ok('[2,true,1,true,true,true,false]'));

assert.deepEqual(run(`<?php
$img = imagecreatetruecolor(3, 2);
imagesetpixel($img, 1, 1, 0x123456);
ob_start();
imagepng($img);
$copy = imagecreatefromstring(ob_get_clean());
echo json_encode([
    imagesx($copy), imagesy($copy), imagecolorat($copy, 1, 1),
    bcadd("98765432101234567890", "1"),
    DNS_MX, DNS_A,
    gphp_request_body("raw input"),
    file_get_contents("php://input"), file_get_contents("php://input")
]);`), ok('[3,2,1193046,"98765432101234567891",16384,1,true,"raw input","raw input"]'));
const uploadDir = mkdtempSync(join(tmpdir(), 'php-upload-'));
try {
  const reactor = createReactor({TMPDIR: '/tmp'}, undefined, {'/tmp': uploadDir});
  const handle = reactor.init('YQBi,,');
  assert.ok(handle);
  assert.deepEqual(reactor.eval(handle, `
    [$a,$b]=$__gphp_paths;
    echo bin2hex(file_get_contents($a)), filesize($b), is_uploaded_file($b),
         move_uploaded_file($a, '/tmp/saved'), (int)move_uploaded_file($a, '/tmp/again');
  `), ok('6100620110'));
  assert.deepEqual(reactor.close(handle), ok());
  assert.deepEqual(readdirSync(uploadDir), ['saved']);
  assert.equal(createReactor().init('/tmp/anything'), 0n);
} finally {
  rmSync(uploadDir, {recursive: true, force: true});
}
console.log('PHP WASI document, extension, session, memory restore and upload tests passed');
