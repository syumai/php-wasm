#include "sapi/embed/php_embed.h"
#include <stdint.h>
#include "Zend/zend_exceptions.h"

#define LIMIT (8u << 20)
static char buffer[LIMIT + 8], errors[LIMIT];
static uint32_t written, logged;
static int overflow;

static size_t capture(const char *p, size_t n) {
    if (n > LIMIT - written - logged) {
        overflow = 1;
        zend_bailout();
    }
    memcpy(buffer + 8 + written, p, n);
    written += n;
    return n;
}
static void diagnostic(const char *message, int level) {
    size_t n = strlen(message);
    if (n >= LIMIT - written - logged) {
        overflow = 1;
        return;
    }
    memcpy(errors + logged, message, n);
    logged += n;
    errors[logged++] = '\n';
}

// The Embed SAPI keeps argv for the entire request, across reactor calls.
static char name[] = "php";
static char *argv[] = {name, NULL};
static uint64_t active, generation;
static int retired;

static void reset_output(void) {
    written = logged = overflow = 0;
}

static const char *response(uint32_t status, unsigned *size) {
    if (overflow) status = 3;
    memcpy(buffer, &status, 4);
    memcpy(buffer + 4, &written, 4);
    memcpy(buffer + 8 + written, errors, logged);
    *size = 8 + written + logged;
    return buffer;
}

#ifdef __wasi__
#include "main/php_memory_streams.h"
#include "main/php_open_temporary_file.h"
#include "main/rfc1867.h"
#include <unistd.h>

FILE *php_wasi_tmpfile(void) {
    zend_string *path = NULL;
    FILE *file = php_open_temporary_file(NULL, "gd", &path);
    if (path) {
        if (unlink(ZSTR_VAL(path)) && file) {
            fclose(file);
            file = NULL;
        }
        zend_string_release(path);
    }
    return file;
}

ZEND_BEGIN_ARG_WITH_RETURN_TYPE_INFO_EX(arginfo_request_body, 0, 1, _IS_BOOL, 0)
    ZEND_ARG_TYPE_INFO(0, body, IS_STRING, 0)
ZEND_END_ARG_INFO()

// Populate php://input before the front controller reads it. PHP owns
// the stream until request shutdown and rewinds it for subsequent opens.
PHP_FUNCTION(gphp_request_body) {
    zend_string *body;
    ZEND_PARSE_PARAMETERS_START(1, 1)
        Z_PARAM_STR(body)
    ZEND_PARSE_PARAMETERS_END();
    if (SG(request_info).request_body) RETURN_FALSE;
    php_stream *stream = php_stream_temp_create(TEMP_STREAM_DEFAULT, ZSTR_LEN(body) + 1);
    if (!stream) RETURN_FALSE;
    if (php_stream_write(stream, ZSTR_VAL(body), ZSTR_LEN(body)) != (ssize_t)ZSTR_LEN(body)) {
        php_stream_close(stream);
        RETURN_FALSE;
    }
    SG(request_info).request_body = stream;
    SG(request_info).content_length = ZSTR_LEN(body);
    RETURN_TRUE;
}
static const zend_function_entry request_functions[] = {
    PHP_FE(gphp_request_body, arginfo_request_body)
    PHP_FE_END
};
#endif

static int start_request(void) {
    php_embed_module.ub_write = capture;
    php_embed_module.log_message = diagnostic;
    php_embed_module.php_ini_ignore = 1;
    php_embed_module.phpinfo_as_text = getenv("GPHP_CLI") != NULL;
    if (getenv("GPHP_CLI")) php_embed_module.name = "cli";
    if (php_embed_init(1, argv) != SUCCESS) return 0;
#ifdef __wasi__
    if (zend_register_functions(NULL, request_functions, NULL, MODULE_TEMPORARY) != SUCCESS) return 0;
#endif
    // Embed marks headers sent at startup. Frameworks such as Symfony
    // then skip the status line and all response headers. Our embedding
    // host reads the pending headers before shutdown.
    SG(headers_sent) = 0;
    // zend_eval_string bypasses php_execute_script's startup transition.
    PG(during_request_startup) = 0;
    if (getenv("GPHP_CLI")) CG(skip_shebang) = 1; // Composer bin proxies include CLI scripts.
    PG(log_errors) = 1;
    PG(display_errors) = 0;
    return 1;
}

