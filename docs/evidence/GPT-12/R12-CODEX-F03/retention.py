"""Retain the exact project locks and original APK bytes before deciding the audit."""

import io
from pathlib import Path
import zipfile

from audit_inputs import dump, load, safe_member, sha, xml_pins
from byte_guard import ROOT_18, ROOT_PATH


LOCKS = frozenset({"buildscript-gradle.lockfile", "apps/buildscript-gradle.lockfile",
                   "apps/watchface/buildscript-gradle.lockfile", "apps/watchface/gradle.lockfile"})
APK_ROOT = "apps/watchface/build/outputs/apk"
APKS = frozenset(f"{APK_ROOT}/wff{version}/{kind}/watchface-wff{version}-{suffix}.apk"
                 for version in range(2, 6) for kind, suffix in
                 (("debug", "debug"), ("release", "release-unsigned")))


def copy_checked(root, out, name, limit):
    if not safe_member(name):
        raise ValueError("Invalid evidence path")
    file = root / name
    if not file.is_file() or file.resolve() != file.absolute() or file.stat().st_size > limit:
        raise ValueError("Missing, aliased or oversized evidence file: " + name)
    with file.open("rb") as handle:
        raw = handle.read(limit + 1)
    if not raw or len(raw) > limit:
        raise ValueError("Empty or oversized evidence file: " + name)
    target = out / name
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as handle:
        handle.write(raw)
    if target.read_bytes() != raw:
        raise ValueError("Evidence readback differs: " + name)
    return raw, {"bytes": len(raw), "sha256": sha(raw)}


def archive_apk(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as apk:
        entries = apk.namelist()
        if not entries or len(set(entries)) != len(entries) or not all(map(safe_member, entries)) or apk.testzip():
            raise ValueError("Invalid APK archive")


def require_no_new_root(*, lock_bodies, graph_bodies, trace_routes, cache_coordinates):
    identity = ROOT_18.encode()
    if (any(line.startswith(identity + b"=") for raw in lock_bodies for line in raw.splitlines())
            or any(identity in raw for raw in graph_bodies)
            or any(ROOT_PATH in route for route in trace_routes)
            or ROOT_18 in cache_coordinates):
        raise ValueError("Previously unobserved root is now an input")


def snapshot(work, graphs, command_log, out, *, argv, command_exit, graph_names, expected_lock_hashes,
             audit):
    """Capture first, then invoke the auditor. Keep independent outcome fields."""
    out.mkdir()
    result = {"argv": argv, "command_exit": command_exit,
              "command_status": "PASS" if command_exit == 0 else "FAIL" if command_exit is not None else "NOT_RUN",
              "evidence_capture_status": "PARTIAL", "audit_status": "PENDING", "promotion_status": "HOLD",
              "locks": {}, "apks": {}, "graphs": {}, "errors": []}
    result_file = out / "capture-receipt.json"
    dump(result_file, result)
    try:
        errors = result["errors"]
        seen = {p.relative_to(work).as_posix() for p in work.rglob("*.lockfile") if p.is_file() or p.is_symlink()}
        if seen != LOCKS or set(expected_lock_hashes) != LOCKS:
            errors.append("Lock path inventory differs")
        actual_apks = {p.relative_to(work).as_posix() for p in (work / APK_ROOT).rglob("*.apk")}
        if actual_apks != APKS:
            errors.append("APK path inventory differs")
        if set(graph_names) != {p.name for p in graphs.iterdir() if p.suffix == ".json"} or len(graph_names) != 3:
            errors.append("Graph path inventory differs")
        sets = [(work, out / "locks", LOCKS, "locks", 10000000), (work, out / "apks", APKS, "apks", 50000000),
                (graphs, out / "graphs", set(graph_names), "graphs", 20000000)]
        for source, dest, names, label, limit in sets:
            for name in sorted(names):
                try:
                    raw, record = copy_checked(source, dest, name, limit)
                    result[label][name] = record
                    if label == "locks" and record["sha256"] != expected_lock_hashes.get(name):
                        errors.append("Lock bytes differ: " + name)
                    if label == "apks":
                        archive_apk(raw)
                    if label == "graphs":
                        load(raw)
                except (OSError, ValueError, zipfile.BadZipFile) as error:
                    errors.append(f"{label}/{name}: {error}")
        for source, name, label, limit in [(command_log.parent, command_log.name, "raw_log", 20000000),
                (work, "gradle/verification-metadata.xml", "verification_xml", 2000000)]:
            try:
                raw, rec = copy_checked(source, out / label, name, limit)
                if label == "verification_xml":
                    xml_pins(raw)
                result[label] = rec
            except (OSError, ValueError) as error:
                errors.append(str(error))
        result["evidence_capture_status"] = "COMPLETE" if not errors else "PARTIAL"
        dump(result_file, result)
        if errors or command_exit != 0:
            result["audit_status"] = "BLOCKED_CAPTURE_OR_COMMAND"
        else:
            try:
                audit(out)
            except (OSError, ValueError) as error:
                result["audit_status"] = "BLOCKED"
                errors.append(str(error))
            else:
                result["audit_status"] = "PASS"
        return result
    finally:
        dump(result_file, result)
