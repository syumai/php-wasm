.PHONY: wasm test
wasm:
	GOBIN=$(CURDIR)/.wasmify go install github.com/goccy/wasmify/cmd/wasmify@v0.8.0
	python3 build.py

test:
	node --test test.mjs
