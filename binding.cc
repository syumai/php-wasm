#include "binding.h"

extern "C" {
uint64_t php_wasm_new(const char *);
const char *php_wasm_eval(uint64_t, const char *, unsigned *);
const char *php_wasm_close(uint64_t, unsigned *);
}

uint64_t php_new(const char *uploads) { return php_wasm_new(uploads); }

std::string php_eval(uint64_t h, const char *source) {
    unsigned size = 0;
    const char *data = php_wasm_eval(h, source, &size);
    return std::string(data, size);
}

std::string php_close(uint64_t h) {
    unsigned size = 0;
    const char *data = php_wasm_close(h, &size);
    return std::string(data, size);
}

#include "compat/unsupported.inc"
