# php-wasm

Build a PHP 8.5.0 WASI Preview 1 reactor from the [official C sources](https://www.php.net/distributions/php-8.5.0.tar.xz)
with [Wasmify v0.8.0](https://github.com/goccy/wasmify/tree/v0.8.0).
[wasm2go v0.9.1](https://github.com/goccy/wasm2go/tree/v0.9.1) turns that reactor into
the interpreter used by [go-php](https://github.com/syumai/go-php).
No local PHP installation is required.

## Quick start

```sh
make test       # Run the bundled WASI and browser builds under Node.js
make go         # Build PHP from source and generate Go packages
```

Tested on macOS arm64 with Go 1.27.5 and Node.js 26. The build uses Go, Node.js 22+,
Python 3, Bash, GNU Make, patch, curl, tar with xz support, shasum and network access.
On macOS, install the Command Line Tools. The build scripts install Wasmify,
protoc-gen-wasmify-go, WASI SDK 31 and buf under .wasmify. They reuse buf if available.

| Command | Output |
| --- | --- |
| `make wasm` | Build php-wasi.wasm and proto/ from source and run the WASI smoke test |
| `make generate` | Generate build/internal/ from the checked-in reactor and service definitions |
| `make go` | Run both steps in order |
| `make -C ../go-php sync test` | Copy generated packages into a sibling go-php checkout and test with cgo disabled |

## Build pipeline

Following [perl-wasm](https://github.com/goccy/perl-wasm) and
[python-wasm](https://github.com/goccy/python-wasm), this repository keeps interpreter
builds separate from the public Go API. A small embedding interface defines the service.

1. source.sh verifies the archive's SHA-256 digest and extracts it into .wasmify/source.
   configure.sh configures the PHP Embed SAPI for cross-compilation.
2. prepare.sh and Wasi.mk use PHP's object list and per-file flags to run the compiler
   and archiver directly. WASI adaptations include setjmp/longjmp, aligned allocation,
   random_get and explicit handling of unavailable POSIX calls.
3. `wasmify build` and `wasmify generate-build` record compilation and archiving.
   `wasmify parse-headers` and `wasmify gen-proto` generate proto/php.proto and
   the C++ bridge from binding.h.
4. `wasmify wasm-build --optimize` recompiles PHP and the bridge with WASI SDK,
   links the reactor and runs Binaryen. wasi-test.mjs rejects non-WASI imports
   and calls the generated w_0_0 export directly.
5. `buf generate` runs protoc-gen-wasmify-go with runtime=wasm2go.
   WASM2GO_STEP_BUDGET=1 enables interruption. build/internal/php.go contains
   the service binding. build/internal/internal/wasm2go contains code and initial data.

Use each instance for one request. The reactor has no CLI _start export.
See wasi-test.mjs for a complete example. The response from document.c contains
two little-endian 32-bit words (status and stdout length), followed by stdout and
diagnostics. This experimental build omits fibers, OPcache, dynamic extensions,
networking and subprocesses.

## Build time and binary size

- Like [python-wasm](https://github.com/goccy/python-wasm/blob/main/Makefile),
  the build optimizes the Wasm module before translation.
- [wasm2go's assembly backend](https://github.com/goccy/wasm2go/blob/v0.9.1/docs/large-modules.md)
  precompiles large functions for amd64 and arm64. For jump-table patterns emitted
  by Go 1.27.5 that the backend cannot translate, generator.sh applies fallback.patch
  to a temporary copy of wasm2go. Those functions retain their Go implementations.
  The shared module cache remains unchanged.
- pack.py keeps assembly for chunks containing Go functions of at least 100,000
  source bytes, reducing wrapper overhead for small functions. Other architectures
  use Go throughout. Six chains of blank imports allow parallel compilation while
  preserving linkname calls. Use `go build -p 2` to limit compiler concurrency.
- Following [go-python's standard library loader](https://github.com/goccy/go-python/blob/main/fs/stdlib.go),
  the package embeds a compressed initial memory image. It decompresses once per
  process and copies the image into each instance.
- Generating code for two architectures can take several minutes and several GiB
  of memory. Users of go-php can skip generation.

## Browser build

The existing JS API uses the Emscripten build of PHP 8.5.13-dev from
[glassmonkey/php-playground](https://github.com/glassmonkey/php-playground/tree/ac012dee580d831af344d0c2288d9aeb80fab145).
Run `make browser` to refresh php.wasm and loader.mjs via build.py.
WASI and Go builds are independent of these files.

```js
import { run } from './php.mjs';
console.log((await run('Total <?= 6 * 7 ?>')).stdout);
```

This product includes PHP software, freely available from https://www.php.net/.
See LICENSE.php, LICENSE.wasmify and LICENSE.playground.
