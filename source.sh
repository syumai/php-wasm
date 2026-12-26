#!/usr/bin/env bash
set -euo pipefail
export root=$PWD
export SOURCE_DATE_EPOCH=1763596800
export WASI_SDK_PATH="$root/.wasmify/wasi-sdk"
export PATH="$root/.wasmify:$WASI_SDK_PATH/bin:$PATH"
export WASMIFY_NON_INTERACTIVE=1 WASMIFY_NO_POSIX_COMPAT=1 WASMIFY_NO_EMSCRIPTEN_DEFINE=1

archive=.wasmify/php-8.5.0.tar.xz
if [ ! -f "$archive" ]; then
    curl -fSL --retry 3 https://www.php.net/distributions/php-8.5.0.tar.xz -o "$archive.tmp"
    mv "$archive.tmp" "$archive"
fi
echo "39cb6e4acd679b574d3d3276f148213e935fc25f90403eb84fb1b836a806ef1e  $archive" | shasum -a 256 -c -
# Wasmify writes phase timestamps, CI scaffolding and generated bridge files.
# Keep these in a disposable workspace.
work="$root/.wasmify/source"
rm -rf "$work"
mkdir -p "$work/php-src"
tar -xf "$archive" -C "$work/php-src" --strip-components=1
cp -R binding.h binding.cc document.c compat Wasi.mk wasmify.json buf*.yaml "$work/"
cd "$work"
bash "$root/configure.sh"
bash "$root/prepare.sh"
wasmify build --non-interactive
wasmify generate-build
wasmify parse-headers --header binding.h --clang "$WASI_SDK_PATH/bin/clang++"
wasmify gen-proto
wasmify wasm-build --optimize --non-interactive
node "$root/wasi-test.mjs" .wasmify/wasm-build/output/php.wasm
cp -R proto "$root/"
cp .wasmify/wasm-build/output/php.wasm "$root/php-wasi.wasm"
