#!/usr/bin/env bash
set -euo pipefail
cd "$root/.wasmify"
version=1.6.59
archive=libpng-$version.tar.xz
if [ ! -f "$archive" ]; then
    curl -fsSL --retry 3 "https://downloads.sourceforge.net/project/libpng/libpng16/$version/$archive" -o "$archive.tmp"
    mv "$archive.tmp" "$archive"
fi
echo "d80dd2a38a37f803cb9b6ac7b14bd6e74ddc3b654780a8380bdf93523fdb4389  $archive" | shasum -a 256 -c -
if [ ! -f "png/lib/pkgconfig/libpng.pc" ]; then
    tar -xf "$archive"
    cd "libpng-$version"
    CPPFLAGS="-I$root/.wasmify/zlib/include" CC=clang AR=llvm-ar RANLIB=llvm-ranlib CFLAGS="-O2 -I$root/.wasmify/zlib/include -mllvm -wasm-enable-sjlj" LDFLAGS="-L$root/.wasmify/zlib/lib" LIBS="-lsetjmp" \
        ./configure --host=wasm32-unknown-wasi --prefix="$root/.wasmify/png" --disable-shared --enable-static
    make -j8 libpng16.la
    make install-libLTLIBRARIES install-pkgconfigDATA install-pkgincludeHEADERS install-header-links install-nodist_pkgincludeHEADERS install-library-links install-libpng-pc
fi
