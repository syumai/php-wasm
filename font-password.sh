#!/usr/bin/env bash
set -euo pipefail
cd "$root/.wasmify"

fetch() {
    local archive=$1 sha=$2 url=$3
    if [ ! -f "$archive" ]; then
        curl -fsSL --retry 3 "$url" -o "$archive.tmp"
        mv "$archive.tmp" "$archive"
    fi
    echo "$sha  $archive" | shasum -a 256 -c -
}

fetch argon2-20190702.tar.gz daf972a89577f8772602bf2eb38b6a3dd3d922bf5724d45e7f9589b5e830442c \
    https://codeload.github.com/P-H-C/phc-winner-argon2/tar.gz/refs/tags/20190702
if [ ! -s phc-winner-argon2-20190702/libargon2.a ]; then
    tar -xf argon2-20190702.tar.gz
    (
        cd phc-winner-argon2-20190702
        # The reference implementation processes lanes serially on WASI.
        clang -O3 -DARGON2_NO_THREADS -Iinclude -Isrc -c \
            src/{argon2,core,encoding,ref}.c src/blake2/blake2b.c
        llvm-ar rcs libargon2.a argon2.o core.o encoding.o ref.o blake2b.o
    )
fi

fetch freetype-2.15.0.tar.xz 93cd47eb719c325107f2d3cf087d06299e944c3b48a40b55537302304dea1dd5 \
    https://download.savannah.gnu.org/releases/freetype/freetype-2.15.0.tar.xz
if [ ! -s freetype-2.15.0/libfreetype.a ]; then
    tar -xf freetype-2.15.0.tar.xz
    cd freetype-2.15.0
    # Use the upstream static module list (docs/INSTALL.ANY).
    sources=(src/base/{ftsystem,ftinit,ftdebug,ftbase}.c
        src/cid/type1cid.c src/winfonts/winfnt.c src/cache/ftcache.c
        src/gzip/ftgzip.c src/lzw/ftlzw.c src/bzip2/ftbzip2.c)
    for module in autofit bdf cff hvf pcf pfr psaux pshinter psnames raster \
                  sdf sfnt smooth svg truetype type1 type42; do
        sources+=("src/$module/$module.c")
    done
    while read -r file; do
        sources+=("src/base/$file")
    done < <(awk '$1 == "BASE_EXTENSIONS" && $2 == "+=" {print $3}' modules.cfg)
    clang -O2 -mllvm -wasm-enable-sjlj -DFT2_BUILD_LIBRARY -DFT_CONFIG_OPTION_SYSTEM_ZLIB \
        -Iinclude -I"$root/.wasmify/zlib/include" -c "${sources[@]}"
    objects=("${sources[@]##*/}")
    llvm-ar rcs libfreetype.a "${objects[@]/%.c/.o}"
fi
