"""Link pinned, unmodified PECL releases into Wasmify's full PHP reactor."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".wasmify"
SDK = CACHE / "wasi-sdk/bin"
HOST = CACHE / "source"
PHP = HOST / "php-src"
OUT = CACHE / "pecl-full"
SOURCES = CACHE / "pecl-src"
RECIPES = ROOT / "pecl"
LIBRARIES = """
libxml-2.15.4/lib/libxml2.a png/lib/libpng16.a zip-1.12.1/lib/libzip.a
iconv/lib/libiconv.a zlib/lib/libz.a sqlite-amalgamation-3550000/libsqlite3.a
openssl-3.5.10/libssl.a openssl-3.5.10/libcrypto.a
freetype-2.15.0/libfreetype.a phc-winner-argon2-20190702/libargon2.a
gmp-6.3.0/.libs/libgmp.a icu/source/libicu.a
""".split()

# Options corresponding to the selected config.m4 branches. No Redis session,
# LZF or network backend. SO_KEEPALIVE is needed to compile the socket code.
FLAGS = {
    "ds": ["-include", RECIPES / "ds.h"],
    "msgpack": ["-include", RECIPES / "pg.h"],
    "igbinary": ["-include", RECIPES / "pg.h", "-DHAVE_IGBINARY=1"],
    "redis": ["-DSO_KEEPALIVE=9", "-DHAVE_REDIS_JSON=1", "-I" + str(PHP / "ext")],
    "brotli": ["-DUSE_BROTLI_BUNDLED=1", "-DUSE_BROTLI_DICTIONARY=1"],
}


def packages():
    for line in (RECIPES / "packages.sha256").read_text().splitlines():
        digest, filename = line.split()
        name = filename.split("-")[0]
        yield name, SOURCES / name / Path(filename).stem, filename, digest


def fetch():
    SOURCES.mkdir(parents=True, exist_ok=True)
    for name, directory, filename, digest in packages():
        archive = SOURCES / filename
        if not archive.exists():
            with urlopen("https://pecl.php.net/get/" + filename, timeout=90) as response:
                data = response.read()
            if sha256(data).hexdigest() != digest:
                raise ValueError("unexpected PECL download: " + filename)
            archive.write_bytes(data)
        if sha256(archive.read_bytes()).hexdigest() != digest:
            raise ValueError("corrupt PECL archive: " + filename)
        if directory.parent.exists():
            shutil.rmtree(directory.parent)
        with tarfile.open(archive) as source:
            source.extractall(directory.parent, filter="data")
        if not (directory / "config.m4").is_file():
            raise ValueError("unexpected package layout: " + name)


def verify_sources():
    """Compare extracted sources and fixtures byte-for-byte after compilation."""
    for name, directory, filename, digest in packages():
        archive = SOURCES / filename
        if sha256(archive.read_bytes()).hexdigest() != digest:
            raise ValueError("corrupt PECL archive: " + filename)
        remaining = {path for path in directory.rglob("*") if path.is_file()}
        with tarfile.open(archive) as source:
            for member in source:
                if not member.isfile() or not member.name.startswith(directory.name + "/"):
                    continue
                path = directory.parent / member.name
                if source.extractfile(member).read() != path.read_bytes():
                    raise ValueError("modified PECL file: " + member.name)
                # The Brotli archive lists some identical fixtures twice.
                remaining.discard(path)
        if remaining:
            raise ValueError(f"unexpected files in {name}: {remaining}")
        print("Verified original files:", filename)


def registration(names):
    # Compile a separate copy of PHP's generated registration unit. Linking
    # it ahead of libphp.a leaves the original archive and source untouched.
    src = (PHP / "main/internal_functions.c").read_text()
    decl = "static zend_module_entry"
    last = "return php_register_extensions(php_builtin_extensions, EXTCOUNT);"
    if src.count(decl) != 1 or src.count(last) != 1:
        raise ValueError("unexpected PHP registration unit")
    exports = "".join(f"extern zend_module_entry {n}_module_entry;\n" for n in names)
    table = "".join(f"&{n}_module_entry,\n" for n in names)
    path = OUT / "register.c"
    header = (RECIPES / "sdk.h").read_text()
    register = """
    if (php_register_extensions(php_builtin_extensions, EXTCOUNT) != SUCCESS) return FAILURE;
    zend_module_entry *optional[] = {
    """ + table + """
        NULL
    };
    return gphp_register_extensions(optional);
    """
    path.write_text(src.replace(decl, exports + header + decl).replace(last, register))
    return path


def build():
    OUT.mkdir(exist_ok=True)
    steps = json.loads((HOST / "build.json").read_text())["steps"]
    args = next(x["args"] for x in steps if "main/internal_functions.c" in x.get("args", []))
    if args[-4:] != ["-c", "main/internal_functions.c", "-o", "main/internal_functions.o"]:
        raise ValueError("unexpected Wasmify flags")
    dirs = {name: directory for name, directory, _, _ in packages()}

    def compile_unit(unit):
        name, path = unit
        directory = dirs.get(name, OUT)
        obj = OUT / (name + "-" + path.parent.name + "-" + path.stem + ".o")
        subprocess.run([
            SDK / "clang", *args[:-4], "-Oz", f"-ffile-prefix-map={CACHE}=wasmify",
            "-I" + str(directory), "-I" + str(directory / "brotli/c/include"),
            *FLAGS.get(name, []), "-c", path, "-o", obj,
        ], cwd=PHP, check=True)
        return obj

    units = []
    for name, directory in dirs.items():
        files = directory.glob("*.c") if name == "redis" else directory.rglob("*.c")
        units.extend((name, path) for path in sorted(files))
    with ThreadPoolExecutor(6) as pool:
        objects = list(pool.map(compile_unit, units))
    build_dir = HOST / ".wasmify/wasm-build"
    subprocess.run([
        SDK / "clang++", "-mexec-model=reactor", "-Oz",
        "-Wl,--export=wasm_alloc,--export=wasm_free,--export=wasm_init,"
        "--export=_initialize,--gc-sections,--strip-all,-z,stack-size=8388608",
        *sorted((build_dir / "obj").glob("*.o")),
        compile_unit(("", ROOT / "document.c")),
        compile_unit(("", registration(dirs))), *objects, build_dir / "lib/php-src/libphp.a",
        *(CACHE / x for x in LIBRARIES), "-lc++", "-lc++abi",
        "-lwasi-emulated-signal", "-lwasi-emulated-process-clocks", "-lwasi-emulated-mman",
        "-lwasi-emulated-getpid", "-lsetjmp", "-lc-printscan-long-double",
        "-o", OUT / "linked.wasm",
    ], check=True)
    verify_sources()
    print(f"Linked {len(objects)} translation units from {', '.join(dirs)}")


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--fetch-only"]):
        sys.exit("usage: python3 pecl/build.py [--fetch-only]")
    fetch()
    if len(sys.argv) == 1:
        build()
