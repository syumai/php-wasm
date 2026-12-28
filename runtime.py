"""Sync or verify the independent phpwasm2go module after generation."""

import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile

from distribution import OUT, notices, original

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("command", choices=["sync", "verify", "release"])
parser.add_argument("module", type=Path, nargs="?")
profile = parser.add_mutually_exclusive_group()
profile.add_argument("--core", action="store_true")
profile.add_argument("--pecl", action="store_true")
args = parser.parse_args()
work = Path(".wasmify/core") if args.core else Path(".")
if args.pecl:
    if args.command == "release":
        parser.error("use sync for the PECL runtime")
    work = Path(".wasmify/pecl-full")
module = args.module.resolve() if args.module else None
if args.command != "release" and (
    not module
    or (module / "go.mod").read_text().splitlines()[0]
    != "module github.com/syumai/phpwasm2go"
):
    parser.error("expected a phpwasm2go checkout")
root = work / OUT / "internal/internal/wasm2go"
if (
    not (root / "data.bin.gz").is_file()
    or b"github.com/syumai/phpwasm2go/base" not in (root / "wasm2go.go").read_bytes()
):
    parser.error("run make generate first")

if args.core and any(root.rglob("*.s")):
    parser.error("unexpected assembly in core translation")

with tempfile.TemporaryDirectory() as tmp:
    stage = Path(tmp)
    license_file = stage / "LICENSE"
    components = notices("wasm2go")
    if args.core:
        components = [Path("LICENSE"), Path("NOTICE.php.txt")]
        components += [Path("LICENSE." + name) for name in
                       "php lexbor libavifinfo uriparser compiler-rt wasi-libc libcxx libcxxabi wasmify wasm2go golang".split()]
        license_file.write_text("""PHP 8.6.1 core translated to Go

This product includes PHP software, freely available from https://www.php.net/.
The core profile uses the WASI adaptations from php-wasm without optional
extensions. See THIRD_PARTY_NOTICES for component licenses and MIT terms
for the original build code. The upstream PHP notices cover the full source tree.

""" + original(Path("LICENSE.php")).read_text())
    else:
        license_file.write_text("""PHP 8.6.1 translated to Go

The generated interpreter and initial memory image derive from PHP and
Zend and include third-party extensions and libraries. The PHP and Zend
license follows below. See THIRD_PARTY_NOTICES for all component terms
and attributions, including GNU MP, libmbfl and libbcmath. Original
php-wasm packaging and build contributions use the MIT license reproduced
there. Review the source and relinking requirements before distribution.

""" + original(Path("LICENSE.php")).read_text())
    with (stage / "THIRD_PARTY_NOTICES").open("wb") as f:
        for path in components:
            f.write(
                f"===== {path} =====\n".encode() + original(path).read_bytes() + b"\n"
            )
        if args.pecl:
            from pecl.build import packages
            f.write(b"\n===== PHP PECL source archives =====\n")
            f.write(Path("pecl/packages.sha256").read_bytes())
            for name, directory, archive, _ in packages():
                terms = ["COPYING", "CREDITS"] if name == "igbinary" else ["LICENSE"]
                if name == "brotli":
                    terms.append("brotli/LICENSE")
                for item in terms:
                    f.write(f"\n===== {archive}/{item} =====\n".encode())
                    f.write((directory / item).read_bytes() + b"\n")
    digest = hashlib.sha256((work / "php-wasi.wasm").read_bytes()).hexdigest()
    (stage / "php-wasi.sha256").write_text(digest + "  php-wasi.wasm\n")
    files = {p.relative_to(root): p for p in root.rglob("*") if p.is_file()}
    if args.core:
        (stage / "profile.go").write_text("package wasm2go\n\n// CoreOnly identifies the interpreter built without optional PHP extensions.\nconst CoreOnly = true\n")
    files.update({Path(p.name): p for p in stage.iterdir()})
    # Only remove obsolete files previously recorded in the generated manifest.
    label = "php_wasm2go.sha256"
    if args.command == "verify" and not (module / label).exists():
        label = "generated.sha256"  # phpwasm2go v0.1.0
    else:
        files[Path("notices.go")] = Path("notices.go.in")
    manifest = (module or stage) / label
    previous = {}
    if manifest.exists():
        for line in manifest.read_text().splitlines():
            checksum, name = line.split("  ", 1)
            if Path(name).is_absolute() or ".." in Path(name).parts:
                parser.error("invalid generated file path")
            previous[Path(name)] = checksum

    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    checks = "".join(f"{sha(files[name])}  {name}\n" for name in sorted(files))
    if args.command == "release":
        if args.core:
            parser.error("use sync for the core runtime")
        import tarfile

        out = OUT / "release"
        out.mkdir(exist_ok=True)
        (out / label).write_text(checks)
        shutil.copyfile(OUT / "internal/php.go", out / "php_wasm2go.go")
        with tarfile.open(out / "php_wasm2go.tar.gz", "w:gz", compresslevel=1) as tar:
            for name, path in sorted(files.items()):
                tar.add(path, arcname=str(name), recursive=False)
        print(f"Packaged {len(files)} files in {out}")
        raise SystemExit(0)
    if args.command == "verify":
        if manifest.read_text() != checks:
            raise SystemExit("generated manifest differs from php-wasm")
        subprocess.run(
            ["shasum", "-a", "256", "-c", label],
            cwd=module,
            stdout=subprocess.DEVNULL,
            check=True,
        )
    else:
        for name in previous.keys() - files.keys():
            path = module / name
            if path.exists() and sha(path) == previous[name]:
                path.unlink()
        for name, source in files.items():
            dest = module / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
        manifest.write_text(checks)
    print(f"{args.command}: {len(files)} generated files in {module}")
