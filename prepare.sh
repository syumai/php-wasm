set -eu
cd php-src
sed -nE '/^(PHP_(SAPI|GLOBAL)_OBJS|INCLUDES|CFLAGS_CLEAN|COMMON_FLAGS|CPPFLAGS) =/p' Makefile > Wasi.objects
sed -E 's/\$\(LIBTOOL\) --tag=CC --mode=compile //;s/\.lo([ :]|$)/.o\1/g;s/ -MMD .*//;/^-include/d' Makefile.objects >> Wasi.objects
# PHP intl is C++17. Reuse the WASI C flags for its C++ sources.
sed -i.bak -E 's/\$\(LIBTOOL\) --tag=CXX --mode=compile //;s/\$\(CXXFLAGS_CLEAN\)/$(CFLAGS_CLEAN) -std=c++17 -fno-exceptions/g' Wasi.objects
# WASI libc implements only the two time fields in struct rusage.
sed -i.bak 's/#elif !defined(_OSD_POSIX) \&\& !defined(__HAIKU__)/#elif !defined(__wasi__)/' ext/standard/microtime.c
sed -i.bak '/phpext_opcache_ptr/d' main/internal_functions.c
cp ../document.c .
cp -f "$(go env GOMODCACHE)/github.com/goccy/wasmify@v0.8.0/internal/wasmbuild/stubs/include/netdb.h" netdb.h
cat >> main/php_config.h <<'CONFIG'
#undef HAVE_STRUCT_FLOCK
#define HAVE_PWD_H 1
#define HAVE_GRP_H 1
#define LOG_ERR 3
#define LOG_WARNING 4
#define LOG_NOTICE 5
#define LOG_INFO 6
#define PF_UNIX 1
#define MSG_OOB 1
CONFIG
grep '^#define LOG_' "$(go env GOMODCACHE)/github.com/goccy/wasmify@v0.8.0/internal/wasmbuild/shims/include/syslog.h" >>main/php_config.h
echo '#define SOL_IP 0
#define SO_ERROR 4
#define SO_REUSEADDR 2
#undef HAVE_MPROTECT' >>main/php_config.h
# WASI SDK lowers plain setjmp/longjmp to Wasm exceptions. sigsetjmp
# exists only as a declaration in the WASI libc headers.
sed -i.bak -e 's/sigsetjmp(a, 0)/setjmp(a)/' -e 's/siglongjmp(a, b)/longjmp(a, b)/' -e 's/JMP_BUF sigjmp_buf/JMP_BUF jmp_buf/' Zend/zend_portability.h
# Linear memory cannot partially unmap a chunk. Use libc aligned chunks
# and let Zend copy on shrink instead of unmapping the tail.
python3 - <<'PY'
from pathlib import Path
# WASI lacks mktemp. PHP already appends a random 64-bit prefix. Use
# exclusive creation so a collision cannot overwrite an existing file.
p = Path("main/php_open_temporary_file.c")
s = p.read_text()
if s.count('"%s%s%sXXXXXX"') != 1:
    raise ValueError("unexpected PHP temporary file template")
start = s.index("if (mktemp(opened_path)) {")
end = s.index("#endif", start)
s = s[:start] + """opened_path[strlen(opened_path) - 6] = 0;
    fd = VCWD_OPEN_MODE(opened_path, O_CREAT | O_EXCL | O_RDWR, 0600);
""" + s[end:]
p.write_text(s)

# Keep the OpenSSL extension, without socket transports on WASI.
p = Path("ext/openssl/openssl.c")
s = p.read_text()
for first, last in [('php_stream_xport_register("ssl"', 'REGISTER_INI_ENTRIES();'),
                    ('php_unregister_url_stream_wrapper("https")', 'UNREGISTER_INI_ENTRIES();')]:
    i = s.index(first)
    s = s[:i] + s[s.index(last, i):]
p.write_text(s)
Path("ext/openssl/xp_ssl.c").write_text("/* Socket transports are unavailable on WASI. */\n")

p = Path("Zend/zend_alloc.c")
s = p.read_text()
start = s.index("static void *zend_mm_chunk_alloc_int(")
body = s.index("{", start)
end = s.index("\n}", body)
s = s[:body] + """{
    void *ptr = NULL;
    if (posix_memalign(&ptr, alignment, size)) return NULL;
    /* Anonymous mmap starts zeroed. Reused libc chunks may retain stale
       Zend freelists and page maps across reactor initializations. */
    if (size == ZEND_MM_CHUNK_SIZE) memset(ptr, 0, sizeof(zend_mm_chunk));
    return ptr;""" + s[end:]
