"""Pack wasm2go's initial memory image. Fail on an unknown generator layout."""
import gzip
from pathlib import Path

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
with image.with_suffix(".bin.gz").open("wb") as dst:
    with gzip.GzipFile(filename="", mode="wb", fileobj=dst, mtime=0) as packed:
        packed.write(image.read_bytes())
main.write_text(source)
image.unlink()
(root / "image.go").write_bytes(Path("image.go.in").read_bytes())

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
    if max(map(len, pure.read_bytes().split(b"\nfunc "))) < 100_000:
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
