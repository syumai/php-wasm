.PHONY: all tools wasm generate go test browser
all: go test

tools:
	bash tools.sh

wasm: tools
	bash source.sh

# Regenerate Go from the checked-in WASI reactor and service definition.
generate: tools
	node wasi-test.mjs
	bash generator.sh
	rm -rf build/internal
	PATH="$(CURDIR)/.wasmify:$$PATH" WASM2GO_STEP_BUDGET=1 buf generate --timeout 0
	python3 pack.py

go: wasm
	$(MAKE) generate

test:
	python3 -m unittest test_distribution
	node wasi-test.mjs
	node --test test.mjs

browser:
	GOBIN="$(CURDIR)/.wasmify" go install github.com/goccy/wasmify/cmd/wasmify@v0.8.0
	python3 build.py

.PHONY: bench
bench:
	node bench.mjs

.PHONY: bench-compare
bench-compare:
	$(MAKE) -C ../go-php bench-compare

.PHONY: notices sources
notices:
	python3 distribution.py wasi
	python3 distribution.py browser

sources:
	python3 distribution.py sources

.PHONY: dist dist-go
dist:
	python3 distribution.py --bundle wasi
	python3 distribution.py --bundle browser

dist-go:
	python3 distribution.py --bundle wasm2go
