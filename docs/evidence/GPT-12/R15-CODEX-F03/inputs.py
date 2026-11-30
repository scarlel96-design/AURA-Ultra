"""Read the immutable R15 inputs. Caller paths do not confer trust."""

from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from types import MappingProxyType, ModuleType
import zipfile


SOURCE = "fa74ed550565fef3d8d3aa11457d8cea0fdedfa4"
SOURCE_INVENTORY = "30eb7af9903fe2439c67ece8c1e1c2f0dfbdf63725ad786a0dd3d5751798aaf2"
ROOT = "org.jetbrains.kotlinx:kotlinx-coroutines-core:1.8.0"
META = "gradle/verification-metadata.xml"
ROOT_PACKAGE = "org.jetbrains.kotlinx:"
HELD = {
    ROOT_PACKAGE + "kotlinx-coroutines-core-jvm:1.8.0": (
        "a5633abd53467ceb91622d81f2e982080877145e0b76e1b75788715434885d0b",
        "ff6a22da40040938751db0ae21177e76517dbf126a76796f5426727bf76c1228"),
    ROOT_PACKAGE + "kotlinx-coroutines-core-jvm:1.9.0": (
        "19c4889941b3aa098bd57cc64f02f9adacc654d571a12a956de4b5bb148c6499",
        "b321a899e40d3ce345707aa2cfda9983ad0dcc69fea74a9b8bf906a16c1cf8a9"),
    ROOT_PACKAGE + "kotlinx-coroutines-core:1.9.0": (
        "770f2793d05e2b027b9c799938ec1d2d4ef141ce5819c780c32c3995cadb0a47",
        "ad534034a953b4e12cbeeb874c66adf8b1ca14df15fe0d2e6547aa34e86dfeca"),
}
LOCK_AND_XML = {
    "apps/buildscript-gradle.lockfile": "e4a6c3491a87c07fba697ac1da0e01cc29dde400f5d3a08031a0c7b46961f9f9",
    "apps/watchface/buildscript-gradle.lockfile": "e4a6c3491a87c07fba697ac1da0e01cc29dde400f5d3a08031a0c7b46961f9f9",
    "apps/watchface/gradle.lockfile": "f5d96650ca353023efd3c177221e53bd0b3f9ddd512868eba8f0dc65d91db66c",
    "buildscript-gradle.lockfile": "30bca244cb0958ac903d3acb8e8ec110268daf6ff88e820c477a00cf72684886",
    META: "2a4961934ebb93fa9060fb11f438f5a62681a0c08b393f3e728aaa3c7f8bde06",
}
GRAPHS = {
    "Og.json": "8165294b036a8fcdb747990f418f5c609efdf118d582cd44ee3438437d8b59cb",
    "OmFwcHM.json": "c2c6be9c1b45285d3b7c75c31de2c7d6e16084508ea60cc4821d476a4567a8a7",
    "OmFwcHM6d2F0Y2hmYWNl.json": "1038d87eca3441b66d7daa5f3df68d1344e6f71d571c88ed99e23fb97c497ed7",
}
HELPERS = [
    (13, "projection", "8d2a5980a5952d9cd37aff2966df96b17afbb1a0d9af84cc1952f3d822a0453d"),
    (13, "sealed_guard", "161be48418c00e66f64ebbf1cc175f53d742067d9a817dc74bf5380b9a8143b5"),
    (13, "supplement", "d3ee3cc8b827681c5aa8ec7afc6dc9db415cb23be15362ac747e38e5556128fb"),
    (14, "trace_guard", "b126632f116ba1fe8382b2e514bbf7bb1a8b86520aad42df601e577094841850"),
    (14, "product_entry", "6b98cd18f8eaf5e16094f464c5764dc3a7dfb894f8fd33db05f0c2f6e6173691"),
    (14, "historical_scripts", "a5eb25d8c544f645577d9fe8611c68e3133ca8619b3194e441b12132388dd58b"),
    (14, "archive_review", "a2fcb095ea926a40a9e81ee5a1bd0b34b2e647c3c0a212622f6d64e241b480c4"),
    (14, "session_entry", "33be852e9555fa984ece14c3bfb06181f60b017b165bf46b316f5513a3830865"),
]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(raw):
    return sha256(raw).hexdigest()


def json_load(raw):
    def distinct(rows):
        out = {}
        for name, value in rows:
            require(name not in out, "Duplicate JSON field")
            out[name] = value
        return out
    return json.loads(raw, object_pairs_hook=distinct)


def relative(name):
    require(isinstance(name, str) and "\\" not in name and ":" not in name
            and all(p not in ("", ".", "..") for p in name.split("/")), "Unsafe relative path")
    return name


def regular(path, limit):
    path = path.absolute()
    require(path.resolve(strict=True) == path, "Aliased file or directory: " + str(path))
    attrs = path.stat()
    require(stat.S_ISREG(attrs.st_mode) and attrs.st_nlink == 1 and attrs.st_size <= limit,
            "Nonregular, hardlinked or oversized file: " + str(path))
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    require(len(raw) == attrs.st_size, "Size changed: " + str(path))
    return raw


def write_new(root, name, raw, mode=0o600):
    target = root / relative(name)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as stream:
        stream.write(raw)
    target.chmod(mode)
    return {"bytes": len(raw), "sha256": digest(raw)}


