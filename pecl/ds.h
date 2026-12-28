/* The pinned ds release uses the removed parser only for a long offset. */
#include "php.h"
#define XtOffsetOf offsetof
#define zend_parse_parameter(flags,num,value,spec,result) (zend_parse_arg_long(value,result,NULL,false,num)?SUCCESS:FAILURE)
