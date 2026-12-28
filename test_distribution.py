"""Keep third-party notices aligned with the files we ship."""

from pathlib import Path
import unittest

from distribution import bundle_files, notices, original


class DistributionTest(unittest.TestCase):
    def test_inventory(self):
        covered = set()
        for target in ("browser", "wasi", "wasm2go"):
            files = notices(target)
            self.assertEqual(len(files), len(set(files)))
            for path in files:
                self.assertTrue(original(path).read_bytes().strip(), str(path))
            covered.update(map(original, files))
        for folder in (
            Path("."),
            Path("distribution/licenses"),
            Path("browser-notices"),
        ):
            for pattern in ("LICENSE*", "NOTICE*"):
                self.assertFalse(set(folder.glob(pattern)) - covered)

    def test_archive_layout(self):
        for target in ("wasi", "browser"):
            files = bundle_files(target)
            self.assertEqual(files["LICENSE.MIT"], Path("LICENSE"))
            self.assertEqual(
                files["LICENSE"], Path("distribution") / target / "LICENSE"
            )
            for name, path in files.items():
                self.assertTrue(path.is_file(), name)
                self.assertFalse(path.is_symlink(), name)
            self.assertIn("php-wasi.wasm" if target == "wasi" else "php.wasm", files)

    def test_target_licenses(self):
        wasi = set(notices("wasi"))
        browser = set(notices("browser"))
        self.assertEqual(
            set(notices("wasm2go")),
            wasi | {Path("LICENSE.wasm2go"), Path("LICENSE.golang")},
        )
        for name in (
            "LICENSE",
            "LICENSE.php",
            "LICENSE.libmbfl",
            "LICENSE.libbcmath",
            "LICENSE.lgpl2",
            "NOTICE.php.txt",
        ):
            self.assertIn(Path(name), wasi & browser)
        for name in (
            "LICENSE.gmp",
            "LICENSE.gpl3",
            "LICENSE.icu",
            "LICENSE.libmagic",
            "LICENSE.libiconv",
            "LICENSE.libzip",
            "NOTICE.runtime.txt",
        ):
            self.assertIn(Path(name), wasi - browser)
        for name in ("LICENSE.playground", "browser-notices/NOTICE.txt"):
            self.assertIn(Path(name), browser - wasi)
        for name in ("openssl", "libpng", "libxml2", "zlib"):
            self.assertIn(Path("LICENSE." + name), wasi - browser)
            self.assertIn(Path("browser-notices/LICENSE." + name), browser - wasi)


if __name__ == "__main__":
    unittest.main()
