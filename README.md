# php-wasm

PHP 8.5.13-dev をブラウザまたは Node.js で実行する実験用パッケージ。
ビルド済みの php.wasm と Emscripten ローダーを同梱しています。

```js
import { run } from './php.mjs';
const result = await run('合計 <?= array_sum([10, 20, 12]) ?>');
console.log(result.stdout); // 合計 42
```

ブラウザでは各ファイルを同じディレクトリから HTTP 配信します。
Node.js 22 以降では第 2 引数に Wasm のバイト列を渡します。

```sh
node --input-type=module <<'JS'
import { readFileSync } from 'node:fs';
import { run } from './php.mjs';
console.log(await run('<?php echo PHP_VERSION;', readFileSync('php.wasm')));
JS
make test
```

毎回新しいインスタンスを使い、status、stdout、stderr を返します。
status は SAPI の実行結果です。コードには PHP 開始タグを含めてください。
実行中は同期的に処理するため、長時間の処理には停止可能な Worker を使ってください。
信頼できないコードの隔離用途は未検証です。

## ビルド

Go 1.26.5 以降、Python 3、make、ネットワーク接続を使います。

```sh
make wasm
make test
```

[PHP Playground の固定リビジョン](https://github.com/glassmonkey/php-playground/tree/ac012dee580d831af344d0c2288d9aeb80fab145)
から PHP 8.5 の Emscripten ビルドと対応する JS を SHA-256 で照合して取得します。
loader.mjs は同プロジェクトの src/wasm-assets/php-8.5.js のコピーです。
build.py がメモリを初期 64 MiB、最大 256 MiB に変更し、
[Wasmify v0.8.0](https://github.com/goccy/wasmify/tree/v0.8.0) の
`wasmify optimize` で最適化します。PHP 本体の C ソースからのコンパイルは
[上流の Dockerfile](https://github.com/glassmonkey/php-playground/blob/ac012dee580d831af344d0c2288d9aeb80fab145/src/wasm/Dockerfile) が担当します。

[goccy/perl-wasm](https://github.com/goccy/perl-wasm) と
[goccy/python-wasm](https://github.com/goccy/python-wasm) を参考に、
ビルドと [Go ランタイム](https://github.com/syumai/go-php) を分離しました。
このモジュールは Emscripten の import を必要とします。WASI 単体では動きません。
更新時は JS の wasmImports と assignWasmExports を Go 側と照合し、両方をテストしてください。

PHP includes software from the PHP project, freely available from https://www.php.net/.
See LICENSE.php and LICENSE.playground. Private experimental build.
