<?php
function check(bool $ok, string $message): void {
    if (!$ok) throw new RuntimeException($message);
}

$modules = ['igbinary', 'msgpack', 'ds', 'redis', 'brotli', 'timezonedb'];
foreach ($modules as $module) {
    check(extension_loaded($module), $module);
    echo $module, ' ', phpversion($module), PHP_EOL;
}
$data = ['message' => "東京\0\xff", 'list' => [42, null, false]];
check(igbinary_unserialize(igbinary_serialize($data)) === $data, 'igbinary');
check(msgpack_unpack(msgpack_pack($data)) === $data, 'msgpack');
$map = new Ds\Map($data);
check($map->get('message') === $data['message'] && count($map) === 2, 'Ds Map');
$set = new Ds\Set([1, 2, 2]);
check(count($set) === 2 && $set->contains(2), 'Ds Set');
$redis = new Redis();
check(!$redis->isConnected(), 'Redis disconnected');
check($redis->setOption(Redis::OPT_PREFIX, 'demo:') && $redis->_prefix('key') === 'demo:key', 'Redis prefix');
check($redis->setOption(Redis::OPT_SERIALIZER, Redis::SERIALIZER_PHP), 'Redis serializer');
check($redis->_unserialize($redis->_serialize($data)) === $data, 'Redis round trip');
$bytes = str_repeat($data['message'], 1024);
check(brotli_uncompress(brotli_compress($bytes)) === $bytes, 'Brotli');
check(timezone_version_get() === '2026.6', 'timezonedb');
check((new DateTimeImmutable('@0'))->setTimezone(new DateTimeZone('Asia/Tokyo'))->format('H:i') === '09:00', 'timezone');
check(extension_loaded('pdo_sqlite') && extension_loaded('intl'), 'full runtime');
echo "PECL checks passed\n";
