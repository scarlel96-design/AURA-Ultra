"""Package the root-controlled retained product evidence. Do not launch Gradle."""

import hashlib
import os
from pathlib import Path
import stat
import sys
import tarfile

MAX_FILES = 4096
MAX_BYTES = 4 * 1024**3


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def pack(source, target):
    require(os.geteuid() == 0, "root-controlled evidence is required")
    require(source.is_absolute() and source.resolve(strict=True) == source, "invalid source path")
    require(target.is_absolute() and target.parent.resolve(strict=True) == target.parent, "invalid target path")
    require(not target.is_relative_to(source), "target is inside evidence")
    require(target.parent.stat().st_uid == 0 and not target.parent.stat().st_mode & 0o022,
            "target parent is not root-controlled")
    require(source.is_dir() and source.stat().st_uid == 0 and not source.stat().st_mode & 0o022,
            "source is not root-controlled")
    entries = []
    total = 0
    def walk_error(error):
        raise error

    for directory, dirs, files in os.walk(source, followlinks=False, onerror=walk_error):
        for name in sorted(dirs + files):
            path = Path(directory) / name
            info = path.lstat()
            require(stat.S_ISDIR(info.st_mode) or (stat.S_ISREG(info.st_mode) and info.st_nlink == 1),
                    "unsupported evidence entry")
            require(info.st_uid == 0 and not info.st_mode & 0o022, "uncontrolled evidence entry")
            total += info.st_size if stat.S_ISREG(info.st_mode) else 0
            entries.append((path, info))
            require(len(entries) <= MAX_FILES and total <= MAX_BYTES, "evidence limit exceeded")
    # Publish only a complete archive. Preserve any existing target.
    require(not target.exists() and not target.is_symlink(), "target already exists")
    pending = target.with_name(target.name + ".partial")
    with pending.open("xb") as out:
        with tarfile.open(fileobj=out, mode="w|", format=tarfile.PAX_FORMAT) as archive:
            for path, before in sorted(entries, key=lambda row: row[0]):
                info = path.lstat()
                require(info == before, "evidence changed before capture")
                archive.add(path, arcname=path.relative_to(source).as_posix(), recursive=False)
        out.flush()
        os.fsync(out.fileno())
    # Exclusive hard link avoids overwriting an existing target.
    os.link(pending, target, follow_symlinks=False)
    pending.unlink()
    with target.open("rb") as body:
        return hashlib.file_digest(body, "sha256").hexdigest(), len(entries), total


if __name__ == "__main__":
    try:
        digest, count, size = pack(Path(sys.argv[1]), Path(sys.argv[2]))
        print(f"RETAINED_EVIDENCE_SHA256={digest}; ENTRIES={count}; BYTES={size}")
    except (OSError, ValueError, IndexError) as error:
        print("RETAINED_EVIDENCE_HOLD: " + str(error), file=sys.stderr)
        raise SystemExit(3) from None
