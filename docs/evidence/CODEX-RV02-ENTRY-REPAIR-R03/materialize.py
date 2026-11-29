"""Create an isolated RV02 composite from exact Git blobs."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args])


def manifest(rows, root):
    for row in rows:
        data = (root / row["path"]).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != row["sha256"]:
            raise ValueError(f"changed bytes: {row['path']}")
        if os.name != "nt":
            actual_executable = bool((root / row["path"]).stat().st_mode & 0o111)
            if actual_executable != (row["mode"] == "100755"):
                raise ValueError(f"changed mode: {row['path']}")
    print(f"verified {len(rows)} tracked files")


def materialize(repo, source, domain, root, output):
    if git(repo, "rev-parse", f"{domain}:modules/domain").decode().strip() != "4b151ff2e29d54086e316c15e42f1e91d188c716":
        raise ValueError("Domain tree mismatch")
    root.mkdir()
    rows = []
    selectors = (
        (source, ["gradlew", "gradlew.bat", "gradle/wrapper", "modules/intelligence"]),
        (domain, ["modules/domain"]),
    )
    for ref, paths in selectors:
        listing = git(repo, "ls-tree", "-r", "-z", ref, "--", *paths)
        for entry in listing.split(b"\0"):
            if not entry:
                continue
            details, encoded_path = entry.split(b"\t")
            mode, kind, blob = details.decode().split()
            path = encoded_path.decode()
            if kind != "blob" or mode not in {"100644", "100755"}:
                raise ValueError(f"unexpected Git entry: {path}")
            data = git(repo, "cat-file", "blob", blob)
            header = f"blob {len(data)}\0".encode()
            if hashlib.sha1(header + data).hexdigest() != blob:
                raise ValueError(f"blob mismatch: {path}")
            file = root / path
            if not file.resolve().is_relative_to(root.resolve()):
                raise ValueError(f"path outside composite: {path}")
            file.parent.mkdir(parents=True, exist_ok=True)
            with file.open("xb") as stream:
                stream.write(data)
            if os.name != "nt":
                file.chmod(0o755 if mode == "100755" else 0o644)
            rows.append({"path": path, "mode": mode, "blob": blob, "sha256": hashlib.sha256(data).hexdigest()})
    output.write_text(json.dumps(sorted(rows, key=lambda row: row["path"]), indent=2) + "\n", encoding="utf-8")
    manifest(rows, root)


if __name__ == "__main__":
    if sys.argv[1] == "verify":
        manifest(json.loads(Path(sys.argv[3]).read_text(encoding="utf-8")), Path(sys.argv[2]))
    else:
        _, repo, source, domain, root, output = sys.argv
        materialize(Path(repo), source, domain, Path(root), Path(output))
