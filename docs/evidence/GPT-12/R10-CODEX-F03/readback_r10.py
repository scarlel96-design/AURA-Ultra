"""Read already recorded R10 and R08 ZIP evidence. Never execute Gradle."""

import gzip
import json
import os
import sys
from collections import Counter
from pathlib import Path
import zipfile

from approved_poms import APPROVAL, APPROVED, FROZEN, digest, index

PINS = {
    "r10.zip": (1629824, "0167bddb175989d41ef83ec99dd4221c29d76644108fa3525fa463c0cb2e7709"),
    "r08.zip": (884837, "99400e469daeef70154be2814ca6501a9cc58073e259c7acc63e44f85a9796bb"),
}


def archive(path):
    size, checksum = PINS[path.name]
    if path.stat().st_size != size or digest(path.read_bytes()) != checksum:
        raise ValueError("Archive hash or size mismatch: " + path.name)
    z = zipfile.ZipFile(path)
    members = z.namelist()
    if len(members) != len(set(members)) or z.testzip():
        raise ValueError("Archive member uniqueness or CRC check failed")
    return z


def parse(z, name):
    return json.loads(z.read(name))


def tr(z, record, parsed_index):
    raw = gzip.decompress(z.read(record["raw_artifact"]))
    if digest(raw) != record["sha256"] or len(raw) != record["bytes"]:
        raise ValueError("Expanded trace differs")
    starts, finishes, _ = parsed_index(raw.decode("utf-8").splitlines())
    inventory = parse(z, record["file"] + ".inventory.json")
    observations = {}
    for row in inventory["requests"]:
        key = (row["coordinate"], row["artifact"], row["route"])
        r = finishes.get(row["id"], {}).get("result") or {}
        n = r.get("bytesRead") if isinstance(r, dict) else None
        if (all(key) and row["registered_route"] and row["operation_result"] == "FINISHED"
                and row["event_kind"] == "start" and not row["sidecar_request"]
                and type(n) is int and n > 0):
            if row["id"] not in starts or row["route"] not in json.dumps(starts[row["id"]]):
                raise ValueError("Inventory route differs from traced operation")
            observations.setdefault(key, (row["id"], n))
    return observations


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "R08-CODEX-F03"))
    from coverage_inventory import trace_index
    root = Path(os.environ["RUNNER_TEMP"])
    with archive(root / "r10.zip") as z, archive(root / "r08.zip") as base:
        verified = parse(z, "r10-input-receipt.json")
        xml = z.read("verification-metadata.R10-CANDIDATE.xml")
        entries = index(xml)
        if digest(xml) != verified["candidate_sha256"] or len(entries) != 359:
            raise ValueError("R10 verification XML differs")
        restored = xml
        for (_, name), item in APPROVED.items():
            fragment = (f'<artifact name="{name}"><sha256 value="{item[0]}" '
                        f'origin="R10 isolated approval {APPROVAL}"/></artifact>').encode("ascii")
            if restored.count(fragment) != 1:
                raise ValueError("Candidate XML exact delta missing or repeated")
            restored = restored.replace(fragment, b"", 1)
        if digest(restored) != FROZEN or len(index(restored)) != 357:
            raise ValueError("Candidate XML does not reverse to exact original")
        log = z.read("write-locks.log").decode("utf-8")
        receipt = parse(z, "write-locks-task-receipt.json")
        expected = receipt["expected"]
        exact = sorted(task for task in expected if "> Task " + task in log.splitlines())
        if receipt["exit"] != 0 or exact != sorted(receipt["executed"]) or len(expected) != 16:
            raise ValueError("Task receipt and raw log disagree")
        stage = parse(z, "write-locks-trace-summary.json")
        old_stage = parse(base, "r08-trace-summary.json")
        fresh, = stage["traces"]
        old, = old_stage["trace_files"]
        new_requests = tr(z, fresh, trace_index)
        old_requests = tr(base, old, trace_index)
        missing = {(x["coordinate"], x["artifact"], x["route"]) for x in stage["observed_new_acquisitions"]}
        calculated = {key for key in new_requests if key[:2] not in entries}
        if len(missing) != 30 or missing != calculated:
            raise ValueError("Observed unlisted request set differs")
        report = []
        for key in sorted(missing):
            c, name, url = key
            id_, n = new_requests[key]
            report.append({"coordinate": c, "artifact": name, "url": url,
                           "operation_id": id_, "bytes_read": n,
                           "already_observed_in_r08_same_route": key in old_requests,
                           "listed_module_for_same_coordinate": (c, name.removesuffix(".pom") + ".module") in entries})
        logs = [l.strip() for l in log.splitlines()
                if "ersisted dependency lock state" in l or l.startswith("BUILD SUCCESSFUL")]
        licenses = parse(z, "r10-archived-licenses.json")
        result = {
            "archive_members_crc_verified": len(z.namelist()), "r08_members_crc_verified": len(base.namelist()),
            "r10_archive_sha256": PINS["r10.zip"][1], "trace_sha256": fresh["sha256"],
            "rollback_copy_xml_sha256": digest(restored),
            "approved_poms": [{"coordinate": c, "file": n, "sha256": entries[c, n]} for c, n in APPROVED],
            "named_tasks_executed": exact, "named_tasks_count": len(exact), "write_locks_exit": receipt["exit"],
            "matched_gradle_result_lines": logs,
            "lockfiles_exported": [n for n in z.namelist() if n.endswith(".lockfile")],
            "unlisted_requests": report, "stage": stage["stage"],
            "verification_rejections": stage["verification_identities"],
            "repository_counts": dict(Counter(x["url"].split("/")[2] for x in report)),
            "r08_route_overlap_count": sum(x["already_observed_in_r08_same_route"] for x in report),
            "same_coordinate_module_listed_count": sum(x["listed_module_for_same_coordinate"] for x in report),
            "licenses": licenses,
            "clean_replay_present": "strict-pilot.log" in z.namelist(), "gradle_executed_by_readback": False,
        }
    out = Path(os.environ["EVIDENCE"])
    out.mkdir(exist_ok=True)
    (out / "r10-readback.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("GPT12_R10_READBACK " + json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
