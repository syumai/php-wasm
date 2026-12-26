#!/usr/bin/env bash
set -eu
export GOBIN="$PWD/.wasmify"
mkdir -p "$GOBIN"
export PATH="$GOBIN:$PATH"
go install github.com/goccy/wasmify/cmd/wasmify@v0.8.0
go install github.com/goccy/wasmify/protoc-plugins/protoc-gen-wasmify-go@v0.8.0
if ! command -v buf >/dev/null; then
    curl -fsSL "https://github.com/bufbuild/buf/releases/download/v1.76.0/buf-$(uname -s)-$(uname -m)" -o "$GOBIN/buf"
    chmod +x "$GOBIN/buf"
fi
sdk="$GOBIN/wasi-sdk"
if [ ! -x "$sdk/bin/clang" ]; then
    wasmify install-sdk --path "$sdk"
fi
# wasi-sdk 31 for Apple Silicon links libedit via an absolute CI path.
if [ "$(uname -s)" = Darwin ]; then
    lib="$sdk/lib/libLLVM.dylib"
    old=$(otool -L "$lib" | awk '/\/Users\/.*libedit/{print $1}')
    if [ -n "$old" ]; then
        install_name_tool -change "$old" @loader_path/libedit.0.dylib "$lib"
        codesign -fs - "$lib"
    fi
fi
"$sdk/bin/clang" -dumpmachine
ln -sf llvm-ar "$sdk/bin/ar"
