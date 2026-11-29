"""Check the local bytes of the specified Gradle candidate before execution."""

import argparse
from dataclasses import asdict, dataclass
import hashlib
import hmac
import json
import os
from pathlib import Path
import stat


@dataclass(frozen=True)
class Pin:
    filename: str
    sha256: str
    source: str


BASE = "https://services.gradle.org/distributions/"
CHECKSUM_SOURCE = "https://gradle.org/release-checksums/"
DISTRIBUTION = Pin(
    "gradle-9.9.3-bin.zip",
    "4f2135b741f272acc88c168a52202a0a63fceee0cd61ee753da79694cd2b1e4b",
    BASE + "gradle-9.9.3-bin.zip",
)
WRAPPER = Pin(
    "gradle-wrapper.jar",
    "621008afc4f5d59357fcf06ffa644dd5aade5e091bdc363742710445f73cdaf8",
    BASE + "gradle-9.9.3-wrapper.jar.sha256",
)


def _identity(info):
    base = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
    # Windows path and descriptor APIs can report different change timestamps.
    return base if os.name == "nt" else base + (info.st_ctime_ns,)


def _regular(info):
    reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    return stat.S_ISREG(info.st_mode) and not (getattr(info, "st_file_attributes", 0) & reparse)


def inspect_file(path: Path, pin: Pin) -> dict:
    result = {"pin": asdict(pin), "bytes": None, "observed_sha256": None}
    if path.name != pin.filename:
        return result | {"status": "WRONG_FILENAME"}
    try:
        original = path.lstat()
    except FileNotFoundError:
        return result | {"status": "MISSING"}
    except OSError:
        return result | {"status": "READ_ERROR"}
    if not _regular(original):
        return result | {"status": "NOT_REGULAR"}
    try:
        with path.open("rb") as stream:
            opened = os.fstat(stream.fileno())
            if not _regular(opened) or _identity(opened) != _identity(original):
                return result | {"status": "CHANGED_DURING_READ"}
            observed = hashlib.file_digest(stream, "sha256").hexdigest()
            closed = os.fstat(stream.fileno())
        current = path.lstat()
    except FileNotFoundError:
        return result | {"status": "CHANGED_DURING_READ"}
    except OSError:
        return result | {"status": "READ_ERROR"}
    if not _regular(current) or _identity(original) != _identity(closed) or _identity(original) != _identity(current):
        return result | {"status": "CHANGED_DURING_READ"}
    status = "SHA256_MATCH" if hmac.compare_digest(pin.sha256, observed) else "DIGEST_MISMATCH"
    return result | {"status": status, "bytes": closed.st_size, "observed_sha256": observed}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    phases = parser.add_subparsers(dest="phase", required=True)
    phases.add_parser("distribution").add_argument("zip", type=Path)
    wrapper = phases.add_parser("wrapper")
    wrapper.add_argument("zip", type=Path)
    wrapper.add_argument("generated_jar", type=Path)
    args = parser.parse_args(argv)
    inputs = [inspect_file(args.zip, DISTRIBUTION)]
    if args.phase == "wrapper":
        inputs.append(inspect_file(args.generated_jar, WRAPPER))
    matched = all(item["status"] == "SHA256_MATCH" for item in inputs)
    print(json.dumps({
        "schema": 1,
        "phase": args.phase,
        "checksum_source": CHECKSUM_SOURCE,
        "inputs": inputs,
        "byte_gate": "MATCH" if matched else "BLOCKED",
        "candidate_executed": False,
        "publisher_signature_verified": False,
        "trust_approved": False,
    }, indent=2))
    return 0 if matched else 1


if __name__ == "__main__":
    raise SystemExit(main())
