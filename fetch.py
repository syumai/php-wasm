"""Restore missing prebuilt files without overwriting local builds."""

import argparse
import hashlib
from pathlib import Path
import subprocess
import tarfile
import tempfile

RELEASE = "https://github.com/syumai/php-wasm/releases/download"
TAGS = {"wasi": "php-8.6.1-2", "browser": "php-8.6.1-1"}
FILES = {"wasi": ["php-wasi.wasm"], "browser": ["php.wasm", "loader.mjs"]}


def fetch(target):
    missing = [name for name in FILES[target] if not Path(name).exists()]
    if not missing:
        return
    digests = {
        line.split()[1]: line.split()[0]
        for line in Path("release.sha256").read_text().splitlines()
    }
    with tempfile.TemporaryDirectory(dir=".") as tmp:
        archive = Path(tmp) / f"php-{target}.tar.gz"
        subprocess.run(
            [
                "curl",
                "-fsSL",
                "--retry",
                "3",
                "-o",
                archive,
                f"{RELEASE}/{TAGS[target]}/{archive.name}",
            ],
            check=True,
        )
        if hashlib.sha256(archive.read_bytes()).hexdigest() != digests[archive.name]:
            raise ValueError(f"checksum mismatch for {archive.name}")
        with tarfile.open(archive) as tar:
            for name in missing:
                member = tar.getmember(name)
                if not member.isfile():
                    raise ValueError(name)
                data = tar.extractfile(member).read()
                if hashlib.sha256(data).hexdigest() != digests[name]:
                    raise ValueError(f"checksum mismatch for {name}")
                with open(name, "xb") as out:
                    out.write(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("targets", nargs="+", choices=FILES)
    for target in parser.parse_args().targets:
        fetch(target)
