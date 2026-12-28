"""Run self-contained upstream PHPT cases in a single packaged gphp application."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import re
import shutil
import subprocess
import tempfile

from build import packages, verify_sources

# Common php-src run-tests placeholders. Leave regex blocks and unsupported
# PHPT sections out of the selected subset rather than approximating them.
patterns = {
    b"%s": rb"[^\r\n]+", b"%S": rb"[^\r\n]*", b"%d": rb"[0-9]+",
    b"%i": rb"[+-]?[0-9]+", b"%x": rb"[0-9a-fA-F]+", b"%c": rb".",
    b"%e": rb"/", b"%a": rb".+", b"%A": rb".*", b"%w": rb"\s*",
    b"%f": rb"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?", b"%%": b"%",
}


# Only settings that can be changed before loading the test script.
def settings(data):
    result = {}
    for line in data.decode().splitlines():
        if not line.strip() or line.lstrip().startswith(";"):
            continue
        key, _, value = map(str.strip, line.partition("="))
        if key == "error_reporting":
            if value not in ("E_ALL", "E_ALL & ~E_DEPRECATED"):
                return None
        elif key not in ("date.timezone", "igbinary.compact_strings", "session.serialize_handler",
                         "msgpack.php_only", "msgpack.use_str8_serialization",
                         "unserialize_callback_func", "pcre.jit"):
            return None
        result[key] = value
    return result


def run_case(case):
    name, fields = case
    seeds = range(4) if name.startswith("msgpack/") and b"rand(" in fields[b"FILE"] else [1]
    for seed in seeds:
        status, detail = run_once(name, fields, seed)
        if status != "passed":
            return status, f"seed={seed} {detail}"
    return "passed", ""


def run_once(name, fields, seed):
    def run(section):
        return subprocess.run([binary, name + (".php" if section == "file" else ".skip.php"),
                               json.dumps(settings(fields.get(b"INI", b""))), str(seed)],
                              cwd=work, capture_output=True, timeout=40)

    if fields.get(b"SKIPIF", b"").strip():
        result = run("skip")
        if result.returncode or result.stderr:
            return "failed", "SKIPIF: " + repr(result.stderr[:180])
        if result.stdout.strip().lower().startswith(b"skip"):
            return "skipped", repr(result.stdout[:160])
        if result.stdout.strip():
            return "failed", "unexpected SKIPIF " + repr(result.stdout[:160])
    result = run("file")
    expected = fields.get(b"EXPECT", fields.get(b"EXPECTF")).strip().replace(b"\r\n", b"\n")
    actual = result.stdout.strip().replace(b"\r\n", b"\n")
    if b"EXPECTF" in fields:
        pattern = b"".join(patterns.get(p, re.escape(p)) for p in re.split(rb"(%.)", expected))
        matches = re.fullmatch(pattern, actual, re.DOTALL)
    else:
        matches = actual == expected
    if matches and not result.returncode and not result.stderr:
        return "passed", ""
    offset = next((i for i, (a, b) in enumerate(zip(actual, expected)) if a != b),
                  min(len(actual), len(expected)))
    start = max(0, offset - 32)
    return "failed", repr((result.returncode, result.stderr[:160], offset,
                           actual[start:start + 180], expected[start:start + 180]))


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("gphp", type=Path)
parser.add_argument("--local-runtime", action="store_true", help="use GPHP_RUNTIME_DIR instead of -pecl")
parser.add_argument("--check-baseline", action="store_true", help="require the recorded failures and skips")
args = parser.parse_args()
verify_sources()
baseline = Path(__file__).with_name("baseline.txt")
observed = []
with tempfile.TemporaryDirectory() as temp:
    work = Path(temp)
    app = work / "app"
    app.mkdir()
    binary = work / "suite"
    (app / "index.php").write_text("""<?php
ini_set('display_errors', '1');
ini_set('log_errors', '0');
foreach (json_decode($argv[2], true) as $key => $value) {
    if ($key === 'error_reporting') {
        error_reporting($value === 'E_ALL' ? E_ALL : E_ALL & ~E_DEPRECATED);
    } elseif ($key === 'pcre.jit' && $value === '0' && !PCRE_JIT_SUPPORT) {
        continue;
    } elseif (ini_set($key, $value) === false) {
        throw new RuntimeException($key);
    }
}
$script = __DIR__ . '/' . $argv[1];
mt_srand((int) $argv[3]); // Reproduce msgpack's randomized input chunk boundaries.
$argv = $_SERVER['argv'] = [$script];
$argc = $_SERVER['argc'] = 1;
unset($key, $value);
chdir(dirname($script));
require $script;
""")
    cases = []
    totals = {}
    for name, src, _, _ in packages():
        if name not in ("igbinary", "msgpack", "brotli", "redis"):
            continue
        tests = app / name
        shutil.copytree(src / "tests", tests)
        totals[name] = Counter()
        if name == "redis":
            script = tests / "cluster.php"
            script.write_text("""<?php
define('PHPREDIS_TESTRUN', true);
require __DIR__ . '/RedisTest.php';
(new Redis_Test('localhost', 6379, null))->testUninitializedCluster();
echo 'ok';
""")
            cases.append(("redis/cluster", {b"EXPECT": b"ok"}))
            continue
        for path in sorted(tests.rglob("*.phpt")):
            parts = re.split(rb"^--([A-Z_]+)--\r?\n", path.read_bytes(), flags=re.M)
            fields = dict(zip(parts[1::2], parts[2::2]))
            if (set(fields) - {b"TEST", b"INI", b"FILE", b"SKIPIF", b"EXPECT", b"EXPECTF"}
                    or settings(fields.get(b"INI", b"")) is None
                    or b"FILE" not in fields or not ({b"EXPECT", b"EXPECTF"} & fields.keys())
                    or b"%r" in fields.get(b"EXPECTF", b"")):
                totals[name]["out of scope"] += 1
                continue
            path.with_suffix(".php").write_bytes(fields[b"FILE"])
            path.with_suffix(".skip.php").write_bytes(fields.get(b"SKIPIF", b""))
            cases.append((str(path.relative_to(app).with_suffix("")), fields))
    observed.append(f"selected {len(cases)}")
    flags = [] if args.local_runtime else ["-pecl"]
    subprocess.run([args.gphp.resolve(), "build", *flags, "-o", binary, app / "index.php"], check=True)
    with ThreadPoolExecutor(3) as pool:
        for (name, _), (status, detail) in zip(cases, pool.map(run_case, cases)):
            totals[name.split("/")[0]][status] += 1
            if status != "passed":
                observed.append(f"{name} {status}")
                print(name, status, detail, flush=True)
    for name, stats in totals.items():
        print(name, dict(stats))
    if args.check_baseline:
        expected = set(baseline.read_text().splitlines())
        for change in sorted(expected ^ set(observed)):
            print("new" if change in observed else "removed", change)
        if expected != set(observed):
            raise SystemExit(1)
    if any(not t["passed"] or (t["failed"] and not args.check_baseline) for t in totals.values()):
        raise SystemExit(1)
