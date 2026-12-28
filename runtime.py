"""Sync or verify the independent phpwasm2go module after generation."""

import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile

from distribution import OUT, notices, original

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("command", choices=["sync", "verify"])
parser.add_argument("module", type=Path)
args = parser.parse_args()
module = args.module.resolve()
module_name = (module / "go.mod").read_text().splitlines()[0]
if module_name != "module github.com/syumai/phpwasm2go":
    parser.error("expected a phpwasm2go checkout")
root = OUT / "internal/internal/wasm2go"
if (
    not (root / "data.bin.gz").is_file()
    or b"github.com/syumai/phpwasm2go/base" not in (root / "wasm2go.go").read_bytes()
):
    parser.error("run make generate first")

with tempfile.TemporaryDirectory() as tmp:
    stage = Path(tmp)
    license_file = stage / "LICENSE"
    license_file.write_text("""PHP 8.6.1 translated to Go

The generated interpreter and initial memory image derive from PHP and
Zend and include third-party extensions and libraries. The PHP and Zend
license follows below. See THIRD_PARTY_NOTICES for all component terms
and attributions, including GNU MP, libmbfl and libbcmath. Original
php-wasm packaging and build contributions use the MIT license reproduced
there. Review the source and relinking requirements before distribution.

""" + original(Path("LICENSE.php")).read_text())
    with (stage / "THIRD_PARTY_NOTICES").open("wb") as f:
        for path in notices("wasm2go"):
            f.write(
                f"===== {path} =====\n".encode() + original(path).read_bytes() + b"\n"
            )
    digest = hashlib.sha256(Path("php-wasi.wasm").read_bytes()).hexdigest()
    (stage / "php-wasi.sha256").write_text(digest + "  php-wasi.wasm\n")
    files = {p.relative_to(root): p for p in root.rglob("*") if p.is_file()}
    files.update({Path(p.name): p for p in stage.iterdir()})
    # Only remove obsolete files previously recorded in the generated manifest.
    manifest = module / "generated.sha256"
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
    if args.command == "verify":
        if manifest.read_text() != checks:
            raise SystemExit("generated manifest differs from php-wasm")
        subprocess.run(
            ["shasum", "-a", "256", "-c", "generated.sha256"],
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
