import hashlib
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import capture_retained_evidence as capture


class Retention(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.src = self.root / "product-evidence"
        self.src.mkdir(mode=0o700)
        self.out = self.root / "result.tar"
        self.data = {"gradle.log": b"failed build log", "review.json": b"{}", "graphs/graph.json": b"[]",
                     "project/face.apk": b"APK", "trace/session.jsonl": b"{}\n", "cache/group/body.jar": b"JAR"}
        for name, raw in self.data.items():
            path = self.src / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)

    def test_exact_nested_evidence(self):
        digest, _, size = capture.pack(self.src, self.out)
        self.assertEqual(digest, hashlib.sha256(self.out.read_bytes()).hexdigest())
        self.assertEqual(size, sum(map(len, self.data.values())))
        with tarfile.open(self.out) as archive:
            actual = {x.name: archive.extractfile(x).read() for x in archive if x.isfile()}
        self.assertEqual(actual, self.data)

    def test_partial_failure_evidence(self):
        (self.src / "review.json").unlink()
        capture.pack(self.src, self.out)
        with tarfile.open(self.out) as archive:
            self.assertIn("gradle.log", archive.getnames())
            self.assertNotIn("review.json", archive.getnames())

    def test_symlink_denied(self):
        (self.src / "link").symlink_to(self.root)
        with self.assertRaisesRegex(ValueError, "unsupported"):
            capture.pack(self.src, self.out)
        self.assertFalse(self.out.exists())

    def test_hardlink_denied(self):
        (self.src / "alias").hardlink_to(self.src / "gradle.log")
        with self.assertRaisesRegex(ValueError, "unsupported"):
            capture.pack(self.src, self.out)
        self.assertFalse(self.out.exists())

    def test_existing_archive_preserved(self):
        self.out.write_bytes(b"original")
        with self.assertRaisesRegex(ValueError, "already exists"):
            capture.pack(self.src, self.out)
        self.assertEqual(self.out.read_bytes(), b"original")

    def test_writable_entry_denied(self):
        (self.src / "gradle.log").chmod(0o666)
        with self.assertRaisesRegex(ValueError, "uncontrolled"):
            capture.pack(self.src, self.out)
        self.assertFalse(self.out.exists())

    def test_size_limit_denied(self):
        with patch.object(capture, "MAX_BYTES", 1):
            with self.assertRaisesRegex(ValueError, "limit"):
                capture.pack(self.src, self.out)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
