#!/bin/bash
set -eu
cd "$root/.wasmify/icu/source"
for f in common/umutex.h common/umutex.cpp common/unifiedcache.cpp; do
    sed -i.bak -E 's/std::(mutex|once_flag|call_once|condition_variable|unique_lock|lock_guard)/icu_wasi::\1/g; /#include <(condition_variable|mutex)>/d' "$f"
done
mkdir -p obj
export icu_flags='-D_WASI_EMULATED_SIGNAL -DU_STATIC_IMPLEMENTATION -DUCONFIG_NO_FILE_IO=1 -DU_ENABLE_DYLOAD=0 -DU_HAVE_NL_LANGINFO_CODESET=0 -DU_HAVE_TZSET=0 -DU_HAVE_TZNAME=0 -DU_HAVE_TIMEZONE=0 -DU_HAVE_MMAP=0'
build_unit() {
    file="$1"
    obj="obj/${file/\//_}.o"
    [ -f "$obj" ] && return
    define=-DU_COMMON_IMPLEMENTATION
    [[ "$file" = i18n/* ]] && define=-DU_I18N_IMPLEMENTATION
    clang++ -O2 -std=c++17 -fno-exceptions -w -include "$root/icu-single.h" -Icommon -Ii18n $icu_flags "$define" -c "$file" -o "$obj"
}
export -f build_unit
printf '%s\n' common/*.cpp i18n/*.cpp | xargs -n1 -P8 bash -c 'build_unit "$1"' _
cat >obj/data.s <<'ASM'
.section .rodata.icudt76_dat,"",@
.globl icudt76_dat
.p2align 4
icudt76_dat:
.incbin "data/in/icudt76l.dat"
.size icudt76_dat, .-icudt76_dat
ASM
clang -c obj/data.s -o obj/data.o
llvm-ar rcs libicu.a obj/*.o
