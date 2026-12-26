#!/usr/bin/env bash
set -euo pipefail
version=2.15.4
cd "$root/.wasmify"
archive=libxml2-$version.tar.xz
if [ ! -f "$archive" ]; then
    curl -fsSL --retry 3 "https://download.gnome.org/sources/libxml2/2.15/$archive" -o "$archive"
fi
echo "98087fd181d9070724f3fbc65c7377db03038eb92bd882374daff44940138821  $archive" | shasum -a 256 -c -
if [ ! -f "libxml-$version/lib/libxml2.a" ]; then
    tar -xf "$archive"
    cd "libxml2-$version"
    CC=clang AR=llvm-ar RANLIB=llvm-ranlib CFLAGS="-O2 -Wno-error=implicit-function-declaration -D_WASI_EMULATED_SIGNAL" LIBS="-lwasi-emulated-signal" \
      ./configure --host=wasm32-unknown-wasi --prefix="$root/.wasmify/libxml-$version" \
        --disable-shared --enable-static --without-threads --without-python --without-iconv \
        --without-http --without-modules --without-zlib --without-readline
    make -j8 libxml2.la
    prefix="$root/.wasmify/libxml-$version"
    mkdir -p "$prefix/lib/pkgconfig" "$prefix/include/libxml2/libxml"
    cp include/libxml/*.h "$prefix/include/libxml2/libxml/"
    cp libxml-2.0.pc "$prefix/lib/pkgconfig/"
    cp .libs/libxml2.a "$prefix/lib/"
fi
