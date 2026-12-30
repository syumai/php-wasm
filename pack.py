"""Pack wasm2go's initial memory image. Fail on an unknown generator layout."""
import gzip
import sys
import re
from pathlib import Path

core = "--core" in sys.argv
root = Path("build/internal/internal/wasm2go")
main = root / "wasm2go.go"
image = root / "data.bin"
source = main.read_text()
declaration = "//go:embed data.bin\nvar wasm2goData_data_bin []byte"
initializer = "func initData_0(m *base.Module) {"
if source.count(declaration) != 1 or source.count(initializer) != 1:
    raise ValueError("unexpected wasm2go data layout")

# initData_0 copies the image into the private memory of each module.
# Inflate lazily and only once, including when Run is called concurrently.
source = source.replace(declaration, "//go:embed data.bin.gz\nvar compressedImage []byte")
source = source.replace(initializer, initializer + "\n\twasm2goData_data_bin := initialImage()")
# ICU adds a large read-only data archive. Independent gzip members let
# the Go loader inflate disjoint regions concurrently on the first request.
raw = image.read_bytes()
offsets = [0]
block = 2 << 20
# Python 3.15 changed the default level. Pin it so the image and offsets match CI.
with image.with_suffix(".bin.gz").open("wb") as dst:
    for start in range(0, len(raw), block):
        with gzip.GzipFile(filename="", mode="wb", fileobj=dst, mtime=0, compresslevel=9) as packed:
            packed.write(raw[start:start + block])
        offsets.append(dst.tell())
main.write_text(source)
image.unlink()
loader = Path("image.go.in").read_text()
loader += f"\nconst imageSize = {len(raw)}\nconst imageBlock = {block}\n"
loader += "var imageOffsets = [...]int{" + ", ".join(map(str, offsets)) + "}\n"
(root / "image.go").write_text(loader)

# wasm2go v0.9.1 emits one chain of blank imports, independently of the
# actual calls (//go:linkname). Split it into six chains to bound compiler
# concurrency without serializing all chunks. The root imports every tail.
lanes = 6
prefix = "github.com/syumai/go-php/internal/internal/wasm2go"
count = len(list(root.glob("p[0-9]*")))
if count < lanes:
    raise ValueError("unexpected wasm2go package count")


def dependency(i):
    return f'_ "{prefix}/p{i}"'


for i in range(count):
    chunk = root / f"p{i}"
    pure = chunk / f"p{i}_pure.go"
    # Large functions cost most of the compile time. Assembly wrappers
    # around many small functions instead increase the linked text size.
    if core or max(map(len, pure.read_bytes().split(b"\nfunc "))) < 100_000:
        for pattern in ("*.s", "decls*.go"):
            for path in chunk.glob(pattern):
                path.unlink()
        for path in chunk.glob("*_pure.go"):
            src = path.read_text()
            tag = "//go:build !arm64 && !amd64\n\n"
            if not src.startswith(tag):
                raise ValueError(f"unexpected build constraint in {path}")
            path.write_text(src[len(tag):])

    if i == 0:
        continue
    previous = dependency(i - 1)
    if previous not in (chunk / f"p{i}.go").read_text():
        raise ValueError(f"missing dependency in {chunk}")
    for path in chunk.glob("*.go"):
        src = path.read_text()
        if previous not in src:
            continue
        if i >= lanes:
            src = src.replace(previous, dependency(i - lanes))
        else:
            src = src.replace(f"import {previous}\n", "").replace(f"\t{previous}\n", "")
        path.write_text(src)

tails = "\n\t".join(dependency(i) for i in range(count - lanes, count))
if source.count(dependency(count - 1)) != 1:
    raise ValueError("missing final chunk import")
main.write_text(source.replace(dependency(count - 1), tails))

# Expose ownership transfer and immutable file metadata to the Go host.
(root / "base/php_image.go").write_bytes(Path("memfs.go.in").read_bytes())

# Each reactor has its own function table. Recycle only the allocation,
# clearing its entries before reuse. All element initializers still run.
source = main.read_text()
tables = re.findall(r"m\.T0 = make\(\[\]any, (\d+)\)", source)
release = "func ReleaseMemory(m *base.Module) {\n\tbase.ReleaseMemory(m)"
if not tables or len(set(tables)) != 1 or source.count(release) != 1:
    raise ValueError("unexpected wasm2go function table layout")
