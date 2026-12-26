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

static int start_request(void) {
    php_embed_module.ub_write = capture;
    php_embed_module.log_message = diagnostic;
    php_embed_module.php_ini_ignore = 1;
    if (getenv("GPHP_CLI")) php_embed_module.name = "cli";
    if (php_embed_init(1, argv) != SUCCESS) return 0;
    // Embed marks headers sent at startup. Frameworks such as Symfony
    // then skip the status line and all response headers. Our embedding
    // host reads the pending headers before shutdown.
    if (!getenv("GPHP_CLI")) SG(headers_sent) = 0;
    else CG(skip_shebang) = 1; // Composer bin proxies include CLI scripts.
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

uint64_t php_wasm_new(void) {
    if (active || retired) return 0;
    reset_output();
    if (!start_request()) return 0;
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
