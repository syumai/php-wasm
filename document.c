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

// Each module executes exactly one request. Return status and stdout length
// as little-endian words followed by binary stdout and diagnostic bytes.
const char *php_execute_document(const char *source, unsigned *size) {
    char name[] = "php";
    char *argv[] = {name, NULL};
    volatile int status = 1;
    php_embed_module.ub_write = capture;
    php_embed_module.log_message = diagnostic;
    php_embed_module.php_ini_ignore = 1;
    if (getenv("GPHP_CLI")) php_embed_module.name = "cli";
    if (php_embed_init(1, argv) == SUCCESS) {
        PG(log_errors) = 1;
        PG(display_errors) = 0;
        zend_first_try {
            status = zend_eval_string(source, NULL, "php-wasm") == SUCCESS ? 0 : 2;
            if (EG(exception)) {
                if (zend_is_unwind_exit(EG(exception))) {
                    unsigned code = EG(exit_status) & 255;
                    status = code ? 256 + code : 0;
                    zend_clear_exception();
                } else {
                    zend_exception_error(EG(exception), E_ERROR);
                    status = 2;
                }
            }
        } zend_catch {
            status = 2;
        } zend_end_try();
        php_embed_shutdown();
    }
    uint32_t result = overflow ? 3 : status;
    memcpy(buffer, &result, 4);
    memcpy(buffer + 4, &written, 4);
    memcpy(buffer + 8 + written, errors, logged);
    *size = 8 + written + logged;
    return buffer;
}
