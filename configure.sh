#!/bin/bash
set -eu
cd php-src
export ac_cv_header_ucontext_h=yes php_cv_iconv_errno=yes php_cv_iconv_ignore=yes
export CC=clang CXX=clang++ AR=llvm-ar RANLIB=llvm-ranlib
export CFLAGS="-O1 -mllvm -wasm-enable-sjlj -D_WASI_EMULATED_SIGNAL -D_WASI_EMULATED_PROCESS_CLOCKS -D_WASI_EMULATED_MMAN -D_WASI_EMULATED_GETPID -D_GNU_SOURCE -Wno-error=implicit-function-declaration -Wno-error=int-conversion -Wno-error=incompatible-pointer-types"
export LIBS="-lwasi-emulated-signal -lwasi-emulated-process-clocks -lwasi-emulated-mman -lwasi-emulated-getpid -lsetjmp"
if [ "${PHP_CORE_ONLY:-0}" = 1 ]; then
    set --
else
    set -- --enable-pdo --with-pdo-sqlite --with-sqlite3 --with-openssl --enable-ctype --enable-tokenizer --enable-filter \
    --with-libxml --enable-dom --enable-simplexml --enable-xml --enable-xmlwriter --enable-xmlreader \
    --enable-mbstring --disable-mbregex --enable-session --enable-bcmath --with-gmp --enable-intl --enable-gd --with-freetype --with-password-argon2 --enable-phar --with-zlib --with-iconv="$root/.wasmify/iconv" --enable-fileinfo --with-zip
fi
./configure -C --build="$(sh build/config.guess)" --host=wasm32-unknown-wasi --disable-all --enable-cli --disable-cgi --disable-phpdbg --enable-embed=static --disable-fiber-asm --without-pcre-jit --disable-opcache-jit --without-pear "$@"
