#!/usr/bin/env bash
set -euo pipefail
export root=$PWD
export SOURCE_DATE_EPOCH=1763596800
export WASI_SDK_PATH="$root/.wasmify/wasi-sdk"
export PATH="$root/.wasmify:$WASI_SDK_PATH/bin:$PATH"
export WASMIFY_NON_INTERACTIVE=1 WASMIFY_NO_POSIX_COMPAT=1 WASMIFY_NO_EMSCRIPTEN_DEFINE=1

bash libxml.sh
bash zlib.sh
bash libpng.sh
bash extensions.sh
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
export SQLITE_CFLAGS="-I$sqlite" SQLITE_LIBS="$sqlite/libsqlite3.a"
export OPENSSL_CFLAGS="-I$ssl/include" OPENSSL_LIBS="$ssl/libssl.a $ssl/libcrypto.a"
export PKG_CONFIG_LIBDIR="$root/.wasmify/png/lib/pkgconfig:$root/.wasmify/libxml-2.15.4/lib/pkgconfig:$root/.wasmify/zlib/lib/pkgconfig"
export PKG_CONFIG_PATH="$icu/pkgconfig"
export WASMIFY_EXTRA_LDFLAGS="$root/.wasmify/libxml-2.15.4/lib/libxml2.a $root/.wasmify/png/lib/libpng16.a $root/.wasmify/zlib/lib/libz.a $SQLITE_LIBS $OPENSSL_LIBS $FREETYPE2_LIBS $ARGON2_LIBS $GMP_LIBS $ICU_LIBS -lc++ -lc++abi"

archive=.wasmify/php-8.6.1.tar.xz
if [ ! -f "$archive" ]; then
    curl -fSL --retry 3 https://www.php.net/distributions/php-8.6.1.tar.xz -o "$archive.tmp"
    mv "$archive.tmp" "$archive"
fi
echo "0f10e14e6ba8727db99623ec63f71db63f7057bb64553b6da5b6332673cb95dd  $archive" | shasum -a 256 -c -
# Wasmify writes phase timestamps, CI scaffolding and generated bridge files.
# Keep these in a disposable workspace.
work="$root/.wasmify/source"
rm -rf "$work"
mkdir -p "$work/php-src"
tar -xf "$archive" -C "$work/php-src" --strip-components=1
cp -R binding.h binding.cc document.c compat Wasi.mk wasmify.json buf*.yaml "$work/"
cd "$work"
bash "$root/configure.sh"
bash "$root/prepare.sh"
wasmify build --non-interactive
wasmify generate-build
wasmify parse-headers --header binding.h --clang "$WASI_SDK_PATH/bin/clang++"
wasmify gen-proto
wasmify wasm-build --optimize --non-interactive
node "$root/wasi-test.mjs" .wasmify/wasm-build/output/php.wasm
cp -R proto "$root/"
cp .wasmify/wasm-build/output/php.wasm "$root/php-wasi.wasm"
