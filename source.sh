#!/usr/bin/env bash
set -euo pipefail
export root=$PWD
export SOURCE_DATE_EPOCH=1763596800
export WASI_SDK_PATH="$root/.wasmify/wasi-sdk"
export PATH="$root/.wasmify:$WASI_SDK_PATH/bin:$PATH"
export WASMIFY_NON_INTERACTIVE=1 WASMIFY_NO_POSIX_COMPAT=1 WASMIFY_NO_EMSCRIPTEN_DEFINE=1

case "${1:-full}" in
core) export PHP_CORE_ONLY=1; unset WASMIFY_EXTRA_LDFLAGS ;;
full) export PHP_CORE_ONLY=0 ;;
*) echo 'expected full or core' >&2; exit 2 ;;
esac
if [ "$PHP_CORE_ONLY" = 0 ]; then
    bash libxml.sh
    bash zlib.sh
    bash libpng.sh
    bash extensions.sh
    bash libzip.sh
    bash libiconv.sh
    bash font-password.sh
    bash intl-gmp.sh
    icu="$root/.wasmify/icu/source"
    gmp="$root/.wasmify/gmp-6.3.0"
    export GMP_CFLAGS="-I$gmp" GMP_LIBS="$gmp/.libs/libgmp.a"
    export ICU_CFLAGS="-I$icu/common -I$icu/i18n -DU_STATIC_IMPLEMENTATION -DUCONFIG_NO_FILE_IO=1" ICU_LIBS="$icu/libicu.a"
    mkdir -p "$icu/pkgconfig"
    printf 'Name: icu-uc\nDescription: ICU for WASI\nVersion: 76.1\n' >"$icu/pkgconfig/icu-uc.pc"
    ft="$root/.wasmify/freetype-2.15.0"
    argon="$root/.wasmify/phc-winner-argon2-20190702"
    export FREETYPE2_CFLAGS="-I$ft/include" FREETYPE2_LIBS="$ft/libfreetype.a"
    export ARGON2_CFLAGS="-I$argon/include" ARGON2_LIBS="$argon/libargon2.a"
    sqlite="$root/.wasmify/sqlite-amalgamation-3550000"
    ssl="$root/.wasmify/openssl-3.5.10"
    export SQLITE_CFLAGS="-I$sqlite" SQLITE_LIBS="-L$sqlite -lsqlite3"
    export OPENSSL_CFLAGS="-I$ssl/include" OPENSSL_LIBS="$ssl/libssl.a $ssl/libcrypto.a"
    zip="$root/.wasmify/zip-1.12.1"
    export LIBZIP_CFLAGS="-I$zip/include" LIBZIP_LIBS="-L$zip/lib -lzip -L$root/.wasmify/zlib/lib -lz -L$ssl -lcrypto"
    export PKG_CONFIG_LIBDIR="$root/.wasmify/png/lib/pkgconfig:$root/.wasmify/libxml-2.15.4/lib/pkgconfig:$root/.wasmify/zlib/lib/pkgconfig"
    export PKG_CONFIG_PATH="$icu/pkgconfig"
    export WASMIFY_EXTRA_LDFLAGS="$root/.wasmify/libxml-2.15.4/lib/libxml2.a $root/.wasmify/png/lib/libpng16.a $zip/lib/libzip.a $root/.wasmify/iconv/lib/libiconv.a $root/.wasmify/zlib/lib/libz.a $sqlite/libsqlite3.a $OPENSSL_LIBS $FREETYPE2_LIBS $ARGON2_LIBS $GMP_LIBS $ICU_LIBS -lc++ -lc++abi"
fi

archive=.wasmify/php-8.6.1.tar.xz
if [ ! -f "$archive" ]; then
    curl -fSL --retry 3 https://www.php.net/distributions/php-8.6.1.tar.xz -o "$archive.tmp"
    mv "$archive.tmp" "$archive"
fi
echo "0f10e14e6ba8727db99623ec63f71db63f7057bb64553b6da5b6332673cb95dd  $archive" | shasum -a 256 -c -
# Wasmify writes phase timestamps, CI scaffolding and generated bridge files.
# Keep these in a disposable workspace.
work="$root/.wasmify/source"
if [ "$PHP_CORE_ONLY" = 1 ]; then work="$root/.wasmify/core"; fi
rm -rf "$work"
mkdir -p "$work/php-src"
tar -xf "$archive" -C "$work/php-src" --strip-components=1
cp -R binding.h binding.cc document.c compat Wasi.mk wasmify.json buf*.yaml "$work/"
cd "$work"
bash "$root/configure.sh"
# A missing static dependency can silently disable optional subfeatures.
if [ "$PHP_CORE_ONLY" = 0 ]; then
    for feature in HAVE_SQLITE3 HAVE_SQLITE3_EXPANDED_SQL SQLITE_OMIT_LOAD_EXTENSION HAVE_LIBICONV HAVE_ZIP HAVE_ENCRYPTION HAVE_METHOD_SUPPORTED; do
        grep -q "^#define $feature 1$" php-src/main/php_config.h || {
            echo "Missing PHP feature: $feature" >&2
            exit 1
        }
    done
fi
bash "$root/prepare.sh"
wasmify build --non-interactive
wasmify generate-build
wasmify parse-headers --header binding.h --clang "$WASI_SDK_PATH/bin/clang++"
wasmify gen-proto
wasmify wasm-build --optimize --non-interactive
if [ "$PHP_CORE_ONLY" = 1 ]; then
    cp .wasmify/wasm-build/output/php.wasm php-wasi.wasm
    exit 0
fi
node "$root/wasi-test.mjs" .wasmify/wasm-build/output/php.wasm
cp -R proto "$root/"
cp .wasmify/wasm-build/output/php.wasm "$root/php-wasi.wasm"
