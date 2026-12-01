"""Validate the reviewed product inputs without invoking Gradle."""
from hashlib import file_digest, sha1, sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import xml.etree.ElementTree as ET
import zipfile

base, output, rootfs_pin = sys.argv[1:]
base, output = (Path(v).resolve() for v in (base, output))
repo = base.parent
ev = Path("docs/evidence/GPT-12")
r16 = repo / "gpt12-r16-f03" / ev / "R16-CODEX-F03"
r15 = r16.parent / "R15-CODEX-F03"
r13 = repo / "gpt12-r13-f03" / ev / "R13-CODEX-F03"
r14 = repo / "gpt12-r14-f03" / ev / "R14-CODEX-F03"
sys.path.insert(0, str(r16))
import replay
replay.require(replay.AUTHORIZATION is None, "Unexpected launch grant")
exception_raw = (base / "EXCEPTION.json").read_bytes()
replay.require(replay.digest(exception_raw) == "6b1ea82b020de586e9f026a2fefdc6090cc53817efa42e005003af0658076d2b",
               "Exception ledger differs")
exception = replay.json_load(exception_raw)
replay.require(exception["execution_grant"] == "NOT_ISSUED" and exception["maximum_product_attempts"] == 1,
               "One-shot exception differs")
indexer, adapter = replay.helper_modules(r13, r14)
corpus = replay.package(indexer, base / "archives", r13, r14)
files = exception["files"]
exact_routes = sorted(r["route"] for r in files)
replay.require(len(files) == len(set(exact_routes)) == 6 and exact_routes == sorted(corpus.holds),
               "Six-file exception routes differ")
for row in files:
    replay.require(replay.digest(corpus.bodies[row["route"]]) == row["sha256"],
                   "Exception bytes differ")
# Supply only the route set to the pure selector. Do not create a grant.
observed = replay.replay_bodies(corpus, {"allowed_held": exact_routes})
replay.require(len(observed) == 363 and len(corpus.rows) == 389 and len(corpus.misses) == 155,
               "Corpus inventory differs")
meta = ET.fromstring(corpus.frozen["gradle/verification-metadata.xml"])
metadata_hashes = sum(x.tag.split("}")[-1] == "sha256" for x in meta.iter())
replay.require(metadata_hashes == 359, "Verification SHA-256 count differs")

for name, pin in replay.WRAPPER.items():
    replay.pin_file(base / "toolchain/wrapper" / name, pin)
replay.pin_file(base / "toolchain/gradle-9.9.3-bin.zip", replay.DIST)
replay.pin_file(base / "toolchain/runner-rootfs.tar", rootfs_pin)

with TemporaryDirectory(prefix="r16-stage-verify-", dir=base) as directory:
    stage = Path(directory)
    source = stage / "source"
    source.mkdir()
    with zipfile.ZipFile(base / "historical-source.zip") as archive:
        members = set()
        for info in archive.infolist():
            path = replay.relative(info.filename.rstrip("/"))
            mode = info.external_attr >> 16
            replay.require(path not in members and mode & 0o170000 in (0, 0o040000, 0o100000),
                           "Alias, duplicate or special source archive member")
            members.add(path)
            if not info.is_dir():
                raw = archive.read(info)
                if path == "gradlew.bat":
                    reviewed = (base / "historical-gradlew.bat.raw").read_bytes()
                    prefix = f"blob {len(reviewed)}\0".encode()
                    replay.require(sha1(prefix + reviewed, usedforsecurity=False).hexdigest()
                                   == "bd8a8c0556a94aa0c97aa4ddd44bd20756205bb1"
                                   and raw.replace(b"\r\n", b"\n") == reviewed,
                                   "Git archive CRLF difference does not match the exact blob")
                    raw = reviewed
                replay.write_new(source, path, raw, 0o644)
    sess = "406c4d91c87cfe07f85892ce9b1acc28"
    work, init = replay.stage_product(SimpleNamespace(source=source, toolchain=base / "toolchain"),
                                      stage, corpus, "http://127.0.0.1:18616", sess)
    for name, raw in corpus.frozen.items():
        replay.require((work / name).read_bytes() == raw, "Staged lock/XML differs")
    def inventory(tree):
        result = {}
        for p in sorted(tree.rglob("*")):
            if p.is_file():
                with p.open("rb") as stream:
                    result[p.relative_to(tree).as_posix()] = file_digest(stream, "sha256").hexdigest()
        return result
    work_files, init_files = inventory(work), inventory(init)
source_manifest = (r15 / "source-files.json").read_bytes()
record = {
    "state": "VERIFIED_NO_BUILD",
    "product_gradle": "NOT_RUN",
    "execution_grant": "NOT_ISSUED",
    "historical_source": replay.SOURCE,
    "source_inventory_sha256": sha256(source_manifest).hexdigest(),
    "source_files": 420,
    "staged_work_files": work_files,
    "init_files": init_files,
    "runner_rootfs_sha256": rootfs_pin,
    "gradle_distribution_sha256": replay.DIST,
    "wrapper": replay.WRAPPER,
    "lock_and_xml": {name: replay.digest(raw) for name,raw in sorted(corpus.frozen.items())},
    "xml_sha256_entries": metadata_hashes,
    "corpus_archive_sha256": indexer.ARCHIVES,
    "corpus_index_sha256": indexer.INDEX,
    "immutable_bodies": 389,
    "observed_routes": 363,
    "quarantined_routes": 26,
    "exact_get_404": 155,
    "exception_sha256": replay.digest(exception_raw),
    "exception_routes": files,
    "exception_used": False,
    "local_proof_session_is_not_a_grant": sess,
}
with output.open("xb") as stream:
    stream.write((json.dumps(record, sort_keys=True, indent=2) + "\n").encode())
print(f"PRODUCT_STAGE_NO_BUILD PASS source={record['source_files']} corpus=389 admitted=363 quarantine=26 lock=4 xml=359 exception=6")
