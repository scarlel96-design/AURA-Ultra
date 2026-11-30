"""Audit-only test of future locked snapshot inputs; no Gradle or trust changes."""
import hashlib
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

# In the audit branch, use the existing production copy helper unchanged.
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools"))
from committed_build_inputs import clean_commit, copy_committed_inputs, git

FILES = ("settings.gradle.kts", "build.gradle.kts", "gradle.properties",
         "gradlew", "gradlew.bat", "apps/watchface/build.gradle.kts")
DIRS = ("gradle", "compatibility", "tools", "assets", "design-system", "apps/watchface/src")
# Synthetic examples only. Real approved lock paths must come from F03.
TRUST = ("gradle/verification-metadata.xml", "gradle.lockfile",
         "apps/watchface/gradle.lockfile")


def pinned_hashes(root, commit, paths):
    return {p: hashlib.sha256(git(root, "show", f"{commit}:{p}")).hexdigest()
            for p in paths}


def check_snapshot(root, expected):
    """Check explicit externally pinned paths in an exclusive private directory."""
    for name, digest in expected.items():
        parts = name.split("/")
        if any(p in ("", ".", "..") or "\\" in p or ":" in p for p in parts):
            raise ValueError("Invalid path: " + name)
        target = root
        for i, part in enumerate(parts):
            target = target / part
            try:
                info = target.lstat()
            except FileNotFoundError as exc:
                raise ValueError("Missing input: " + name) from exc
            required = stat.S_ISREG if i == len(parts)-1 else stat.S_ISDIR
            if not required(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                raise ValueError("Non-regular path: " + name)
        if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            raise ValueError("Digest mismatch: " + name)


class SnapshotProbe(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "repo"
        self.root.mkdir()
        self.dest = Path(tmp.name) / "snapshot"
        self.dest.mkdir()
        git(self.root, "init", "-q")
        for key, value in (("user.name", "Audit"), ("user.email", "audit@example.invalid"),
                           ("commit.gpgsign", "false"), ("core.autocrlf", "false")):
            git(self.root, "config", key, value)
        for p in FILES + tuple(d + "/fixture.txt" for d in DIRS) + TRUST:
            f = self.root / p
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes((p + "\n").encode())
        git(self.root, "add", ".")
        git(self.root, "commit", "-qm", "synthetic inputs")
        self.commit = clean_commit(self.root)
        self.expected = pinned_hashes(self.root, self.commit, TRUST)

    def copy(self, include_locks=True):
        files = FILES + TRUST if include_locks else FILES
        return copy_committed_inputs(self.root, self.dest, self.commit, files, DIRS)

    def test_current_selection_omits_two_locks(self):
        self.copy(False)
        self.assertTrue((self.dest / TRUST[0]).is_file())
        self.assertFalse((self.dest / TRUST[1]).exists())
        self.assertFalse((self.dest / TRUST[2]).exists())
        with self.assertRaisesRegex(ValueError, "Missing input"):
            check_snapshot(self.dest, self.expected)

    def test_explicit_selection(self):
        self.copy()
        check_snapshot(self.dest, self.expected)

    def test_missing_metadata(self):
        self.copy()
        (self.dest / TRUST[0]).unlink()
        with self.assertRaisesRegex(ValueError, "Missing input"):
            check_snapshot(self.dest, self.expected)

    def test_modified_lock(self):
        self.copy()
        (self.dest / TRUST[1]).write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "Digest mismatch"):
            check_snapshot(self.dest, self.expected)

    def test_dirty_lock(self):
        (self.root / TRUST[1]).write_bytes(b"dirty")
        with self.assertRaisesRegex(ValueError, "Tracked worktree"):
            clean_commit(self.root)

    def test_hidden_index(self):
        git(self.root, "update-index", "--assume-unchanged", TRUST[1])
        with self.assertRaisesRegex(ValueError, "Unsupported Git index flags"):
            clean_commit(self.root)

    def test_skip_worktree(self):
        git(self.root, "update-index", "--skip-worktree", TRUST[2])
        with self.assertRaisesRegex(ValueError, "Unsupported Git index flags"):
            clean_commit(self.root)

    def test_untracked_not_copied(self):
        (self.root / "gradle/extra.lockfile").write_bytes(b"untracked")
        self.copy()
        check_snapshot(self.dest, self.expected)
        self.assertFalse((self.dest / "gradle/extra.lockfile").exists())

    def test_missing_committed_lock(self):
        git(self.root, "rm", TRUST[2])
        git(self.root, "commit", "-qm", "remove lock")
        self.commit = clean_commit(self.root)
        with self.assertRaisesRegex(ValueError, "Incomplete committed"):
            self.copy()
        self.assertEqual(list(self.dest.iterdir()), [])

    @unittest.skipIf(os.name == "nt", "Symlink privilege varies on Windows")
    def test_symlink_rejected(self):
        self.copy()
        path = self.dest / TRUST[1]
        path.unlink()
        path.symlink_to(self.root / TRUST[1])
        with self.assertRaisesRegex(ValueError, "Non-regular path"):
            check_snapshot(self.dest, self.expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