static unsigned evaluate(const char *source) {
    volatile unsigned status = 0;
    zend_first_try {
        if (zend_eval_string(source, NULL, "php-wasm") != SUCCESS) status = 2;
        if (EG(exception)) {
            if (zend_is_unwind_exit(EG(exception))) {
                unsigned code = EG(exit_status) & 255;
                status = 256 + code;
                zend_clear_exception();
            } else {
                // A syntax error never started execution. Report it and
                // clear the exception without terminating the request.
                int syntax = status == 2 && EG(exception)->ce == zend_ce_parse_error;
                status = syntax ? 2 : 4;
                zend_exception_error(EG(exception), E_ERROR);
            }
        }
        // Flush user-created ob_start() layers into this cell only.
        php_output_end_all();
    } zend_catch {
        status = 4;
    } zend_end_try();
    return status;
}

#ifdef __wasi__
#include "main/php_open_temporary_file.h"
#include "main/rfc1867.h"
#include "ext/standard/base64.h"
#include <unistd.h>

static void release_upload(zval *entry) {
    zend_string *path = Z_PTR_P(entry);
    php_untrack_temporary_file(path);
    zend_string_release(path);
}

// Only the host supplies this startup field. Each comma terminates one
// base64 payload, including empty files. Never accept a path as input.
static int receive_uploads(const char *input) {
    if (!input || !*input) return 1;
    if (SG(rfc1867_uploaded_files)) return 0;
    ALLOC_HASHTABLE(SG(rfc1867_uploaded_files));
    zend_hash_init(SG(rfc1867_uploaded_files), 8, NULL, release_upload, 0);
    zval paths;
    array_init(&paths);
    while (*input) {
        const char *end = strchr(input, ',');
        if (!end || zend_hash_num_elements(Z_ARRVAL(paths)) >= 20) goto fail;
        zend_string *bytes = php_base64_decode_ex((const unsigned char *)input, end - input, true);
        if (!bytes) goto fail;
        input = end + 1;
        zend_string *path = NULL;
        int fd = php_open_temporary_fd_ex(PG(upload_tmp_dir), "php", &path,
            PHP_TMP_FILE_OPEN_BASEDIR_CHECK_ON_FALLBACK | PHP_TMP_FILE_TRACK);
        if (fd < 0) {
            zend_string_release(bytes);
            add_next_index_long(&paths, PHP_UPLOAD_ERROR_E);
            continue;
        }
        ssize_t n = write(fd, ZSTR_VAL(bytes), ZSTR_LEN(bytes));
        int ok = close(fd) == 0 && n == (ssize_t)ZSTR_LEN(bytes);
        zend_string_release(bytes);
        if (!ok) {
            VCWD_UNLINK(ZSTR_VAL(path));
            php_untrack_temporary_file(path);
            zend_string_release(path);
            add_next_index_long(&paths, PHP_UPLOAD_ERROR_F);
            continue;
        }
        zend_hash_add_ptr(SG(rfc1867_uploaded_files), path, path);
        add_next_index_str(&paths, zend_string_copy(path));
    }
    zend_hash_str_update(&EG(symbol_table), "__gphp_paths", sizeof("__gphp_paths") - 1, &paths);
    return 1;
fail:
    zval_ptr_dtor(&paths);
    return 0;
}
#endif

uint64_t php_wasm_new(const char *uploads) {
    if (active || retired) return 0;
    reset_output();
    if (!start_request()) return 0;
#ifdef __wasi__
    if (!receive_uploads(uploads)) {
        php_embed_shutdown();
        return 0;
    }
#endif
    active = ++generation;
    return active;
}

const char *php_wasm_eval(uint64_t h, const char *source, unsigned *size) {
    reset_output();
    if (!active || active != h) return response(1, size);
    unsigned status = evaluate(source);
    if (!overflow && status >= 256) {
        // exit() ends the request, including registered shutdown functions.
        active = 0;
        retired = 1;
        php_embed_shutdown();
    } else if (overflow || status == 4) {
        // A bailout can leave the engine partially unwound. Do not reenter
        // it. The host releases the whole instance on terminal results.
        active = 0;
        retired = 1;
    }
    return response(status, size);
}

const char *php_wasm_close(uint64_t h, unsigned *size) {
    reset_output();
    if (!active || active != h) return response(1, size);
    active = 0;
    php_embed_shutdown();
    if (overflow) retired = 1;
    return response(0, size);
}
