#!/usr/bin/env bash
set -euo pipefail
cd "$root/.wasmify"
archive=zlib-1.4.tar.gz
if [ ! -f "$archive" ]; then
    curl -fsSL --retry 3 "https://zlib.net/$archive" -o "$archive"
fi
echo "02dd159783677a749c04adbdd02b55b8a2bcc7e054f51b76b549199a916ad584  $archive" | shasum -a 256 -c -
if ! llvm-ar t zlib/lib/libz.a 2>/dev/null | grep -q deflate.o; then
    tar -xf "$archive"
    cd zlib-1.4
    CC=clang AR=llvm-ar RANLIB=llvm-ranlib CFLAGS="-O2 -DHAVE_UNISTD_H" \
        ./configure --static --prefix="$root/.wasmify/zlib"
    make -B -j8 AR=llvm-ar ARFLAGS=rcs RANLIB=llvm-ranlib libz.a
    make AR=llvm-ar ARFLAGS=rcs RANLIB=llvm-ranlib install
fi
