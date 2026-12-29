#include "ext/spl/spl_exceptions.h"
#include "Zend/zend_exceptions.h"
#include <stdlib.h>
#include <string.h>

ZEND_BEGIN_ARG_INFO_EX(gphp_sdk_args, 0, 0, 0)
    ZEND_ARG_VARIADIC_INFO(0, args)
ZEND_END_ARG_INFO()

/* Only active during the synchronous host import. Zend owns all storage. */
__attribute__((import_module("gphp"), import_name("invoke")))
extern int gphp_invoke(uint32_t *frame);

_Static_assert(sizeof(zval)==16 && offsetof(zval,u1)==8 && sizeof(zend_long)==4, "wasm32 zval");
_Static_assert(offsetof(zend_string,val)==16 && offsetof(zend_string,len)==12, "wasm32 string");
_Static_assert(offsetof(HashTable,arData)==16 && offsetof(HashTable,nNumUsed)==20 &&
               offsetof(HashTable,nNumOfElements)==24 && sizeof(Bucket)==24 &&
               HASH_FLAG_PACKED==4 && offsetof(zend_reference,val)==8, "wasm32 containers");

static PHP_FUNCTION(gphp_sdk_call) {
    unsigned count = ZEND_NUM_ARGS();
    if (count > 32) {
        zend_argument_count_error("Native functions accept at most 32 arguments");
        RETURN_THROWS();
    }
    zend_function *self = execute_data->func;
    zend_string *name = self->common.scope
        ? strpprintf(0, "%s::%s", ZSTR_VAL(self->common.scope->name), ZSTR_VAL(self->common.function_name))
        : zend_string_copy(self->common.function_name);
    const unsigned capacity = 65536;
    unsigned char *out = emalloc(capacity);
    ZVAL_NULL(return_value);
    uint32_t frame[] = {
        (uintptr_t)ZSTR_VAL(name), ZSTR_LEN(name), count,
        (uintptr_t)ZEND_CALL_ARG(execute_data, 1), (uintptr_t)return_value,
        (uintptr_t)out, capacity
    };
    int n = gphp_invoke(frame);
    zend_string_release(name);
    if (n == 0) {
        /* Native code populated a scalar return zval in place. */
    } else if (n > 0 && n <= (int)capacity && out[0] == 's') {
        ZVAL_STRINGL(return_value, (char *)out+1, n-1);
    } else if (n > 0 && n <= (int)capacity && out[0] == 'V') {
        zend_value_error("%s(): %.*s", ZSTR_VAL(self->common.function_name), n-1, out+1);
    } else {
        zend_throw_exception(spl_ce_RuntimeException, "Invalid native extension call", 0);
    }
    efree(out);
}
/* Names point into a persistent, per-reactor copy of the SDK manifest. */
static zend_function_entry *gphp_function_table(char *names, uint32_t flags) {
    size_t count = 1;
    for (char *p = names; *p; p++) if (*p == ',') count++;
    zend_function_entry *table = pecalloc(count+1, sizeof(*table), 1);
    size_t i = 0;
    while (names && *names) {
        const char *name = strsep(&names, ",");
        const zend_internal_arg_info *info = gphp_sdk_args;
        unsigned nargs = 1;
        char *refs = strchr(name, '~');
        if (refs) {
            *refs++ = 0;
            uint32_t mask = strtoul(refs, NULL, 16);
            unsigned fixed = 0;
            for (uint32_t bits = mask; bits; bits >>= 1) fixed++;
            zend_internal_arg_info *args = pecalloc(fixed+2, sizeof(*args), 1);
            args[0] = gphp_sdk_args[0];
            for (unsigned j=0; j<fixed; ++j) {
                char label[16];
                snprintf(label, sizeof label, "arg%u", j+1);
                args[j+1] = (zend_internal_arg_info){pestrdup(label,1),
                    ZEND_TYPE_INIT_NONE(_ZEND_ARG_INFO_FLAGS((mask >> j) & 1, 0, 0)), NULL};
            }
            args[fixed+1] = gphp_sdk_args[1];
            info = args;
            nargs += fixed;
        }
        table[i++] = (zend_function_entry){
            name, ZEND_FN(gphp_sdk_call), info, nargs, flags, NULL, NULL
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
    const char *enabled = getenv("GPHP_BUILTINS");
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
