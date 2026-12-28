#!/usr/bin/env bash
set -euo pipefail
root=$PWD
export PATH="$root/.wasmify:$PATH"
cd .wasmify/core
extensions=$(sed -nE 's/^[[:space:]]*phpext_(.*)_ptr,.*$/\1/p' php-src/main/internal_functions.c | LC_ALL=C sort | paste -sd ' ' -)
test "$extensions" = 'date hash json lexbor pcre random reflection spl standard uri' || {
    echo "Unexpected core extension set: $extensions" >&2
    exit 1
}
cp "$root/"{memfs,image}.go.in .
rm -rf build/internal
WASM2GO_STEP_BUDGET=1 WASM2GO_IMPORT_PATH=github.com/syumai/go-php/internal/internal/wasm2go buf generate --timeout 0
python3 "$root/pack.py" --core
