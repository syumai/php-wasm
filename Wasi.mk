include Wasi.objects
CC = clang
AR = ar
EXTRA_CFLAGS = -I../compat -ffile-prefix-map=$(CURDIR)=php-src -w
objects = $(filter-out ext/opcache/%,$(PHP_GLOBAL_OBJS:.lo=.o)) $(PHP_SAPI_OBJS:.lo=.o) document.o
libphp.a: $(objects)
	$(AR) rcs $@ $^
document.o: document.c
	$(CC) $(COMMON_FLAGS) $(CFLAGS_CLEAN) $(EXTRA_CFLAGS) -c $< -o $@
