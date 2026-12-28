/* Zend side of the gphp native SDK. All Zend allocations and references
 * stay in the reactor. Only copied values cross the Go callback boundary. */
#include "Zend/zend_exceptions.h"
#include <stdlib.h>
#include <string.h>

ZEND_BEGIN_ARG_INFO_EX(gphp_sdk_args, 0, 0, 0)
    ZEND_ARG_VARIADIC_INFO(0, args)
ZEND_END_ARG_INFO()

static PHP_FUNCTION(gphp_sdk_call) {
    zend_function *fn = zend_hash_str_find_ptr(EG(function_table), "__gphp_native", sizeof("__gphp_native")-1);
    if (!fn) {
        zend_throw_error(NULL, "gphp native dispatcher unavailable");
        RETURN_THROWS();
    }
    unsigned count = ZEND_NUM_ARGS();
    if (count > 32) {
        zend_argument_count_error("Native functions accept at most 32 arguments");
        RETURN_THROWS();
    }
    zend_function *self = execute_data->func;
    zval args[33];
    if (self->common.scope) {
        ZVAL_STR(&args[0], strpprintf(0, "%s::%s", ZSTR_VAL(self->common.scope->name),
                                      ZSTR_VAL(self->common.function_name)));
    } else {
        ZVAL_STR_COPY(&args[0], self->common.function_name);
    }
    for (unsigned i = 0; i < count; ++i) {
        ZVAL_COPY_VALUE(&args[i+1], ZEND_CALL_ARG(execute_data, i+1));
    }
    zend_call_known_function(fn, NULL, NULL, return_value, count+1, args, NULL);
    zval_ptr_dtor(&args[0]);
}

/* Names point into a persistent, per-reactor copy of the SDK manifest. */
static zend_function_entry *gphp_function_table(char *names, uint32_t flags) {
    size_t count = 1;
    for (char *p = names; *p; p++) if (*p == ',') count++;
    zend_function_entry *table = pecalloc(count+1, sizeof(*table), 1);
    size_t i = 0;
    while (names && *names) {
        const char *name = strsep(&names, ",");
        table[i++] = (zend_function_entry){
            name, ZEND_FN(gphp_sdk_call), gphp_sdk_args, 1, flags, NULL, NULL
        };
    }
    return table;
}

typedef struct {
    zend_module_entry module;
    char *constants, *classes;
} gphp_sdk_module;

static PHP_MINIT_FUNCTION(gphp_sdk) {
    gphp_sdk_module *sdk = (gphp_sdk_module *)EG(current_module);
    char *constants = sdk->constants;
    while (constants && *constants) {
        char *item = strsep(&constants, ",");
        char *name = strsep(&item, "=");
        if (!item || !zend_register_long_constant(name, strlen(name), strtol(item, NULL, 10),
                                                   CONST_PERSISTENT, module_number)) return FAILURE;
    }
    char *classes = sdk->classes;
    while (classes && *classes) {
        char *methods = strsep(&classes, ";");
        char *name = strsep(&methods, ":");
        if (!methods || !*methods) return FAILURE;
        zend_class_entry ce;
        INIT_CLASS_ENTRY_EX(ce, name, strlen(name), gphp_function_table(methods, ZEND_ACC_PUBLIC | ZEND_ACC_STATIC));
        if (!zend_register_internal_class(&ce)) return FAILURE;
    }
    return SUCCESS;
}

static int gphp_register_sdk(void) {
    const char *env = getenv("GPHP_SDK_MODULES");
    if (!env || !*env) return SUCCESS;
    char *lines = pestrdup(env, 1);
    while (lines && *lines) {
        char *line = strsep(&lines, "\n");
        char *name = strsep(&line, "|");
        char *version = strsep(&line, "|");
        char *functions = strsep(&line, "|");
        char *constants = strsep(&line, "|");
        if (!line || !*name || !version || !functions || !constants) return FAILURE;
        gphp_sdk_module *sdk = pemalloc(sizeof(*sdk), 1);
        sdk->constants = constants;
        sdk->classes = line;
        sdk->module = (zend_module_entry){
            STANDARD_MODULE_HEADER, name, gphp_function_table(functions, 0),
            PHP_MINIT(gphp_sdk), NULL, NULL, NULL, NULL, version, STANDARD_MODULE_PROPERTIES
        };
        if (!zend_register_internal_module(&sdk->module)) return FAILURE;
    }
    return SUCCESS;
}

static int gphp_register_extensions(zend_module_entry **optional) {
    const char *enabled = getenv("GPHP_ZEND_MODULES");
    if (enabled && *enabled) {
        char *list = pestrdup(enabled, 1);
        while (list && *list) {
            char *name = strsep(&list, ",");
            zend_module_entry **m = optional;
            while (*m && strcasecmp((*m)->name, name)) m++;
            if (!*m || zend_register_internal_module(*m) == NULL) return FAILURE;
        }
    }
    return gphp_register_sdk();
}
