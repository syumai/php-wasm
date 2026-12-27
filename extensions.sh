#!/usr/bin/env bash
set -euo pipefail
cd "$root/.wasmify"
sqlite=sqlite-amalgamation-3550000
if [ ! -f sqlite.zip ]; then
    curl -fsSL --retry 3 "https://www.sqlite.org/2026/$sqlite.zip" -o sqlite.zip
fi
echo "c3408626159420e3096ff78825648787eb92e3e1250ecbae1ea096cfeb1fd782  sqlite.zip" | shasum -a 256 -c -
if [ ! -s "$sqlite/libsqlite3.a" ]; then
    unzip -qo sqlite.zip
    (cd "$sqlite" && clang -O2 -DSQLITE_THREADSAFE=0 -DSQLITE_OMIT_LOAD_EXTENSION \
        -DSQLITE_OMIT_WAL -DSQLITE_TEMP_STORE=3 -DSQLITE_OS_UNIX=1 -DSQLITE_OMIT_DEPRECATED \
        -c sqlite3.c -o sqlite3.o && llvm-ar rcs libsqlite3.a sqlite3.o)
fi

if [ ! -f openssl.tar.gz ]; then
    curl -fsSL --retry 3 https://github.com/openssl/openssl/releases/download/openssl-3.5.10/openssl-3.5.10.tar.gz -o openssl.tar.gz
fi
echo "809c73022dfbda5dc7c6c6908cb838d59cbbace61c02f4e6b5cbf0b3c456ca03  openssl.tar.gz" | shasum -a 256 -c -
if [ ! -f openssl-3.5.10/.wasi-built ]; then
    tar -xf openssl.tar.gz
    cd openssl-3.5.10
    # WASI libc uses the POSIX strerror_r signature, even with _GNU_SOURCE.
    sed -i.bak 's/#elif defined(_GNU_SOURCE)/#elif defined(_GNU_SOURCE) \&\& !defined(__wasi__)/' crypto/o_str.c
    # Route OpenSSL's OS seeding through the same WASI source as PHP.
    python3 - <<'PY'
from pathlib import Path
p = Path('providers/implementations/rands/seeding/rand_unix.c')
s = p.read_text()
i = s.index('static ssize_t syscall_random(void *buf, size_t buflen)\n{')
j = s.index('\n}', i)
s = s[:i] + '''#include <wasi/api.h>
static ssize_t syscall_random(void *buf, size_t buflen)
{
    return __wasi_random_get(buf, buflen) == 0 ? (ssize_t)buflen : -1;''' + s[j:]
p.write_text(s)
PY
    CC=clang AR=llvm-ar RANLIB=llvm-ranlib ./Configure linux-generic32 \
        no-shared no-asm no-threads no-dso no-engine no-module no-async \
        no-tests no-apps no-sock no-dgram no-ui-console no-secure-memory \
        no-filenames no-posix-io no-afalgeng --with-rand-seed=getrandom \
        --prefix=/usr/local --openssldir=/etc/ssl -D_WASI_EMULATED_SIGNAL \
        -D_WASI_EMULATED_GETPID -D_WASI_EMULATED_MMAN -D_GNU_SOURCE \
        -DOPENSSL_NO_PINSHARED -O2
    make -j10 build_libs
    touch .wasi-built
fi
