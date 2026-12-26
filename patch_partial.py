"""Keep PHP 8.6's request-local partial application compiler without OPcache."""
from pathlib import Path

# Zend now calls two functions defined in ZendAccelerator.c even with OPcache
# disabled. Take their non-SHM paths from the verified PHP sources, including
# key generation, lifetime management and the request-local Zend cache.
src = Path("ext/opcache/ZendAccelerator.c").read_text()
start = src.index('static const char hexchars[] = "0123456789abcdef";')
end = src.index("zend_persistent_script *new_persistent_script =", src.index(
    "zend_op_array *zend_accel_compile_pfa(", start))
code = src[start:end]
a = code.index("/* A PFA is SHM-cacheable")
b = code.index("ZEND_ASSERT(EG(active));", a)
code = code[:a] + "{\n\t\t" + code[b:]
a = code.index("/* Cache op_array only if the declaring op_array")
b = code.index("zend_op_array *script_op_array = op_array;", a)
code = code[:a] + "{\n\t\t" + code[b:]
# No pointer can refer to OPcache shared memory in this build.
code = code.replace("zend_accel_in_shm((void*)declaring_lineno_ptr)", "false")
if "ZCG(" in code or "ZCSG(" in code or "return op_array;" not in code:
    raise ValueError("unexpected PHP partial application implementation")
with Path("Zend/zend_partial.c").open("a") as dst:
    dst.write("\n" + code.rstrip() + "\n}\n")
