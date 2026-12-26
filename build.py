"""Prepare the pinned Playground SAPI for Wasmify's Binaryen pass."""
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen
import subprocess

revision = "ac012dee580d831af344d0c2288d9aeb80fab145"
cache = Path(".wasmify")
cache.mkdir(exist_ok=True)


def fetch(path, dest, digest):
    if not dest.exists() or sha256(dest.read_bytes()).hexdigest() != digest:
        url = f"https://raw.githubusercontent.com/glassmonkey/php-playground/{revision}/{path}"
        with urlopen(url, timeout=90) as response:
            data = response.read()
        if sha256(data).hexdigest() != digest:
            raise ValueError(f"checksum mismatch for {path}")
        dest.write_bytes(data)
    return dest.read_bytes()


fetch("src/wasm-assets/php-8.6.js", Path("loader.mjs"),
      "38796aa48236e5d151a1307650afcf875a1183a48fdbb21fb97fd96720dbc106")
data = fetch("assets/php-8.6.wasm", cache / "input.wasm",
             "e3b84e2fd58a7e3098d43ceed447ea35012a9416e3b1cad0b827a7e321cc89e1")

# One memory with explicit limits, in units of 64 KiB. Match the complete
# section including id and payload length, only on the verified input.
old = bytes.fromhex("05 08 01 01 80 80 01 80 80 02")  # 16384..32768 pages
new = bytes.fromhex("05 06 01 01 80 08 80 20")        # 1024..4096 pages
if data.count(old) != 1:
    raise ValueError("unexpected memory section")
source = cache / "php.wasm"
source.write_bytes(data.replace(old, new))
output = cache / "optimized.wasm"
subprocess.run([cache / "wasmify", "optimize", "--input", source, "--output", output], check=True)
output.replace("php.wasm")
