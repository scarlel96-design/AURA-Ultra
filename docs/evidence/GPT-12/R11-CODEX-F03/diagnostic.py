"""Capture diagnostic output before the audit can stop the disposable build."""

import json
import os
from pathlib import Path
import shutil
import sys

from capture import digest, save


PIN = "2a4961934ebb93fa9060fb11f438f5a62681a0c08b393f3e728aaa3c7f8bde06"
GRAPH_NAMES = {":", ":apps", ":apps:watchface"}


def file_record(path):
    return {"bytes": path.stat().st_size, "sha256": digest(path.read_bytes())}


def collect_cache(work, env, rows, out):
    cache = Path(env["GRADLE_USER_HOME"]) / "caches/modules-2/files-2.1"
    result = []
    for row in rows:
        coordinate = row["coordinate"]
        group, artifact, version = coordinate.split(":")
        base = cache / group / artifact / version
        record = {"coordinate": coordinate}
        for kind in ("pom", "module"):
            lookup = f"{artifact}-{version}.{kind}"
            matches = []
            for path in sorted(base.glob("*/" + lookup)):
                if not path.is_file() or path.is_symlink():
                    continue
                details = file_record(path)
                dest = out / "gradle-cache-metadata" / group / artifact / version / details["sha256"] / lookup
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, dest)
                details.update(path=dest.relative_to(out).as_posix(),
                               matches_official=details["sha256"] == row[kind].get("sha256"))
                matches.append(details)
            record[kind] = matches
        result.append(record)
    save(out / "gradle-cache-pairs.json", result)
    return result


def capture_outputs(work, env, out, log, rows, rc, argv, tasks, driver, r10):
    result = {"command_status": "PASS" if rc == 0 else "FAIL" if rc is not None else "UNCONFIRMED",
              "exit_code": rc, "argv": argv, "evidence_capture_status": "IN_PROGRESS",
              "audit_status": "PENDING", "promotion_status": "HOLD", "errors": []}
    save(out / "diagnostic-status.json", result)
    errors = result["errors"]
    try:
        if not log.is_file() or r10.SENSITIVE.search(log.read_bytes()):
            raise ValueError("Raw log missing or outside publication conditions")
        result["raw_log"] = file_record(log)
        result["tasks_expected"] = tasks
        result["tasks_executed"] = r10.check_tasks(log, tasks)
        if set(result["tasks_executed"]) != set(tasks):
            errors.append("TASK_RECEIPT_INCOMPLETE")
    except (OSError, ValueError) as error:
        errors.append(str(error))
    try:
        metadata = work / "gradle/verification-metadata.xml"
        result["metadata"] = file_record(metadata)
        if result["metadata"]["sha256"] != PIN:
            errors.append("CANDIDATE_METADATA_DRIFT")
        else:
            shutil.copyfile(metadata, out / "diagnostic-verification-metadata.xml")
    except OSError as error:
        errors.append(type(error).__name__ + ": metadata")
    locks = sorted(p for p in work.rglob("*.lockfile") if p.is_file() and not p.is_symlink())
    result["locks"] = {}
    for p in locks:
        relative = p.relative_to(work)
        target = out / "project-locks" / relative
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, target)
            result["locks"][relative.as_posix()] = file_record(target)
        except OSError:
            errors.append("LOCK_COPY_FAILED:" + relative.as_posix())
    parts = Path(env["AURA_INVENTORY_GRAPH_DIR"])
    result["graph_parts"] = {p.name: file_record(p) for p in sorted(parts.glob("*.json")) if p.is_file()}
    try:
        locked = driver.read_graph_parts(parts, tuple(sorted(GRAPH_NAMES)))
        result["lock_graph_equal"] = bool(locks and driver.lock_index(work, locks) == driver.lock_graph_index(locked))
    except (OSError, KeyError, TypeError, ValueError):
        result["lock_graph_equal"] = False
    if not result["lock_graph_equal"] or len(result["locks"]) != 4:
        errors.append("PROJECT_LOCK_OR_GRAPH_INCOMPLETE")
    apk_root = work / "apps/watchface/build/outputs/apk"
    result["apk_hashes"] = {p.relative_to(work).as_posix(): file_record(p) for p in sorted(apk_root.glob("*/*/*.apk"))
                            if p.is_file() and not p.is_symlink()}
    if len(result["apk_hashes"]) != 8:
        errors.append("EXPECTED_EIGHT_APK_HASHES")
    try:
        cache = collect_cache(work, env, rows, out)
        result["cache_matching_pairs"] = sum(
            all(any(x["matches_official"] for x in r[k]) for k in ("pom", "module")) for r in cache)
    except OSError:
        errors.append("CACHE_CAPTURE_ERROR")
    result["evidence_capture_status"] = "PARTIAL" if errors else "PASS"
    save(out / "diagnostic-status.json", result)
    return result