s = s.replace("\tzend_mm_munmap(addr, size);", "\tfree(addr);")
s = s.replace("\tzend_mm_munmap((char*)addr + new_size, old_size - new_size);\n\treturn 1;", "\treturn 0;")
p.write_text(s)
PY
echo '#undef HAVE_LIBDL' >>main/php_config.h
python3 "$root/patch_random.py"
python3 "$root/patch_openssl.py"
python3 "$root/patch_partial.py"
# Keep build host details out of php_uname() and phpinfo().
sed -i.bak -E 's/^#define (PHP_BUILD_SYSTEM|PHP_UNAME) .*/#define \1 "WASI wasm32"/' main/php_config.h
sed -i.bak -E 's/--build=[^'\'']+/--build=host/' main/build-defs.h
echo '#ifndef __cplusplus
void syslog(int, const char *, ...);
#endif' >> main/php_config.h
# Reject Fiber::start before Zend tries to allocate protected stack pages.
sed -i.bak '/context->stack = zend_fiber_stack_allocate(stack_size);/i\
    zend_error_noreturn(E_ERROR, "Fibers are not supported in this build");
' Zend/zend_fibers.c
# WASI preview 1 has no dup. Give each PHP stream its own state and keep
# the host's standard descriptors open until the instance is released.
python3 - <<'PY'
from pathlib import Path
p = Path("ext/standard/php_fopen_wrapper.c")
s = p.read_text()
i = s.index('if (!strcasecmp(path, "stdin"))')
for channel in ("STDIN", "STDOUT", "STDERR"):
    i = s.index('if (!strcmp(sapi_module.name, "cli"))', i)
    j = s.index("#ifdef PHP_WIN32", i)
    s = s[:i] + f"""fd = {channel}_FILENO;
""" + s[j:]
s = s.replace('if (zend_fstat(fd, &st) == 0', 'if (fd > STDERR_FILENO && zend_fstat(fd, &st) == 0')
s = s.replace('if (stream == NULL) {\n\t\t\tclose(fd);', '''if (fd >= 0 && fd <= STDERR_FILENO) {
            if (stream) stream->flags |= PHP_STREAM_FLAG_NO_CLOSE;
        } else if (stream == NULL) {
            close(fd);''')
assert 'PHP_STREAM_FLAG_NO_CLOSE' in s
p.write_text(s)
PY
cp -f "$(go env GOMODCACHE)/github.com/goccy/wasmify@v0.8.0/internal/wasmbuild/shims/include/syslog.h" syslog.h
# DNS record type constants are useful for parsing records offline. Keep
# the lookup functions disabled since WASI has no resolver.
sed -i.bak '/^#if defined(PHP_WIN32) || (defined(HAVE_DNS_SEARCH_FUNC) \&\& defined(HAVE_FULL_DNS_FUNCS))$/s/^#if /#if defined(__wasi__) || /' ext/standard/php_dns.h
sed -i.bak '/REGISTER_LONG_CONSTANT("CRYPT_SHA512"/,/REGISTER_LONG_CONSTANT("DNS_ALL"/s/^#if /#if defined(__wasi__) || /' ext/standard/basic_functions_arginfo.h
# GD needs a seekable temporary stream when compressing BMP output.
sed -i.bak 's/= tmpfile())/= php_wasi_tmpfile())/' ext/gd/libgd/gd_bmp.c
echo '#ifndef __cplusplus
extern struct _IO_FILE *php_wasi_tmpfile(void);
#endif' >> main/php_config.h

# WASI libc has no process timezone to reload. libmagic still formats
# timestamps with PHP's normal localtime/gmtime helpers.
sed -i.bak '/^[[:space:]]*tzset();/d' ext/fileinfo/libmagic/print.c
# WASI preview1 has no chmod. Keep the private mode on renamed uploads.
sed -i.bak '/^PHP_FUNCTION(move_uploaded_file)/,/^}/s/^#ifndef PHP_WIN32$/#if !defined(PHP_WIN32) \&\& !defined(__wasi__)/' ext/standard/basic_functions.c
