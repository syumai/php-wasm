#!/usr/bin/env bash
set -euo pipefail
root=$PWD
export PATH="$root/.wasmify:$PATH"
work=.wasmify/pecl-full
cp -R proto "$work/"
cp buf*.yaml image.go.in memfs.go.in "$work/"
cd "$work"
wasmify optimize --input linked.wasm --output php-wasi.wasm
node "$root/wasi-test.mjs" php-wasi.wasm
node "$root/pecl/test.mjs" php-wasi.wasm
rm -rf build/internal
WASM2GO_STEP_BUDGET=1 WASM2GO_IMPORT_PATH=github.com/syumai/go-php/internal/internal/wasm2go buf generate --timeout 0
python3 "$root/pack.py" --pecl
