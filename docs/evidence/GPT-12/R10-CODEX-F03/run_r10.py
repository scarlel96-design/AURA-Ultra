"""Run the frozen candidate once, with only the two reviewer-approved additions."""

import gzip
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from approved_poms import APPROVAL, APPROVED, FROZEN, approved_xml, digest, index
from isolated_callers import check_callers

AUDIT = "fa74ed550565fef3d8d3aa11457d8cea0fdedfa4"
ARCHIVES = {
    "r08.zip": (884837, "99400e469daeef70154be2814ca6501a9cc58073e259c7acc63e44f85a9796bb", 44),
    "r08-signatures.zip": (50751, "b7e96dc71e41c4960501f7433b0c3f4515713a667cfb4d4bf234faecc7a9df22", 19),
    "r09.zip": (62028, "5083e577a0403e95a7ce082077f6cd272a4c519fc240240ab4b19d21c819f391", 18),
}
SENSITIVE = re.compile(rb"https?://[^\s/\"<>]*@|https?://[^\s\"<>]+\?[^\s\"<>]+"
                       rb"|\b(?:gh[pousr]_|github_pat_|Bearer\s+)[A-Za-z0-9_\-]{9,}"
                       rb"|-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----", re.I)
IDENTITY = re.compile(r"^\s*- (?P<file>[^\s]+) \((?P<coordinate>[^()\s]+)\) from repository (?P<repo>.+)$")


