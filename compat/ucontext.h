#pragma once
typedef struct {
    struct { size_t ss_size; void *ss_sp; int ss_flags; } uc_stack;
    void *uc_link;
} ucontext_t;
#define getcontext(ctx) zend_error_noreturn(E_ERROR, "Fibers are not supported in this build")
#define makecontext(...) __builtin_trap()
#define swapcontext(...) __builtin_trap()
