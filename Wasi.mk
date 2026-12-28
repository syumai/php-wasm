include Wasi.objects
CC = clang
AR = ar
EXTRA_CFLAGS = -I../compat -ffile-prefix-map=$(CURDIR)=php-src -w
# PHP 8.6 requires CLI at configure time, but the reactor only needs Embed.
objects = $(filter-out ext/opcache/%,$(PHP_GLOBAL_OBJS:.lo=.o)) $(filter-out sapi/cli/%,$(PHP_SAPI_OBJS:.lo=.o)) document.o
libphp.a: $(objects)
	$(AR) rcs $@ $^
document.o: document.c
	$(CC) $(COMMON_FLAGS) $(CFLAGS_CLEAN) $(EXTRA_CFLAGS) -c $< -o $@
CXX = clang++
EXTRA_CXXFLAGS = $(EXTRA_CFLAGS)
