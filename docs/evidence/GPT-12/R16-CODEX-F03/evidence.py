"""Capture child outputs before any audit decision."""

from hashlib import sha1
import json
import re

from inputs import GRAPHS, LOCK_AND_XML, digest, frozen_project, json_load, regular, require, write_new


APK_ROOT = "apps/watchface/build/outputs/apk"
APKS = {f"{APK_ROOT}/wff{n}/{kind}/watchface-wff{n}-{suffix}.apk" for n in range(2, 6)
        for kind, suffix in (("debug", "debug"), ("release", "release-unsigned"))}
TASKS = tuple(f":apps:watchface:{operation}Wff{n}{kind}" for n in range(2, 6)
              for kind in ("Debug", "Release") for operation in ("assemble", "lint"))
GRAPH_TASKS = (":auraAuditDependencyGraph", ":apps:auraAuditDependencyGraph", ":apps:watchface:auraAuditDependencyGraph")
MAX_LOG = 64 * 1024 * 1024


def document(root, name, value):
    return write_new(root, name, (json.dumps(value, sort_keys=True, indent=2) + "\n").encode())


def snapshot(root, work, state, process):
    items, raw, errors = {}, {}, []
    targets = [(work, p, "project/" + p, 4_000_000) for p in sorted(LOCK_AND_XML)]
    targets += [(state / "graphs", p, "graphs/" + p, 8_000_000) for p in sorted(GRAPHS)]
    mount_prefix = "apps/watchface/build/"
    targets += [(state / "wff-build", p.removeprefix(mount_prefix), "project/" + p, 32_000_000)
                for p in sorted(APKS)]
    targets += [(root, "gradle.log", "captured-gradle.log", MAX_LOG)]
    trace_dir = state / "trace"
    trace_names = sorted(p.name for p in trace_dir.glob("*.jsonl"))
    targets += [(trace_dir, p, "trace/" + p, 192_000_000) for p in trace_names]
    for base, path, label, limit in targets:
        try:
            data = regular(base / path, limit)
            items[label] = write_new(root, label, data)
            raw[label] = data
        except (OSError, ValueError) as error:
            errors.append(label + ": " + str(error))
    if len(trace_names) != 1:
        errors.append("Expected one raw trace for this child")
    for paths, expected, description in (
        (set(p.relative_to(work).as_posix() for p in work.rglob("*.lockfile")),
         set(LOCK_AND_XML) - {"gradle/verification-metadata.xml"}, "lock"),
        ({mount_prefix + p.relative_to(state / "wff-build").as_posix()
          for p in (state / "wff-build/outputs/apk").rglob("*.apk")}, APKS, "APK"),
        (set(p.name for p in (state / "graphs").glob("*.json")), set(GRAPHS), "graph"),
    ):
        if paths != expected:
            errors.append("Actual " + description + " inventory differs")
    child_status = "FAIL" if process["exit"] != 0 else "PASS"
    if not process["pid"]:
        child_status = "UNCONFIRMED" if process.get("launcher_pid") else "NOT_RUN"
    record = {"process": process, "files": items, "capture_errors": errors, "gradle_status": child_status}
    document(root, "capture.json", record)
    return record, raw, trace_names


def compare_outputs(raw, expected_graphs):
    frozen_project({p: raw["project/" + p] for p in LOCK_AND_XML})
    for p, original in expected_graphs.items():
        require(json_load(raw["graphs/" + p]) == json_load(original), "Dependency graph differs: " + p)
    log = raw["captured-gradle.log"].decode("utf-8", errors="replace")
    require(log.splitlines().count("R15_SANDBOX_READY uid=65534 network=lo homes=empty permissions=readonly") == 1,
            "In-sandbox pre-exec assertion is missing or repeated")
    executed = set(re.findall(r"(?m)^> Task (:apps:watchface:(?:assemble|lint)Wff[2-5](?:Debug|Release))\s*$", log))
    require(executed == set(TASKS), "Required task evidence is missing")


def cache_label_matches(raw, label):
    """Check Gradle's SHA-1 directory format, never artifact trust."""
    if not isinstance(label, str) or not re.fullmatch(r"[0-9a-f]{1,40}", label):
        return False
    value = sha1(raw, usedforsecurity=False).hexdigest()
    return label in (value, value.lstrip("0") or "0")


def capture_cache(state, root, corpus, served):
    cache = state / "gradle-home/caches/modules-2/files-2.1"
    lookup = {}
    for (coordinate, file), row in corpus.rows.items():
        group, artifact, version = coordinate.split(":")
        route = row["sources"][0]["route"]
        require((group, artifact, version, file) not in lookup, "Repeated cache identity")
        lookup[group, artifact, version, file] = route
    records, matches, errors = {}, {}, []
    listing = sorted(cache.rglob("*"))
    for path in listing:
        rel = path.relative_to(cache).as_posix()
        try:
            parts = path.relative_to(cache).parts
            if path.is_dir():
                require(path.resolve(strict=True) == path.absolute(), "Aliased Gradle cache directory")
                require(len(parts) <= 4, "Unexpected Gradle cache directory depth")
                continue
            observed = regular(path, 192_000_000)
            records[rel] = write_new(root, "cache/" + rel, observed)
            require(len(parts) == 5, "Unexpected Gradle cache path")
            require(cache_label_matches(observed, parts[3]), "Noncanonical Gradle SHA-1 cache label")
            route = lookup.get((*parts[:3], parts[4]))
            require(route in served and route not in matches, "Unserved or repeated exact cache identity")
            require(observed == corpus.bodies[route], "Actual cache bytes differ from served bytes")
            matches[route] = observed
        except (OSError, ValueError) as error:
            errors.append(rel + ": " + str(error))
    if set(matches) != served:
        errors.append("At least one positive repository GET lacks exact cache bytes")
    document(root, "cache.json", {"files": records, "errors": errors})
    return matches, errors
