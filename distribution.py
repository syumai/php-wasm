"""Create separate notices for the two targets or bundle WASI source inputs."""
import argparse
from pathlib import Path
import subprocess
import tarfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("target", choices=["wasi", "browser", "sources"])
target = parser.parse_args().target
out = Path("build")
out.mkdir(exist_ok=True)
if target == "sources":
    subprocess.run(["shasum", "-a", "256", "-c", "source-archives.sha256"], check=True)
    subprocess.run(["git", "diff", "--quiet", "HEAD", "--"], check=True)
    archive = out / "php-wasi-sources.tar.gz"
    subprocess.run(["git", "archive", "--format=tar", "-o", str(out / "recipe.tar"),
                    "HEAD", "--", ".", ":!*.wasm", ":!loader.mjs"], check=True)
    with tarfile.open(archive, "w:gz", compresslevel=1) as tar:
        tar.add(out / "recipe.tar", "recipe.tar")
        for row in Path("source-archives.sha256").read_text().splitlines():
            name = row.split()[1]
            tar.add(name, name, recursive=False)
    print(archive)
else:
    if target == "wasi":
        files = [Path("NOTICE.runtime.txt"), Path("DISTRIBUTION.md")]
        files += sorted(p for p in Path(".").glob("LICENSE.*") if p.name != "LICENSE.playground")
    else:
        files = [Path("browser-notices/NOTICE.txt"), Path("DISTRIBUTION.md")]
        files += [Path("LICENSE." + name) for name in
                  "playground php libmbfl libbcmath lgpl2 lexbor libavifinfo uriparser compiler-rt".split()]
        files += sorted(Path("browser-notices").glob("LICENSE.*"))
    files.extend([Path("LICENSE"), Path("NOTICE.php.txt")])
    dest = out / (target + "-notices.txt")
    with dest.open("wb") as f:
        for p in files:
            f.write(f"===== {p} =====\n".encode() + p.read_bytes() + b"\n")
    print(dest)
