# Native extension SDK build

This profile adds six PECL releases to the regular PHP 8.6.1 WASI
reactor. The default PHP module set stays available. All six use the
actual Zend module table, INI registration and request lifecycle.
The builder selects each guest extension separately at startup.
The [registration bridge](sdk.h) also registers the names, versions,
functions, integer constants and static methods of native SDK v3 modules.
PHP owns the Zend entries. The native implementation runs with host
privileges. The `gphp.invoke` import receives a wasm32 frame offset.
Its seven 32-bit fields are the function name pointer and length,
argument count, argument pointer, return zval pointer, scratch pointer
and capacity. The host borrows this memory only during the import.
The guest checks its ABI at compile time and owns allocation and cleanup.

`GPHP_BUILTINS` and `GPHP_SDK_MODULES` carry registration data inside
WASI. go-php replaces inherited values with data from its configuration.
Run `gphp ext list` to distinguish guest modules from native packages.

| Package | Release | Configuration |
| --- | --- | --- |
| igbinary | 3.2.17RC1 | PHP 7+ implementation, session support |
| msgpack | 3.0.1 | PHP serialization and session support |
| ds | 2.0.0 | Collections including Ds Map and Set |
| redis | 6.4.0 | Offline operations, JSON and PHP serializers |
| brotli | 0.21.1 | Bundled Brotli with dictionary support |
| timezonedb | 2026.6 | Bundled IANA timezone data |

## Build

Run these commands from the php-wasm root with the standard build
prerequisites and Python 3.12 or newer.

```sh
make pecl
python3 runtime.py sync --pecl ../phpwasm2go-pecl
python3 runtime.py verify --pecl ../phpwasm2go-pecl
```

Use a separate checkout of github.com/syumai/phpwasm2go for the last two
commands. The module path is shared with the default profile. To reuse
a completed `make wasm` build, start with `make pecl-translate`.
The target writes the PECL reactor and generated Go packages under
`.wasmify/pecl-full`. Check [packages.sha256](packages.sha256) for the
source archive hashes. Each build extracts fresh copies. Fetch just
the test inputs with `python3 pecl/build.py --fetch-only`.

[build.py](build.py) selects the C translation units and feature flags
from the pinned releases. It compiles them against the same configured
PHP and Zend headers as the Wasmify build. It generates an additional
copy of PHP's registration unit and links that object before libphp.a.
Neither PHP's original registration file nor the PECL sources are edited.
[pg.h](pg.h) adapts the callback string field and zval destructor for
PHP 8.6. [ds.h](ds.h) adapts the offset and integer parsing APIs.
The build does not run arbitrary phpize or configure scripts.

Redis socket transport is unavailable. The smoke test covers the client
object, prefix and serializer without a server. Session storage on a
Redis server, live commands and cluster transport are outside this profile.
Other PECL packages require their own build configuration and tests.

## Verify

The translation target runs the default WASI tests and [smoke.php](smoke.php)
before Go generation. To exercise a locally generated runtime with gphp,
set the runtime path explicitly.

```sh
export GPHP_RUNTIME_DIR="$(cd ../phpwasm2go-pecl && pwd)"
modules=pecl:igbinary,pecl:msgpack,pecl:ds,pecl:redis,pecl:brotli,pecl:timezonedb
gphp build -ext "$modules" -o build/check-pecl pecl/smoke.php
./build/check-pecl
python3 pecl/upstream.py "$(command -v gphp)" --check-baseline
```

For the published SDK runtime, unset `GPHP_RUNTIME_DIR`. The test driver builds one executable, runs each
selected PHPT in a fresh guest and reports skips and unsupported sections
separately. It also invokes the upstream Redis uninitialized cluster test.
The source archive list and individual license files, including those
for bundled Brotli, are appended to the generated THIRD_PARTY_NOTICES.

## Upstream results

PHP 8.6.1, darwin/arm64, cgo disabled. The runner selects 251 of 348
PHPT files and one offline Redis method. The excluded column counts
PHPT files with unsupported sections, INI directives or format patterns.
The Redis server suite is outside this count. The ds and timezonedb
archives do not ship PHPT cases and are covered by the smoke test.

| Package | Passed | Failed | Skipped by upstream | Excluded |
| --- | ---: | ---: | ---: | ---: |
| igbinary | 127 | 3 | 11 | 10 |
| msgpack | 66 | 11 | 8 | 59 |
| redis | 1 | 0 | 0 | 0 |
| brotli | 22 | 1 | 2 | 28 |
| Total | 216 | 15 | 21 | 97 |

The runner applies supported INI settings before loading each script.
Randomized msgpack chunk tests use seeds 0 through 3 and stop on the
first failure. A test must pass all its seeds to count as passed.
Run from the repository root with the published profile.

```sh
python3 pecl/build.py --fetch-only
python3 pecl/upstream.py "$(command -v gphp)" --check-baseline
```

This checks the selected count and the exact failed and skipped case
names against [baseline.txt](baseline.txt). Omit `--check-baseline` to
return a nonzero status for any failure.

- msgpack cases 081, 084 and 087 trap in Wasm. Six incremental decoding
  cases produce incorrect results for some input splits. Two tests
  disagree on large integers. Avoid relying on these paths.
- igbinary cases depend on mcrypt or differ in session handler warnings
  and anonymous class exception messages.
- The Brotli stream fixture expects a readable executable at PHP_BINARY.
