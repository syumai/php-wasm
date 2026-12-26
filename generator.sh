#!/usr/bin/env bash
set -eu
# The Go 1.27 compiler can schedule instructions inside a jump-table
# sequence. Request wasm2go's existing per-function Go fallback when its
# assembly matcher can't represent one. Never patch the shared module cache.
out=$PWD/.wasmify
cache=$(go env GOMODCACHE)/github.com/goccy
wasmify="$cache/wasmify@v0.8.0"
src="$cache/wasm2go@v0.9.1"
go mod download github.com/goccy/wasm2go@v0.9.1
work=$(mktemp -d "$out/generator.XXXXXX")
trap 'rm -rf "$work"' EXIT
cp -R "$src" "$work/wasm2go"
cp "$wasmify/go.mod" "$wasmify/go.sum" "$work/"
chmod -R u+w "$work"
patch -s -d "$work/wasm2go" -p1 < fallback.patch
go mod edit -replace="github.com/goccy/wasm2go=$work/wasm2go" "$work/go.mod"
go build -C "$wasmify" -modfile="$work/go.mod" -o "$out/protoc-gen-wasmify-go" ./protoc-plugins/protoc-gen-wasmify-go