@contextmanager
def pinned_stream(path, expected, maximum):
    path = path.absolute()
    require(path.resolve(strict=True) == path and path.is_file(), "Aliased or missing archived input")
    sha, total = sha256(), 0
    with tempfile.TemporaryFile() as private, path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            total += len(chunk)
            require(total <= maximum, "Archived input exceeds the reviewed size bound")
            private.write(chunk)
            sha.update(chunk)
        require(sha.hexdigest() == expected, "Archived input hash differs: " + path.name)
        private.seek(0)
        yield private


@contextmanager
def exact_zip(path, pin):
    with pinned_stream(path, pin, 512 * 1024 * 1024) as stream, zipfile.ZipFile(stream) as z:
        names = z.namelist()
        require(len(names) == len(set(names)) and z.testzip() is None, "Archived input index or CRC differs")
        yield z


def frozen_project(files):
    require(files.keys() == LOCK_AND_XML.keys(), "Lock/XML inventory differs")
    for path, pin in LOCK_AND_XML.items():
        require(digest(files[path]) == pin, "Lock/XML bytes differ: " + path)


def held_identities():
    pins = {}
    for coordinate, values in HELD.items():
        _, module, version = coordinate.split(":")
        for extension, pin in zip(("pom", "module"), values):
            pins[coordinate, f"{module}-{version}.{extension}"] = pin
    return pins


def reconcile_policy(rows, approved, held):
    expected = held_identities()
    require(set(held) == expected.keys() and not expected.keys() & approved.keys(), "Held identity set differs")
    require(all(rows.get(k, {}).get("sha256") == h for k, h in expected.items()), "Held body hash differs")
    require(not any(k[0] == ROOT for k in rows), "Unobserved Coroutines root is present")
    require(len(rows) == 389 and len(approved) == 54, "R14 evidence scope differs")


def helper_modules(r13, r14):
    require(not any(name in sys.modules for _, name, _ in HELPERS), "Helper module already loaded")
    candidates = []
    for phase, name, expected in HELPERS:
        path = (r13 if phase == 13 else r14) / (name + ".py")
        raw = regular(path, 100_000)
        require(digest(raw) == expected, "Helper script differs: " + name)
        candidates.append((name, path, raw))
    for name, path, raw in candidates:
        module = ModuleType(name)
        module.__file__ = str(path)
        sys.modules[name] = module
        exec(compile(raw, str(path), "exec"), module.__dict__)
    return sys.modules["archive_review"], sys.modules["session_entry"]


@dataclass(frozen=True)
class Corpus:
    rows: object
    bodies: object
    observed: frozenset
    holds: frozenset
    approved: frozenset
    misses: tuple
    frozen: object
    graphs: object


def package(indexer, archives, r13, r14):
    with ExitStack() as stack:
        zips = {}
        for ident, pin in indexer.ARCHIVES.items():
            path = archives / f"{ident}.zip"
            zips[ident] = stack.enter_context(exact_zip(path, pin))
        _, rows, bodies, misses, frozen, approved, held = indexer.reopen(zips, r13, r14)
        reconcile_policy(rows, approved, held)
        frozen_project(frozen)
        observed = frozenset(x["route"] for row in rows.values() for x in row["sources"]
                             if x["observation"] == "ORIGINAL_PRODUCT_POSITIVE_READ")
        holds = frozenset(rows[key]["sources"][0]["route"] for key in held)
        require(len(observed) == 363 and holds <= observed and len(misses) == 155, "Required evidence routes differ")
        candidate = zips[15349222080]
        graphs = {}
        for name, expected in GRAPHS.items():
            raw = candidate.read("pre-gate/graphs/" + name)
            require(digest(raw) == expected, "Frozen graph digest differs")
            graphs[name] = raw
        require(sum(len(json_load(v)["rows"]) for v in graphs.values()) == 87, "Frozen graph count differs")
        exact_misses = tuple(("GET", path, 404, row["source_url"]) for path, row in sorted(misses.items()))
        return Corpus(MappingProxyType(rows), MappingProxyType(bodies), observed, holds, frozenset(approved),
                      exact_misses, MappingProxyType(frozen), MappingProxyType(graphs))


def source_copy(source, work):
    manifest = regular(Path(__file__).with_name("source-files.json"), 150_000)
    require(digest(manifest) == SOURCE_INVENTORY, "Historical source manifest differs")
    data = json_load(manifest)
    entries = data["files"]
    require(data["source"] == SOURCE and len(entries) == 420, "Historical source scope differs")
    expected = {relative(name): (mode, oid) for name, mode, oid in entries}
    require(len(expected) == len(entries), "Repeated source path")
    seen = set()
    for folder, subdirs, filenames in os.walk(source, followlinks=False):
        for directory in (Path(folder) / n for n in subdirs):
            require(directory.resolve(strict=True) == directory.absolute(), "Aliased historical source path")
        for name in filenames:
            path = Path(folder) / name
            rel = path.relative_to(source).as_posix()
            require(rel in expected, "Unexpected source file: " + rel)
            mode, oid = expected[rel]
            raw = regular(path, 64 * 1024 * 1024)
            blob = sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False).hexdigest()
            require(mode in {"100644", "100755"} and oid == blob, "Tracked historical source differs: " + rel)
            write_new(work, rel, raw, 0o755 if mode == "100755" else 0o644)
            seen.add(rel)
    require(seen == expected.keys(), "Missing historical source file")
