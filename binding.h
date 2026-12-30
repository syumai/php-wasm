#pragma once
#include <cstdint>
#include <string>

uint64_t php_new(const char *uploads);
std::string php_eval(uint64_t h, const char *source);
std::string php_close(uint64_t h);