size = tables[0]
source = source.replace(f"m.T0 = make([]any, {size})", "m.T0 = functionTables.Get().(*functionTable)[:]")
source = source.replace(release, release + """
	if len(m.T0) == len(functionTable{}) {
		table := (*functionTable)(m.T0)
		m.T0 = nil
		clear(table[:])
		functionTables.Put(table)
	}""")
main.write_text(source + f"""
type functionTable [{size}]any

var functionTables = sync.Pool{{New: func() any {{ return new(functionTable) }}}}
""")

# The scanner, parser and compiler are hot on every uncached WordPress
# request. Let the arm64 Go 1.27+ compiler optimize these chunks at build
# time. Keep precompiled code for older, slower compiler versions.
# The upload-enabled reactor adds two functions before the scanner.
# Retain the previous layout for the pinned prebuilt WASI release.
hot = []
if not core and "--pecl" not in sys.argv:
    offset = 2 if "func Fn674(" in (root / "p3/p3_pure.go").read_text() else 0
    hot = [(3, 672 + offset), (16, 648 + offset), (25, 4883 + offset)]
for i, fn in hot:
    chunk = root / f"p{i}"
    if f"func Fn{fn}(" not in (chunk / f"p{i}_pure.go").read_text():
        raise ValueError(f"check the PHP hot functions in {chunk}")
    for path, tag, new_tag in [
        (chunk / "arm64.s", "arm64", "arm64 && !go1.27"),
        (chunk / "decls_arm64.go", "arm64", "arm64 && !go1.27"),
        (chunk / "decls.go", "amd64 || arm64", "amd64 || (arm64 && !go1.27)"),
        (chunk / "alias_pure.go", "!arm64 && !amd64", "!amd64 && (!arm64 || go1.27)"),
        (chunk / f"p{i}_pure.go", "!arm64 && !amd64", "!amd64 && (!arm64 || go1.27)"),
    ]:
        src = path.read_text()
        if not src.startswith(f"//go:build {tag}\n"):
            raise ValueError(f"unexpected build constraint in {path}")
        path.write_text(f"//go:build {new_tag}\n" + src.split("\n", 1)[1])

# The generator uses a staging import path with a hyphen (see Makefile).
# This selects Go forwarders for cross-package calls. Direct ABI0 assembly
# calls cannot target the chunks converted to pure Go by this packer.
runtime = b"github.com/syumai/phpwasm2go"
for path in root.parent.parent.rglob("*.go"):
    data = path.read_bytes()
    if prefix.encode() in data:
        path.write_bytes(data.replace(prefix.encode(), runtime))

if "--pecl" in sys.argv:
    # Keep the standard runtime's constructors. Bind the synchronous import
    # on each instance before _initialize, without changing the module layout.
    source = main.read_text()
    for before, after, expected in [
        (", gphp base.GphpImports", "", 4),
        ("func New(gphp base.GphpImports)", "func New()", 1),
        ("Gphp: gphp,", "Gphp: base.NativeHandler(nil),", 3),
        ("NewWithWASIReserve(wasi_snapshot_preview1, gphp, ", "NewWithWASIReserve(wasi_snapshot_preview1, ", 1),
        ("NewWithWASI(base.NewWASI(base.WASIConfig{}), gphp)", "NewWithWASI(base.NewWASI(base.WASIConfig{}))", 1),
    ]:
        if source.count(before) != expected:
            raise ValueError(f"unexpected native import constructor: {before}")
        source = source.replace(before, after)
    main.write_text(source)
    (root / "base/sdk.go").write_text("""package base

// NativeHandler borrows the current memory only for the synchronous import.
type NativeHandler func([]byte, uint32) int32

func (f NativeHandler) Invoke(m *Module, frame int32) int32 {
	if f == nil {
		return -1
	}
	return f(m.Memory[:len(m.Memory):len(m.Memory)], uint32(frame))
}

func (m *Module) SetNativeHandler(f func([]byte, uint32) int32) {
	m.Gphp = NativeHandler(f)
}
""")
