#!/usr/bin/env bash
set -euo pipefail
cd "$root/.wasmify"
archive=libzip-1.12.1.tar.xz
if [ ! -f "$archive" ]; then
    curl -fsSL --retry 3 "https://libzip.org/download/$archive" -o "$archive.tmp"
    mv "$archive.tmp" "$archive"
fi
echo "c40062022a1963c80573d48f6070792297cecd7c6bffe3aefcac0d8b9bee8913  $archive" | shasum -a 256 -c -
ssl="$PWD/openssl-3.5.10"
if [ ! -f zip-1.12.1/lib/libzip.a ]; then
    tar -xf "$archive"
    # WASI has no fchmod. libzip already creates replacement files with
    # mode 0600. Keep that restrictive mode instead of copying permissions.
    sed -i.bak 's/ok = copy_permissions(ctx);/ok = true;/' libzip-1.12.1/lib/zip_source_file_stdio_named.c
    cmake -S libzip-1.12.1 -B zip-build \
        -DCMAKE_TOOLCHAIN_FILE="$WASI_SDK_PATH/share/cmake/wasi-sdk.cmake" \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PWD/zip-1.12.1" \
        -DZLIB_LIBRARY="$PWD/zlib/lib/libz.a" -DZLIB_INCLUDE_DIR="$PWD/zlib/include" \
        -DENABLE_FDOPEN=OFF -DBUILD_SHARED_LIBS=OFF -DBUILD_TOOLS=OFF -DBUILD_REGRESS=OFF \
        -DBUILD_EXAMPLES=OFF -DBUILD_DOC=OFF -DBUILD_OSSFUZZ=OFF \
        -DENABLE_BZIP2=OFF -DENABLE_LZMA=OFF -DENABLE_ZSTD=OFF \
        -DOPENSSL_INCLUDE_DIR="$ssl/include" -DOPENSSL_CRYPTO_LIBRARY="$ssl/libcrypto.a" \
        -DOPENSSL_SSL_LIBRARY="$ssl/libssl.a" -DENABLE_OPENSSL=ON -DENABLE_GNUTLS=OFF -DENABLE_COMMONCRYPTO=OFF
    grep -q '^#define HAVE_OPENSSL' zip-build/config.h
    cmake --build zip-build -j8
    cmake --install zip-build
fi
