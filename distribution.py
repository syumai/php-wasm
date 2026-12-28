"""Bundle each PHP target with its own license texts and checksums."""

import argparse
import hashlib
from pathlib import Path
import subprocess
import tarfile
import tempfile

OUT = Path("build")
COMMON = "php libmbfl libbcmath lgpl2 lexbor libavifinfo uriparser compiler-rt"
WASI = "argon2 freetype gmp gpl3 icu libcxx libcxxabi libiconv libmagic libpng libxml2 libzip openssl wasi-libc wasmify zlib"
BROWSER = "emscripten libpng libxml2 libzip openssl zlib"


def original(path):
    if path.parent == Path(".") and path.name.startswith(("LICENSE.", "NOTICE.")):
        return Path("distribution/licenses") / path
    return path


def notices(target):
    files = [Path("LICENSE"), Path("NOTICE.php.txt"), Path("DISTRIBUTION.md")]
    files += [Path("LICENSE." + name) for name in COMMON.split()]
    if target == "browser":
        files += [Path("LICENSE.playground"), Path("browser-notices/NOTICE.txt")]
        files += [Path("browser-notices/LICENSE." + name) for name in BROWSER.split()]
    else:
        files.append(Path("NOTICE.runtime.txt"))
        files += [Path("LICENSE." + name) for name in WASI.split()]
        if target == "wasm2go":
            files.extend([Path("LICENSE.wasm2go"), Path("LICENSE.golang")])
    return files


def bundle_files(target):
    files = {"LICENSE": Path("distribution") / target / "LICENSE"}
    for path in notices(target):
        files["LICENSE.MIT" if path.name == "LICENSE" else str(path)] = original(path)
    if target == "wasm2go":
        root = OUT / "internal"
        for required in (
            "php.go",
            "internal/wasm2go/data.bin.gz",
            "internal/wasm2go/base/base.go",
            "internal/wasm2go/p0/p0.go",
        ):
            if not (root / required).is_file():
                raise SystemExit(
                    "Run make generate before packaging the Go translation"
                )
        for path in sorted(root.rglob("*")):
            if path.suffix in (".go", ".s", ".gz") and path.is_file():
                files[str(path.relative_to(OUT))] = path
    else:
        names = (
            ("php-wasi.wasm", "wasi.mjs")
            if target == "wasi"
            else ("php.wasm", "php.mjs", "loader.mjs")
        )
        files.update({name: Path(name) for name in names})
    return files


def bundle(target):
    stem = "php-" + target
    archive = OUT / (stem + ".tar.gz")
    manifest = OUT / (stem + ".sha256")
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        staged = Path(tmp) / archive.name
        sums = Path(tmp) / manifest.name
        with tarfile.open(staged, "w:gz", compresslevel=1) as tar, sums.open("w") as f:
            for name, path in bundle_files(target).items():
                if not path.is_file() or path.is_symlink():
                    raise ValueError(f"Expected a regular file: {path}")
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                f.write(f"{digest}  {name}\n")
                tar.add(path, arcname=name, recursive=False)
            f.flush()
            tar.add(sums, arcname=manifest.name)
        staged.replace(archive)
        sums.replace(manifest)
    print(archive, manifest)


def sources():
    subprocess.run(["shasum", "-a", "256", "-c", "source-archives.sha256"], check=True)
    subprocess.run(["git", "diff", "--quiet", "HEAD", "--"], check=True)
    archive = OUT / "php-wasi-sources.tar.gz"
    subprocess.run(
        [
            "git",
            "archive",
            "--format=tar",
            "-o",
            str(OUT / "recipe.tar"),
            "HEAD",
            "--",
            ".",
            ":!*.wasm",
            ":!loader.mjs",
        ],
        check=True,
    )
    with tarfile.open(archive, "w:gz", compresslevel=1) as tar:
        # Keep the repository names so unpacking recipe.tar preserves these texts.
        for path in notices("wasm2go"):
            tar.add(original(path), arcname=str(path), recursive=False)
        tar.add(OUT / "recipe.tar", "recipe.tar")
        for row in Path("source-archives.sha256").read_text().splitlines():
            name = row.split()[1]
            tar.add(name, name, recursive=False)
    print(archive)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=["wasi", "browser", "wasm2go", "sources"])
    parser.add_argument("--bundle", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    if args.target == "sources":
        sources()
    elif args.bundle:
        bundle(args.target)
    else:
        dest = OUT / (args.target + "-notices.txt")
        with dest.open("wb") as f:
            for path in notices(args.target):
                f.write(
                    f"===== {path} =====\n".encode()
                    + original(path).read_bytes()
                    + b"\n"
                )
        print(dest)


if __name__ == "__main__":
    main()
