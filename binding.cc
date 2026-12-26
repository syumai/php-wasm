#include "binding.h"
extern "C" const char *php_execute_document(const char *, unsigned *);
std::string php_run(const char *source) {
    unsigned size = 0;
    const char *data = php_execute_document(source, &size);
    return std::string(data, size);
}
#include "compat/unsupported.inc"
