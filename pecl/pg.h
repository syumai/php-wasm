/* PHP 8.6 stores the callback in a zend_string. Only these two PG fields
 * occur in the pinned igbinary and msgpack sources. */
#include "php.h"
#undef PG
#define PG(v) GPHP_##v
#define GPHP_display_errors (core_globals.display_errors)
#define GPHP_unserialize_callback_func (core_globals.unserialize_callback_func ? ZSTR_VAL(core_globals.unserialize_callback_func) : NULL)
#define zval_dtor zval_ptr_dtor