def write(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def archive(path):
    size, sha, count = ARCHIVES[path.name]
    if path.stat().st_size != size or digest(path.read_bytes()) != sha:
        raise ValueError("Pinned archive bytes differ: " + path.name)
    z = zipfile.ZipFile(path)
    if len(z.namelist()) != count or len(set(z.namelist())) != count or z.testzip():
        z.close()
        raise ValueError("Pinned archive paths or CRC differ: " + path.name)
    return z


def verify_bom_inputs(bundle):
    with archive(bundle / "r08.zip") as r08, archive(bundle / "r08-signatures.zip") as sigs, archive(bundle / "r09.zip") as r09:
        decision = json.loads(r09.read("groovy-signer-receipt.json"))
        signed = json.loads(sigs.read("signature-receipt.json"))
        if decision["evidence_status"] != "READY_FOR_FINGERPRINT_REVIEW" or decision["trust_approved"]:
            raise ValueError("Pinned R09 signer evidence status differs")
        junit, = [row for row in signed["checks"] if row["case"] == "junit-tag"]
        if signed["trust_approved"] or junit["status"] != "VALID_PINNED_PROJECT_KEY":
            raise ValueError("Pinned JUnit signing evidence differs")
        verified = []
        for (coord, filename), (sha, size, detached, detached_size, fpr) in APPROVED.items():
            body = r08.read("bom-direct/" + filename)
            signature = r08.read("bom-direct/" + filename + ".asc")
            cache = r08.read("bom-gradle-cache/" + sha + "-" + filename)
            if len(body) != size or digest(body) != sha or cache != body:
                raise ValueError("Exact POM/cache mismatch: " + filename)
            if len(signature) != detached_size or digest(signature) != detached:
                raise ValueError("Exact detached signature mismatch: " + filename)
            if filename.startswith("groovy"):
                if (r09.read(filename) != body or r09.read(filename + ".asc") != signature
                        or decision["pom_sha256"] != sha or decision["signature_sha256"] != detached):
                    raise ValueError("R09 and R08 Groovy bytes differ")
                for source in ("asf-project", "asf-committer"):
                    row = decision["sources"][source]["published_key_diagnostic"]
                    if not row["signing_fingerprint"] == row["primary_fingerprint"] == fpr or row["hash_algorithm_id"] != "10":
                        raise ValueError("Approved Groovy signing fingerprint differs")
            else:
                rec, = junit["signature_facts"]["validsig"]
                if (sigs.read("junit-tag/" + filename) != body or sigs.read("junit-tag/" + filename + ".asc") != signature
                        or rec["digest_algorithm_id"] != "10"
                        or not rec["signing_fingerprint"] == rec["primary_fingerprint"] == fpr):
                    raise ValueError("Approved JUnit signing fingerprint differs")
            verified.append({"coordinate": coord, "artifact": filename, "sha256": sha, "bytes": size,
                             "signature_sha256": detached, "signer": fpr})
        return verified


def reconcile_licenses(bundle, known):
    with archive(bundle / "r09.zip") as r09:
        raw = r09.read("archived-input-license-ledger.json")
    if digest(raw) != "ccbcdbc81333b678774a0e74f16394fe0529f381452af637a4543475501730ba":
        raise ValueError("Prior license/archive ledger differs")
    ledger = json.loads(raw)
    rows = ledger["frozen_artifacts"]
    compared = {(r["coordinate"], r["file"]): r["sha256"] for r in rows}
    if len(rows) != 357 or compared != known:
        raise ValueError("Prior license/archive ledger no longer matches the 357 identities")
    return {"existing_archive_identity_matches": len(compared),
            "legacy_artifact_license_counts": ledger["legacy_artifact_license_counts"],
            "legacy_coordinate_license_counts": ledger["legacy_coordinate_license_counts"],
            "two_pom_declarations": ledger["direct_bom_delta"],
            "release_notice": "NOT_RUN", "release_sbom": "NOT_RUN",
            "scope": "EXACT_ARCHIVED_INPUTS_NOT_FINAL_INTEGRATION"}


def trace_receipt(folder, known, target_log, out, label, analyzer):
    raw_output = target_log.read_text(encoding="utf-8", errors="replace") if target_log.exists() else ""
    focus, diagnostics = set(), []
    for line in raw_output.splitlines():
        match = IDENTITY.match(line)
        if match:
            focus.add((match["coordinate"], match["file"]))
        if match or re.search(r"> Task .* (?:FAILED|SKIPPED)|Execution failed for task|"
                              r"Dependency verification failed|missing from|checksums? (?:are )?missing|BUILD FAILED", line):
            diagnostics.append("[withheld potential credential]" if SENSITIVE.search(line.encode()) else line)
    (out / (label + "-failure-excerpt.log")).write_text("\n".join(diagnostics) + "\n", encoding="utf-8")
    events, acquired = [], []
    for file in sorted(folder.glob("*.jsonl")):
        raw = file.read_bytes()
        trace = {"file": file.name, "sha256": digest(raw), "bytes": len(raw)}
        events.append(trace)
        if not SENSITIVE.search(raw):
            (out / (file.name + ".gz")).write_bytes(gzip.compress(raw, mtime=0))
            trace["raw_artifact"] = file.name + ".gz"
        else:
            trace["raw_artifact"] = "WITHHELD_POTENTIALLY_SENSITIVE"
        try:
            lines = raw.decode("utf-8").splitlines()
            parsed = analyzer.analyze(lines, known)
            starts, finishes, _p = analyzer.trace_index(lines)
        except ValueError as err:
            trace["parse_error"] = str(err)
            continue
        trace.update(operations=parsed["operation_count"], progress=parsed["progress_event_count"],
                     requests=len(parsed["requests"]))
        write(out / (file.name + ".inventory.json"), parsed)
        selected = []
        for r in parsed["requests"]:
            ident = r["coordinate"], r["artifact"]
            finish = finishes.get(r["id"], {}).get("result") or {}
            bytes_read = finish.get("bytesRead") if isinstance(finish, dict) else None
            hit = (r["list_membership"] == "UNLISTED_IDENTITY" and r["operation_result"] == "FINISHED"
                   and r["event_kind"] == "start" and not r["sidecar_request"]
                   and r["registered_route"] and type(bytes_read) is int and bytes_read > 0)
            if hit:
                acquired.append((ident, r["route"]))
            if ident not in focus and ident not in APPROVED and not hit:
                continue
            parents = []
            for i in r["callers"]:
                name = starts[i]["displayName"]
                parents.append("[withheld]" if SENSITIVE.search(name.encode()) else name[:420])
            selected.append({**r, "parent_operations": parents, "bytes_read": bytes_read})
        trace["focused_requests"] = selected
    new = [{"coordinate": c, "artifact": f, "route": u} for (c, f), u in sorted(set(acquired))]
    summary = {"stage": label, "traces": events, "verification_identities": sorted(focus),
               "observed_new_acquisitions": new, "diagnostics": diagnostics[:48]}
    write(out / (label + "-trace-summary.json"), summary)
    print("GPT12_R10_TRACE " + json.dumps(summary, sort_keys=True), flush=True)
    return bool(events) and all("parse_error" not in e for e in events) and not new


def check_tasks(result_log, tasks):
    lines = result_log.read_text(encoding="utf-8", errors="replace").splitlines()
    observed = {l.removeprefix("> Task ").strip() for l in lines if l.startswith("> Task ")}
    return sorted(set(tasks) & observed)


def main():
    source = Path(os.environ["R07_WORKTREE"]).resolve()
    if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source, text=True).strip() != AUDIT:
        raise ValueError("Unexpected original source")
    sys.path[:0] = [str(source / "docs/evidence/GPT-12/R03/tools"),
                    str(Path(__file__).resolve().parents[1] / "R08-CODEX-F03")]
    import coverage_inventory as analyzer
    import hosted_trace
    import run_strict
    out = Path(os.environ["EVIDENCE"])
    out.mkdir(exist_ok=True)
    bundle = Path(os.environ["FROZEN_INPUT"])
    known, vm = hosted_trace.baseline(bundle, out)
    approved = verify_bom_inputs(bundle)
    write(out / "r10-archived-licenses.json", reconcile_licenses(bundle, known))
    extended = approved_xml(vm)
    final = index(extended)
    if len(known) != 357 or final != known | {k: v[0] for k, v in APPROVED.items()}:
        raise ValueError("Unexpected original/delta/final mapping")
    (out / "verification-metadata.R10-CANDIDATE.xml").write_bytes(extended)
    receipt = {"approval": APPROVAL, "audit": AUDIT, "original": 357, "unchanged": 357,
               "added": 2, "removed": 0, "total": 359, "base_sha256": FROZEN,
               "candidate_sha256": digest(extended), "verify_metadata": True,
               "verify_signatures": False, "approved_inputs": approved, "production_adoption": False}
    write(out / "r10-input-receipt.json", receipt)
    print("GPT12_R10_INPUTS " + json.dumps(receipt, sort_keys=True), flush=True)
    run_strict.GAPS = run_strict.GAPS | {k: v[0] for k, v in APPROVED.items()}
    run_strict.prepare = lambda *_args: extended
    original = run_strict.run_logged
    stages = set()
    gradle = None

    def trace_once(argv, cwd, env, path):
        nonlocal gradle
        label = path.stem
        if label in {"write-locks", "strict-pilot"}:
            if label in stages or "--dependency-verification=strict" not in argv:
                raise ValueError("Unexpected repeated or non-Strict invocation")
            stages.add(label)
            gradle = Path(argv[0])
            if os.environ.get("GH_TOKEN"):
                raise ValueError("Artifact token must not reach candidate stage")
            with tempfile.TemporaryDirectory(prefix="r10-trace-") as tmp:
                command = [argv[0], "-Dorg.gradle.internal.operations.trace.dir=" + tmp,
                           "-Dorg.gradle.internal.operations.trace.tree=false", *argv[1:]]
                write(out / (label + "-command.json"), {"argv": command, "source": AUDIT})
                rc = original(command, cwd, env, path)
                known_scope = trace_receipt(Path(tmp), final, path, out, label, analyzer)
            tasks = run_strict.candidate_tasks()
            found = check_tasks(path, tasks)
            write(out / (label + "-task-receipt.json"),
                  {"expected": tasks, "executed": found, "exit": rc, "stage": label})
            if not rc and (not known_scope or set(found) != set(tasks)):
                raise ValueError("Incomplete task/trace coverage or new acquisition; stop")
            return rc
        rc = original(argv, cwd, env, path)
        if not rc and path.name == "build_profiles.py.log":
            if stages != {"write-locks", "strict-pilot"} or gradle is None:
                raise ValueError("Isolated callers need successful parent gates")
            locks_init = source / "docs/evidence/GPT-12/R03/tools/gradle_lock_pilot.init.gradle"
            check_callers(gradle, source, Path(cwd), env, out, locks_init, digest(extended), original)
        return rc
    run_strict.run_logged = trace_once
    run_strict.main()


if __name__ == "__main__":
    main()
