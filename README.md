# php-wasm

[Wasmify](https://github.com/goccy/wasmify) project that compiles
[PHP 8.5.0](https://www.php.net/distributions/php-8.5.0.tar.xz) from C to
`wasm32-wasip1` and generates the [wasm2go](https://github.com/goccy/wasm2go)
bindings used by [go-php](https://github.com/syumai/go-php).

## Outputs

| File | Produced by | Contents |
| --- | --- | --- |
| `php-wasi.wasm` | `make wasm` | PHP Embed SAPI and the generated service bridge, optimized with Binaryen (5,062,899 bytes) |
| `proto/php.proto` | `make wasm` | Service definition generated from the embedding API |
| `build/internal/php.go` | `make generate` | Go service binding |
| `build/internal/internal/wasm2go/` | `make generate` | Translated interpreter, assembly and compressed initial memory image |
| `php.wasm`, `loader.mjs` | `make browser` | Separate Emscripten build for the browser |

The WASI reactor, service definition and browser files are checked in.
The generated Go packages are published in go-php.

## Committed inputs

| Path | Purpose |
| --- | --- |
| `source.sh`, `tools.sh` | Pin PHP, Wasmify v0.8.0 and the build tools |
| `wasmify.json`, `buf*.yaml` | Configure the build, service generation and Go backend |
| `binding.h`, `binding.cc`, `document.c` | Initialize PHP, run a document and capture output |
| `configure.sh`, `prepare.sh`, `Wasi.mk`, `compat/` | Adapt the PHP build and platform calls to WASI |
| `generator.sh`, `fallback.patch`, `pack.py`, `image.go.in` | Prepare wasm2go v0.9.1 and package the generated code |

## Building locally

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

### Build pipeline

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

### Build time and binary size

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

## Benchmarks

Run `make bench` to measure the bundled WASI reactor with Node.js. The
[benchmark](bench.mjs) compiles the module once, warms up each workload for
100 requests, then reports the median of ten batches of 100 requests.
Each request creates a fresh WASI instance, initializes PHP, executes the
document and checks its output. Times include the JavaScript bridge. See the [raw samples](benchmarks/node-arm64.txt).

| PHP workload | Time per request |
| --- | ---: |
| `<?= 42 ?>` | 3.544 ms |
| Sum integers from 0 to 9,999 in a loop | 3.506 ms |
| Recursive Fibonacci(18) | 3.660 ms |

Apple M2 Pro, macOS 27.3.1 arm64, Node.js 26.15.1. The
[go-php benchmarks](https://github.com/syumai/go-php#benchmarks) run the same
three documents after translation to Go. The two hosts use different timers
and instance initialization paths.

The generated Go loader now sizes its buffer from the embedded gzip trailer.
This lowered first-request Go heap allocations from 6.83 MB to 2.93 MB in
go-php. The WASI binary is unchanged.

## Browser build

The existing JS API uses the Emscripten build of PHP 8.5.13-dev from
[glassmonkey/php-playground](https://github.com/glassmonkey/php-playground/tree/ac012dee580d831af344d0c2288d9aeb80fab145).
Run `make browser` to refresh php.wasm and loader.mjs via build.py.
WASI and Go builds are independent of these files.

```js
import { run } from './php.mjs';
console.log((await run('Total <?= 6 * 7 ?>')).stdout);
```

## License

This product includes PHP software, freely available from https://www.php.net/.
See LICENSE.php, LICENSE.wasmify and LICENSE.playground.
