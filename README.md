# php-wasm

[Wasmify](https://github.com/goccy/wasmify) project that compiles
[PHP 8.6.1](https://www.php.net/distributions/php-8.6.1.tar.xz) from C to
`wasm32-wasip1` and generates the [wasm2go](https://github.com/goccy/wasm2go)
bindings used by [go-php](https://github.com/syumai/go-php).

The build follows [perl-wasm](https://github.com/goccy/perl-wasm),
[python-wasm](https://github.com/goccy/python-wasm) and
[spidermonkey-wasm](https://github.com/goccy/spidermonkey-wasm).
[go-perl](https://github.com/goccy/go-perl) inspired the Go API and CLI
in go-php. This repository also ships a separate [browser build](#browser-build)
based on [PHP Playground](https://github.com/glassmonkey/php-playground).

See [stateful PHP evaluation](#stateful-php-evaluation) for the WASI API and
[License](#license) for the terms that travel with each artifact.

## Outputs

| File | Produced by | Contents |
| --- | --- | --- |
| `php-wasi.wasm` | `make wasm` | PHP Embed SAPI and the generated service bridge, optimized with Binaryen (45,500,358 bytes) |
| `proto/php.proto` | `make wasm` | Service definition generated from the embedding API |
| `build/internal/php.go` | `make generate` | Go service binding |
| `build/internal/internal/wasm2go/` | `make generate` | Translated interpreter, assembly and compressed initial memory image |
| `php.wasm`, `loader.mjs` | `make browser` | Separate Emscripten build for the browser |

The repository contains the build recipe and service definition. Run
`make fetch` to restore missing files from the [browser release](https://github.com/syumai/php-wasm/releases/tag/php-8.6.1-1) or [WASI release](https://github.com/syumai/php-wasm/releases/tag/php-8.6.1-2).
The downloader checks both the archives and their payloads against
[release.sha256](release.sha256). It preserves existing local builds.
Run `make test` for both targets or `make fetch-wasi` for WASI alone.

[phpwasm2go](https://github.com/syumai/phpwasm2go) publishes the translated
runtime. [go-php](https://github.com/syumai/go-php) provides the API and
CLI and imports the runtime through Go Modules.

## Distribution archives

```sh
make dist              # Package the released WASI and browser builds
make generate          # Translate the released WASI reactor to Go
make dist-go           # Package the generated Go files
```

| Archive under `build/` | Payload | License guide |
| --- | --- | --- |
| `php-wasi.tar.gz` | `php-wasi.wasm` and `wasi.mjs` | [WASI](distribution/wasi/LICENSE) |
| `php-browser.tar.gz` | `php.wasm`, `loader.mjs` and `php.mjs` | [Browser](distribution/browser/LICENSE) |
| `php-wasm2go.tar.gz` | `internal/` with Go bindings, interpreter, assembly and initial memory | [Go translation](distribution/wasm2go/LICENSE) |

Each archive contains a root `LICENSE` explaining its contents, the original
MIT text in `LICENSE.MIT`, the applicable third-party texts and notices,
and a SHA-256 manifest. Extract each archive into its own empty directory.
For example, verify the WASI files there with `shasum -a 256 -c php-wasi.sha256`.
The same manifest is available beside the archive for independent comparison.
See [source delivery](DISTRIBUTION.md) before redistribution.

## Committed inputs

| Path | Purpose |
| --- | --- |
| `source.sh`, `tools.sh` | Pin PHP, Wasmify v0.8.0 and the build tools |
| `wasmify.json`, `buf*.yaml` | Configure the build, service generation and Go backend |
| `binding.h`, `binding.cc`, `document.c` | Manage PHP requests, evaluate snippets and capture output |
| `configure.sh`, `prepare.sh`, `Wasi.mk`, `patch_*.py`, `compat/` | Adapt the PHP build and platform calls to WASI |
| `generator.sh`, `fallback.patch`, `pack.py`, `image.go.in`, `memfs.go.in` | Prepare wasm2go v0.9.1 and package the generated code |

## Building locally

```sh
make test       # Run the WASI and browser builds under Node.js
make go         # Build PHP from source and generate Go packages
```

Tested on macOS arm64 with Go 1.27.5 and Node.js 26. The build uses Go, Node.js 22+,
Python 3, Bash, GNU Make, CMake, Perl, unzip, patch, curl, tar with xz support, shasum, pkg-config and network access.
On macOS, install the Command Line Tools. The build scripts install Wasmify,
protoc-gen-wasmify-go, WASI SDK 31 and buf under .wasmify. They reuse buf if available.

| Command | Output |
| --- | --- |
| `make wasm` | Build php-wasi.wasm and proto/ from source and run the WASI smoke test |
| `make generate` | Generate build/internal/ from the released reactor and service definitions |
| `make go` | Run both steps in order |
| `make -C ../go-php sync test` | Copy the service bridge into go-php and test against its pinned runtime |

### Updating the runtime

For a published translation, use the [versioned releases](https://github.com/syumai/php-wasm/releases).
[release.yml](.github/workflows/release.yml) generates the Go translation from
the pinned WASI reactor and publishes the following files on version tags.

| Asset | Consumer |
| --- | --- |
| `php_wasm2go.tar.gz` | Generated files for the root of phpwasm2go |
| `php_wasm2go.sha256` | Checksums for all files in that archive |
| `php_wasm2go.go` | Service bridge for `go-php/internal/php.go` |
| `php_wasm2go.sigstore.json` | GitHub build provenance for the three assets above |

In phpwasm2go, use `make bundle PHP_WASM_VERSION=<tag>` and `make build`.
The archive and checksum manifest have a shared attestation. This covers
the translation step. The original WASI reactor is a separate, pinned input.

For local development, run `make sync-runtime verify-runtime` after
generation to update and check a sibling phpwasm2go checkout. Set `PHPWASM2GO` to use another path.
The runtime manifest covers generated code, the input digest, the license
guide and the combined notices. See the [go-php maintenance guide](https://github.com/syumai/go-php/blob/main/docs/development.md)
for testing the bridge and runtime together before publication.

### Build pipeline

A small embedding interface defines the service. The public Go API lives in go-php.

1. source.sh verifies the archive's SHA-256 digest and extracts it into .wasmify/source.
   configure.sh enables the CLI required by PHP 8.6's Embed configuration.
   Wasi.mk omits the CLI objects from the reactor.
2. prepare.sh and Wasi.mk use PHP's object list and per-file flags to run the compiler
   and archiver directly. WASI adaptations include setjmp/longjmp, aligned allocation,
   random_get and explicit handling of unavailable POSIX calls.
   PHP 8.6 normally compiles partial function applications through the
   OPcache sources. `patch_partial.py` includes their request-local paths in
   Zend so `str_repeat(?, 2)` works without shared memory or OPcache.
3. `wasmify build` and `wasmify generate-build` record compilation and archiving.
   `wasmify parse-headers` and `wasmify gen-proto` generate proto/php.proto and
   the C++ bridge from binding.h.
4. `wasmify wasm-build --optimize` recompiles PHP and the bridge with WASI SDK,
   links the reactor and runs Binaryen. wasi-test.mjs rejects non-WASI imports
   and exercises the three generated service exports.
5. `buf generate` runs protoc-gen-wasmify-go with runtime=wasm2go.
   WASM2GO_STEP_BUDGET=1 enables interruption. build/internal/php.go contains
   the service binding. build/internal/internal/wasm2go contains code and initial data.
   The generator uses a temporary import path with a hyphen to keep Go
   forwarding functions between assembly and pure Go packages. The packer
   rewrites the imports and linker references to `github.com/syumai/phpwasm2go`.

## Stateful PHP evaluation

The WASI reactor follows the handle lifecycle in
[perl-wasm](https://github.com/goccy/perl-wasm/blob/a8a77be9f72c/perl.cc#L2304)
and [python-wasm](https://github.com/goccy/python-wasm/blob/f6b10c6adc09/py.cc#L1020).
One instance supports one active PHP request. Evaluate snippets sequentially
without PHP opening tags. A cell shares top-level variables, functions, classes
and objects with later cells. Earlier source is never replayed.

Run this example from the repository root with Node.js.

```js
import { createReactor } from './wasi.mjs';

const php = createReactor();
const h = php.init();
if (!h) throw new Error('PHP startup failed');
console.log(php.eval(h, '$x = 41; function inc($n) { return $n + 1; } echo inc($x);'));
// { status: 0, stdout: '42', stderr: '' }
console.log(php.eval(h, 'echo json_encode([isset($x), function_exists("inc")]);'));
// { status: 0, stdout: '[true,true]', stderr: '' }
console.log(php.close(h)); // Includes output from PHP shutdown functions.
```

For independent documents with opening tags, the JavaScript helper
`run(source)` creates a fresh instance and uses the same lifecycle. The
browser build has a separate API.

### WASI service migration

**Breaking change for raw Wasm consumers.** The old php_run RPC has been
removed. Update the module and [service definitions](proto/php.proto)
together. In particular, w_0_0 now closes a handle. Initialize WASI and call
wasm_init once per instance. There is no CLI _start export.

| Method | Export | Request fields | Result field 1 |
| --- | --- | --- | --- |
| php_new | w_0_2 | optional string uploads (field 1) | uint64 handle, zero on failure or if already active |
| php_eval | w_0_1 | 1 = uint64 handle, 2 = string source | output frame |
| php_close | w_0_0 | 1 = uint64 handle | output frame |

For WASI uploads, append a comma after each standard base64 body, including
empty files. An absent field means no uploads. The host can send up to 20
bodies. At startup PHP generates temporary names, writes the bytes and
registers successful files with the SAPI. The adapter reads paths or integer
upload errors from `$__gphp_paths` in order and unsets it before application
code. Changing that array cannot register a path. PHP removes unmoved files
at request shutdown. WASI lacks chmod, so rename preserves private permissions.

Build this ABI from source with `make go` before `make sync-runtime`.
The older prebuilt reactor ignores field 1.

Treat the result string as binary before decoding. The frame starts with
two little-endian uint32 values (status and stdout byte length), followed by
stdout and the remaining diagnostic bytes. The [Node adapter](wasi.mjs)
copies the reply, frees both Wasmify buffers and decodes text as UTF-8.
Source must be NUL-free. Each evaluation resets captured output and ends PHP
output buffers opened by that cell. A caught exception behaves normally.

| Status | Meaning | Next step |
| --- | --- | --- |
| 0 | Success | Continue after eval, or start a new request after close |
| 1 | Invalid or stale handle | Check the handle and instance |
| 2 | Syntax error | Correct the code and continue |
| 3 | Combined output exceeded 8 MiB | Discard the instance |
| 4 | Uncaught exception or fatal error | Discard the instance |
| 256–511 | exit(n), including exit(0) | Read the low eight bits and discard the instance |

Close a live handle when finished. An explicit exit runs shutdown functions
before returning. A fatal bailout, overflow or Wasm trap can leave partial
state. Drop the instance and its host resources without calling PHP again.
Use separate instances for independent users. The WASI variable GPHP_CLI=1
selects the CLI SAPI name and standard streams for file-based applications.

### Resuming from linear memory

The [restore test](wasi-test.mjs) copies the complete memory of an idle
session after eval has returned and the transport buffers have been freed.
It initializes a new instance of the **same binary**, grows memory to the
saved page count and restores the bytes. The original handle works without
calling php_new again. The test resumes a function, a mutable object and a
12 MiB string, then verifies that both copies evolve independently.

This result is specific to the tested build and memory-only state. It has
one mutable i32 global (the stack pointer), which starts at the same value
in a fresh instance at this call boundary. A memory copy excludes Wasm
globals, tables, the execution stack, open file descriptors, stream offsets,
host callbacks and other WASI resources. Recreate compatible host state or
reject sessions that depend on those resources. Never resume mid-call or
across different builds. Snapshots contain raw request data and must be
kept private and trusted.

The WASI build includes ext/filter for request validation. PHP temporary files
in a writable guest directory use exclusive creation with PHP's random prefix.
The WASI build includes filter, mbstring (without mbregex), sessions, Phar,
zlib, DOM, SimpleXML, XML, XMLReader, XMLWriter, BCMath and GD. GD includes
PNG and FreeType support. The build scripts fetch and verify libxml2 2.15.4, zlib 1.4
and libpng 1.6.59 and compile them with the WASI SDK. DNS record constants
are available for offline processing. DNS lookups are unavailable.

PHP's fileinfo extension includes its bundled libmagic database. The
[iconv build](libiconv.sh) links GNU libiconv 1.19, including support for
`//IGNORE` and `//TRANSLIT`. The [ZIP build](libzip.sh) links libzip 1.12.1
with zlib and OpenSSL. It supports `ZipArchive` and the `zip://` stream
wrapper. WASI cannot copy file permissions with fchmod when replacing an
archive. The browser build has its own extension set.

[intl-gmp.sh](intl-gmp.sh) builds GNU MP 6.3.0 and ICU4C 76.1 for
PHP's gmp and intl extensions. The WASI reactor includes the complete
little-endian ICU data archive. Each reactor uses a single thread and its
own ICU state. The generated Go loader decompresses the initial memory
image in parallel on first use.

[font-password.sh](font-password.sh) verifies and builds FreeType 2.15.0
and the Argon2 reference implementation (20190702) for WASI.
GD can measure and draw text with imageftbbox() and imagettftext().
Supply a font file in the guest filesystem and pass its guest path to GD.
The runtime does not bundle fonts.

PHP's password API supports PASSWORD_ARGON2I and PASSWORD_ARGON2ID.
The single-threaded WASI build processes lanes sequentially, preserving
the requested parallelism parameter in the encoded hash.

The WASI build includes SQLite3 and PDO SQLite backed by the same SQLite
3.55.0 library, plus the PHP OpenSSL
extension linked against OpenSSL 3.5.10. [extensions.sh](extensions.sh)
checks both source archives and builds static libraries with the WASI SDK.
SQLite uses a single thread, in-memory temporary storage and no WAL or
loadable extensions. Use `new PDO('sqlite::memory:')` for an isolated DB.
The build does not include a MySQL driver.

OpenSSL uses WASI random_get for entropy. The WASI port omits socket
transports and provides a built-in request configuration for key generation
when no configuration is specified. The [OpenSSL license](distribution/licenses/LICENSE.openssl)
applies to the modified OpenSSL library. SQLite is in the public domain.
These extensions are specific to the WASI target.

An HTTP host can call `gphp_request_body($bytes)` once before executing the
application to populate `php://input`. This helper returns false if the stream
already exists. Standard PHP streams borrow the WASI descriptors so closing
a wrapper leaves the original descriptor available to the host.

The WASI implementation of getrusage exposes the emulated user and system
time fields only. Use host measurements for CPU profiling.

This experimental build omits fibers, OPcache, dynamic extensions,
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
  source bytes. On arm64 with Go 1.27 or newer, three frequently used
  chunks (p3, p15, p25) use the Go implementation for faster WordPress
  execution. amd64 and older arm64 compilers retain the assembly paths.
  Other architectures use Go throughout. Six chains of blank imports allow parallel compilation while
  preserving linkname calls. Use `go build -p 2` to limit compiler concurrency.
- Following [go-python's standard library loader](https://github.com/goccy/go-python/blob/main/fs/stdlib.go),
  the package embeds a compressed initial memory image. It decompresses once per
  process and copies the image into each instance.
- The generated Go runtime recycles a cleared indirect function table on
  release. Modules initialize every entry and own independent linear memory.
  The generated filesystem helpers accept owned file buffers and index the
  metadata of read-only trees. These packaging changes leave the WASI binary
  and browser builds unchanged.
- Generating code for two architectures can take several minutes and several GiB
  of memory. Users of go-php can skip generation.

## Benchmarks

All three hosts run the **same PHP 8.6.1 documents**. The tables show median
wall time over ten samples on an Apple M2 Pro (macOS 27.3.1 arm64, Go 1.27.5,
Node.js 26.15.1). Each run checks its output. See the [benchmark suite](https://github.com/syumai/go-php/tree/main/bench)
and [raw benchstat samples](https://github.com/syumai/go-php/tree/main/bench/results).

### Embedded requests

Each worker loads the source and runs one warm-up request before timing.
Each timed request gets a fresh interpreter. Native PHP uses the Embed SAPI,
go-php reuses the initial image, and Node.js reuses the compiled WASI module.

| Workload | Native PHP | go-php | php-wasm (Node.js) |
| --- | ---: | ---: | ---: |
| `<?= 42 ?>` | 1.448 ms | 1.269 ms | 4.153 ms |
| Loop, 200,000 iterations | 2.172 ms | 4.090 ms | 6.678 ms |
| Recursive Fibonacci(28) | 13.530 ms | 40.712 ms | 43.351 ms |
| Parsedown 1.8.0, 100 sections | 4.133 ms | 5.951 ms | 10.747 ms |
| Composer Semver 3.4.4, 200 versions | 3.973 ms | 6.382 ms | 11.091 ms |
| WordPress 6.9.1, boot and render one post | 107.958 ms | 203.798 ms | 176.248 ms |

### Command-line execution

Each sample launches a process, pipes the source to stdin and waits for exit.
The native command is `php -n`. The WASI column includes Node.js startup and
WebAssembly compilation.

| Workload | Native PHP | go-php | php-wasm (Node.js) |
| --- | ---: | ---: | ---: |
| `<?= 42 ?>` | 5.641 ms | 15.483 ms | 78.087 ms |
| Loop, 200,000 iterations | 6.470 ms | 18.331 ms | 84.221 ms |
| Recursive Fibonacci(28) | 17.777 ms | 55.345 ms | 144.025 ms |
| Parsedown 1.8.0, 100 sections | 8.769 ms | 20.743 ms | 147.857 ms |
| Composer Semver 3.4.4, 200 versions | 9.170 ms | 22.055 ms | 152.041 ms |
| WordPress 6.9.1, boot and render one post | 179.699 ms | 285.527 ms | 412.102 ms |

The WordPress case loads wp-settings.php, creates a WP_Post and applies
the_content filters to 20 paragraphs. It excludes SQL and HTTP. The common
fixture packs the PHP files into a 13.06 MB document to run on all three
hosts. In a separate [native CLI control](https://github.com/syumai/go-php/tree/main/bench/native/files.py), loading the
files directly from disk took **101.743 ms** for the same rendered output.

Run `make bench-compare` with sibling go-php and php-wasm checkouts to
build native PHP from the pinned source and repeat both comparisons.

For a shorter WASI-only check, `make bench` runs [three small documents](bench.mjs)
with 100 warm-up calls and ten batches of 100 requests per case. See the
[WASI samples](benchmarks/node-arm64.txt). These use smaller loop
and recursion counts than the cross-runtime suite.

The Go loader sizes its initial buffer from the embedded gzip trailer.

## Browser build

The browser JS API tracks the separate Emscripten development build of PHP 8.6.2-dev from
[glassmonkey/php-playground](https://github.com/glassmonkey/php-playground/tree/ac012dee580d831af344d0c2288d9aeb80fab145).
Run `make browser` to refresh php.wasm and loader.mjs via build.py.
WASI and Go builds are independent of these files.

```js
import { run } from './php.mjs';
console.log((await run('Total <?= 6 * 7 ?>')).stdout);
```

<a id="distribution-and-licenses"></a>

## License

- **Original php-wasm code** is licensed under [MIT](LICENSE). This covers
  the build scripts, embedding code and tests written for this project.
- **The WASI reactor and its Go translation** contain PHP 8.6.1 and Zend
  under the [BSD 3-Clause terms](distribution/licenses/LICENSE.php). See [PHP notices](distribution/licenses/NOTICE.php.txt)
  and the [runtime inventory](distribution/licenses/NOTICE.runtime.txt) for bundled components.
  The build includes [GNU MP](distribution/licenses/LICENSE.gmp) under LGPLv3 or later,
  [libmbfl](distribution/licenses/LICENSE.libmbfl) and [libbcmath](distribution/licenses/LICENSE.libbcmath).
- **The browser build** uses an Emscripten module identifying itself as
  PHP 8.6.2-dev. See the [Playground license](distribution/licenses/LICENSE.playground) and
  [browser notices](browser-notices/NOTICE.txt). Its build inputs and
  library versions differ from the WASI target.

### Using php-wasm in your own project

- **Sharing sources.** Retain the applicable copyright notices,
  permissions and disclaimers. The compiled modules are release assets.
- **Shipping Wasm or generated Go.** Use the matching [distribution archive](#distribution-archives).
  Preserve its license files and notices. Provide the corresponding sources
  and materials needed to rebuild with modified libraries. For WASI, use
  `make sources` after a clean build. For the browser, verify the exact PHP
  revision and obtain the corresponding sources separately from Playground.
- **Shipping a Go application.** Follow the [go-php distribution guide](https://github.com/syumai/go-php/blob/main/DISTRIBUTION.md)
  for the host, dependencies and application. Running PHP code leaves the
  script's license unchanged.

For plain text reports, `make notices` writes `build/wasi-notices.txt` and
`build/browser-notices.txt`. Follow the [distribution checklist](DISTRIBUTION.md)
for source delivery and relinking. The license texts govern. This summary
is not legal advice.

This product includes PHP software, freely available from https://www.php.net/.
See [the component texts](distribution/licenses) for third-party notices.

Portions of this software are copyright © 2026 The FreeType Project
(https://freetype.org). All rights reserved. This software is based in
part on the work of the FreeType Team. See the [FreeType license](distribution/licenses/LICENSE.freetype)
and the [Argon2 license](distribution/licenses/LICENSE.argon2).

## Reproducing the legacy PHP core

`make core` builds PHP with `--disable-all` in the separate
`.wasmify/core` workspace. It skips the optional library builds and
checks the list of remaining modules before translation. PHP and its
required modules (including PCRE, hash, JSON and date) still originate
in C. The packer retains the Go implementation of every translated chunk.
This target does not change the default release artifacts.

Use a separate checkout of the [core branch](https://github.com/syumai/phpwasm2go/tree/core)
as the destination. The full and core modules have the same import path.

```sh
make core
python3 runtime.py sync ../phpwasm2go-core --core
python3 runtime.py verify ../phpwasm2go-core --core
```

This recipe reproduces the core used by earlier gphp versions.
Current gphp builds use the full interpreter by default and no longer
provide the `-purego` compatibility functions.

## Native extension SDK

[The PECL build](pecl) links the unmodified C sources of igbinary,
msgpack, ds, redis, brotli and timezonedb into the full WASI reactor.
Run `make pecl` to generate and test the separate translation.
The SDK registers only selected guest modules and publishes native
SDK functions, constants and static methods through Zend. Select
modules with `gphp run -ext pecl:ds -m` or combine several `-ext` flags.
Redis support covers local client operations only.
