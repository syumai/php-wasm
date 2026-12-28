#!/usr/bin/env bash
set -euo pipefail
cd "$root/.wasmify"
archive=libiconv-1.19.tar.gz
if [ ! -f "$archive" ]; then
    curl -fsSL --retry 3 "https://ftp.gnu.org/gnu/libiconv/$archive" -o "$archive.tmp"
    mv "$archive.tmp" "$archive"
fi
echo "88dd96a8c0464eca144fc791ae60cd31cd8ee78321e67397e25fc095c4a19aa6  $archive" | shasum -a 256 -c -
if [ ! -f iconv/lib/libiconv.a ]; then
    tar -xf "$archive"
    cd libiconv-1.19
    prefix="$root/.wasmify/iconv"
    CC=clang AR=llvm-ar RANLIB=llvm-ranlib CFLAGS="-O2" \
        ./configure --host=wasm32-unknown-wasi --prefix="$prefix" --disable-shared --enable-static --disable-nls
    make -j8 -C lib CPPFLAGS=-I../libcharset/include
    mkdir -p "$prefix/include" "$prefix/lib"
    cp include/iconv.h "$prefix/include/"
    cp lib/.libs/libiconv.a "$prefix/lib/"
fi
