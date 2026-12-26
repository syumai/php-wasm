# php-wasm

[PHP 8.5.0 の公式ソース](https://www.php.net/distributions/php-8.5.0.tar.xz) から
[Wasmify v0.8.0](https://github.com/goccy/wasmify/tree/v0.8.0) で
WASI Preview 1 のリアクタをビルドし、[wasm2go v0.9.1](https://github.com/goccy/wasm2go/tree/v0.9.1)
で [go-php](https://github.com/syumai/go-php) 用の Go コードを生成します。
PHP をホストにインストールする必要はありません。

## 使い方

```sh
make test       # 同梱の WASI 版とブラウザ版を Node.js で検証
make go         # PHP の C ソース取得から Pure Go コード生成まで
```

ローカルで確認した環境は macOS arm64、Go 1.27.5、Node.js 26 です。
ビルドには Go 1.26.5 以降、Node.js 22 以降、Python 3、Bash、GNU Make、
curl、tar（xz 対応）、shasum、ネットワーク接続が必要です。
macOS では Command Line Tools を使います。
tools.sh が Wasmify、protoc-gen-wasmify-go、WASI SDK 31、buf を
.wasmify 以下に用意します。既存の buf があれば利用します。

| コマンド | 処理と成果物 |
| --- | --- |
| `make wasm` | PHP の C ソースから php-wasi.wasm と proto/ を生成し、WASI でテスト |
| `make generate` | 同梱の php-wasi.wasm と proto/ から build/internal/ に Go コードを生成 |
| `make go` | 上の 2 工程を順番に実行 |
| `make -C ../go-php sync test` | 生成物を隣の go-php に反映して cgo 無効でテスト |

## ビルドの仕組み

[goccy/perl-wasm](https://github.com/goccy/perl-wasm) と
[goccy/python-wasm](https://github.com/goccy/python-wasm) と同じく、
言語処理系のビルドと Go API を分離し、小さな埋め込み API からサービスを生成します。

1. source.sh が配布アーカイブの SHA-256 を照合し、.wasmify/source に展開します。
   configure.sh が PHP Embed SAPI をクロスコンパイル用に構成します。
2. prepare.sh と Wasi.mk は PHP が生成したオブジェクト一覧とファイルごとのフラグを使い、
   libtool を介さずコンパイラと ar を実行します。WASI 向けの変更には
   setjmp/longjmp、整列メモリ確保、random_get、未対応の POSIX 操作の処理が含まれます。
3. `wasmify build` と `wasmify generate-build` でコンパイルとアーカイブ作成を記録します。
   `wasmify parse-headers` と `wasmify gen-proto` が binding.h から
   proto/php.proto と C++ ブリッジを生成します。
4. `wasmify wasm-build` が PHP とブリッジを WASI SDK で再コンパイルしてリンクします。
   wasi-test.mjs が WASI 以外の import を拒否し、生成された w_0_0 を直接呼びます。
5. `buf generate` が protoc-gen-wasmify-go の runtime=wasm2go を使います。
   WASM2GO_PURE=1 で Go 実装を、WASM2GO_STEP_BUDGET=1 で中断処理を生成します。
   build/internal/php.go はサービス、build/internal/internal/wasm2go は実行コードと初期データです。

各インスタンスで 1 回だけリクエストを処理します。php-wasi.wasm は
CLI 用の _start を持たないため、wasi-test.mjs が呼び出し例になります。
document.c の応答はリトルエンディアンの 32 ビットのステータスと標準出力長、
続いて標準出力、診断メッセージの順です。Fiber、OPcache、動的拡張、
ネットワーク、子プロセスには対応しません。実験用の固定バージョンです。

## ブラウザ版

[glassmonkey/php-playground](https://github.com/glassmonkey/php-playground/tree/ac012dee580d831af344d0c2288d9aeb80fab145)
の Emscripten 版 PHP 8.5.13-dev は、既存の JS API 向けに残しています。
`make browser` は build.py でこの版の php.wasm と loader.mjs を更新します。
WASI と Go の生成経路ではこのファイルを読みません。

```js
import { run } from './php.mjs';
console.log((await run('合計 <?= 6 * 7 ?>')).stdout);
```

This product includes PHP software, freely available from https://www.php.net/.
See LICENSE.php, LICENSE.wasmify and LICENSE.playground.
