"""Use WASI's entropy source instead of the Unix /dev/urandom fallback."""
from pathlib import Path

p = Path('ext/random/csprng.c')
s = p.read_text()
start = s.index('#ifdef PHP_WIN32', s.index('zend_result php_random_bytes_ex('))
p.write_text('#include <wasi/api.h>\n' + s[:start] + '''#ifdef __wasi__
    if (__wasi_random_get(bytes, size) != 0) {
        snprintf(errstr, errstr_size, "WASI random_get failed");
        return FAILURE;
    }
#elif defined(PHP_WIN32)''' + s[start + len('#ifdef PHP_WIN32'):])