def main():
    out = Path(os.environ["EVIDENCE"])
    prior = Path(os.environ["R11_EXPERIMENT"])
    rows = json.loads((prior / "metadata-ledger.json").read_bytes())
    cases = json.loads((prior / "redirect-fixture.json").read_bytes())
    required = {"redirect", "module-tamper", "module-absent-pinned-pom", "module-absent-missing-pom-pin",
                "marker-removed-pinned-pom", "marker-removed-pom-tamper", "parent-bom-positive",
                "parent-missing-pin", "bom-missing-pin", "redirect-with-parent-bom", "retained-marker-pom-altered"}
    if len(rows) != 30 or not all(r["pom"].get("sha256") and r["module"].get("matches_frozen")
                                    and (r["module"].get("component_matches") or
                                         r["module"].get("exact_frozen_reciprocal_variant_link")) for r in rows):
        raise ValueError("Incomplete new evidence for the exact candidate module bytes")
    if set(cases) != required or not all(x["assertion"] for x in cases.values()):
        raise ValueError("No complete causal fixture evidence")
    root = Path(__file__).resolve().parents[1]
    source = Path(os.environ["R07_WORKTREE"])
    sys.path[:0] = [str(root / "R10-CODEX-F03"), str(source / "docs/evidence/GPT-12/R03/tools")]
    import run_r10 as r10
    import run_strict as driver
    run_logged = driver.run_logged
    trace_receipt = r10.trace_receipt
    state = {}

    def record_before_audit(argv, cwd, env, log):
        if log.name != "write-locks.log":
            return run_logged(argv, cwd, env, log)
        if state or "--dependency-verification=strict" not in argv or "--write-locks" not in argv:
            raise ValueError("Expected exactly one Strict lock command")
        rc = None
        try:
            rc = run_logged(argv, cwd, env, log)
            return rc
        finally:
            state.update(capture_outputs(Path(cwd), env, out, log, rows, rc, argv, driver.candidate_tasks(), driver, r10))

    def audit_after_capture(folder, listed, log, dest, label, analyzer):
        try:
            trace_pass = trace_receipt(folder, listed, log, dest, label, analyzer)
            receipt_path = dest / (label + "-trace-summary.json")
            receipt = json.loads(receipt_path.read_bytes())
            state["trace_integrity"] = (
                "CAPTURED" if receipt["traces"] and all("parse_error" not in r and
                    str(r.get("raw_artifact", "")).endswith(".gz") for r in receipt["traces"]) else "FAIL")
            state["unlisted_positive_requests"] = receipt["observed_new_acquisitions"]
            state["prior_pom_effective_source_review"] = "PENDING_INDEPENDENT_REVIEW"
            state["trace_gate_of_r10"] = "PASS" if trace_pass else "BLOCKED"
        except (OSError, ValueError, KeyError) as error:
            state["trace_integrity"] = "FAIL"
            state["trace_error"] = str(error)
        finally:
            # These 30 unpinned POMs lack effective-source and publisher review in this run.
            # Preserve evidence and stop. Do not permit replay based on a known download URL.
            state["audit_status"] = "BLOCKED_PENDING_EFFECTIVE_METADATA_AND_TRUST_REVIEW"
            state["promotion_status"] = "HOLD"
            save(out / "diagnostic-status.json", state)
            print("GPT12_R11_DIAGNOSTIC " + json.dumps(state, sort_keys=True), flush=True)
        return False

    driver.run_logged = record_before_audit
    r10.trace_receipt = audit_after_capture
    r10.main()


if __name__ == "__main__":
    main()
