#!/usr/bin/env bash
set -euo pipefail
cd "$root/.wasmify"
fetch() {
    local archive=$1 sha=$2 url=$3
    if [ ! -f "$archive" ]; then
        curl -fLsS --retry 3 "$url" -o "$archive.tmp"
        mv "$archive.tmp" "$archive"
    fi
    echo "$sha  $archive" | shasum -a 256 -c -
}
fetch gmp.tar.xz a3c2b80201b89e68616f4ad30bc66aee4927c3ce50e33929ca819d5c43538898 \
    https://ftp.gnu.org/gnu/gmp/gmp-6.3.0.tar.xz
if [ ! -f gmp-6.3.0/.libs/libgmp.a ]; then
    tar xf gmp.tar.xz
    (
        cd gmp-6.3.0
        CC=clang CC_FOR_BUILD="${CC_FOR_BUILD:-/usr/bin/cc}" AR=llvm-ar NM=llvm-nm RANLIB=llvm-ranlib \
        CFLAGS="-O2 -D_WASI_EMULATED_SIGNAL -D_WASI_EMULATED_PROCESS_CLOCKS" \
        LIBS="-lwasi-emulated-signal -lwasi-emulated-process-clocks" \
        ./configure --host=none-unknown-linux --disable-assembly --disable-shared --enable-static --disable-fat
        make -j8
    )
fi
fetch icu.tgz dfacb46bfe4747410472ce3e1144bf28a102feeaa4e3875bac9b4c6cf30f4f3e \
    https://github.com/unicode-org/icu/releases/download/release-76-1/icu4c-76_1-src.tgz
if [ ! -f icu/source/libicu.a ]; then
    [ -d icu/source ] || tar xf icu.tgz
    bash "$root/icu-build.sh"
fi
