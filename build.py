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


fetch("src/wasm-assets/php-8.5.js", Path("loader.mjs"),
      "a98cd1dae99293828f1e520a2badceb7f497b4d7cc7fdef580edfa6ea9a127ea")
data = fetch("assets/php-8.5.wasm", cache / "input.wasm",
             "a2acd696e5ae63f81862f32a00ed465444dec972f25882e422967a9afd31bef3")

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
