.PHONY: all tools wasm generate go test browser
all: go test

.PHONY: fetch fetch-wasi
fetch:
	python3 fetch.py wasi browser

fetch-wasi:
	python3 fetch.py wasi

tools:
	bash tools.sh

wasm: tools
	bash source.sh

# Regenerate Go from the released WASI reactor and service definition.
generate: tools
	$(MAKE) translate

.PHONY: translate
translate: fetch-wasi
	node wasi-test.mjs
	bash generator.sh
	rm -rf build/internal
	PATH="$(CURDIR)/.wasmify:$$PATH" WASM2GO_STEP_BUDGET=1 \
		WASM2GO_IMPORT_PATH=github.com/syumai/go-php/internal/internal/wasm2go \
		buf generate --timeout 0
	python3 pack.py

go: wasm
	$(MAKE) generate

test: fetch
	python3 -m unittest test_distribution
	node wasi-test.mjs
	node --test test.mjs

browser:
	GOBIN="$(CURDIR)/.wasmify" go install github.com/goccy/wasmify/cmd/wasmify@v0.8.0
	python3 build.py

.PHONY: bench
bench: fetch-wasi
	node bench.mjs

.PHONY: bench-compare
bench-compare: fetch-wasi
	$(MAKE) -C ../go-php bench-compare

.PHONY: notices sources
notices:
	python3 distribution.py wasi
	python3 distribution.py browser

sources:
	python3 distribution.py sources

.PHONY: dist dist-go
dist: fetch
	python3 distribution.py --bundle wasi
	python3 distribution.py --bundle browser

dist-go:
	python3 distribution.py --bundle wasm2go

PHPWASM2GO ?= ../phpwasm2go
.PHONY: sync-runtime verify-runtime
sync-runtime verify-runtime:
	python3 runtime.py $(@:-runtime=) "$(PHPWASM2GO)"

.PHONY: release
release:
	python3 runtime.py release

.PHONY: core
core: tools
	bash source.sh core
	bash generator.sh
	bash core.sh

.PHONY: pecl pecl-translate
pecl: wasm
	$(MAKE) pecl-translate

pecl-translate:
	python3 pecl/build.py
	bash generator.sh
	bash pecl/translate.sh
