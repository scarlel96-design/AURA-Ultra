"""Reconcile the archived Strict diagnostic. Do not run Gradle."""

import gzip
import hashlib
import json
import os
import re
import zipfile
from pathlib import Path

PIN = "99400e469daeef70154be2814ca6501a9cc58073e259c7acc63e44f85a9796bb"
TRACE_SHA = "589c2e5c8904fbc1a0e3a61cf22d8bcd0824ef0e46de02b30ba49c667915e652"
EXPECTED_META = "11c3de04e8d215032434d3aaac2872c1870d37656f7023b67b4422c44f35968f"
SECRET_URL = re.compile(r'https?://[^/\s]+@[^\s]+|https?://[^\s"<>]+\?[^\s"<>]+')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def checked_archive(path):
    if path.stat().st_size != 884837 or sha(path.read_bytes()) != PIN:
        raise ValueError("Hosted artifact size or digest mismatch")
    return zipfile.ZipFile(path)


def parse_gpg(raw):
    text = raw.decode("utf-8")
    records = [l.split() for l in text.splitlines() if l.startswith("[GNUPG:] ")]
    valid = [r for r in records if len(r) in (11, 12) and r[1] == "VALIDSIG"]
    return {"validsig": [{"signing_fingerprint": r[2], "digest_algorithm_id": r[9],
                           "primary_fingerprint": r[11] if len(r) == 12 else None}
                          for r in valid],
            "status_codes": [r[1] for r in records]}


def main():
    path = Path(os.environ["R08_ARTIFACT"])
    with checked_archive(path) as z:
        members = z.namelist()
        if len(members) != len(set(members)) or z.testzip():
            raise ValueError("R08 archive duplicate members or bad CRC")

        def j(name):
            return json.loads(z.read(name))

        base = j("r07-baseline.json")
        if (base["r07_xml_sha256"] != EXPECTED_META or base["frozen_total"] != 357
                or base["additional_empty_configuration"] != [[":apps:watchface", "project", "androidApis"]]):
            raise ValueError("Frozen baseline differs")
        pres = j("bom-direct/publisher-evidence.json")
        cached = j("r08-gradle-cache.json")["entries"]
        trace = j("r08-trace-summary.json")
        data = gzip.decompress(z.read(trace["trace_files"][0]["raw_artifact"]))
        if len(data) != 18636686 or sha(data) != TRACE_SHA:
            raise ValueError("Raw trace checksum mismatch")
        focus = {i for row in trace["bom_requests"] for i in [row["id"], *row["callers"]]}
        ops, failure = {}, {}
        for line in data.splitlines():
            event = json.loads(line)
            id_ = event["id"]
            if id_ not in focus:
                continue
            if "startTime" in event:
                ops[id_] = {"name": SECRET_URL.sub("[url redacted]", event["displayName"])[:600],
                            "type": event.get("detailsClassName"), "parent": event.get("parentId")}
            elif "endTime" in event:
                # Only preserve occurrence and HTTP not-found class, not arbitrary exception content.
                failure[id_] = {"failed": bool(event.get("failure")),
                                "not_found": bool(re.search(r"404|not found|MissingResource",
                                                           str(event.get("failure", "")), re.I))}
        if set(ops) != focus:
            raise ValueError("Raw trace and summary IDs differ")
        for row in trace["bom_requests"]:
            if row["event_kind"] != "start" or ((row["operation_result"] == "FAILED") != failure[row["id"]]["failed"]):
                raise ValueError("Raw trace and summary status differ")
        graph = j(trace["trace_files"][0]["file"] + ".inventory.json")
        findings = []
        for item in pres["items"]:
            key = item["coordinate"]
            entry, = [i for i in cached if i["coordinate"] == key]
            direct = item["intake"]
            name = direct["file"]
            left, right = z.read("bom-direct/" + name), z.read("bom-gradle-cache/" + entry["file"])
            signature = z.read("bom-direct/" + item["signature"]["file"])
            if sha(signature) != item["signature"]["sha256"] or sha(left) != direct["sha256"] or sha(right) != entry["sha256"] or left != right:
                raise ValueError("POM or signature raw bytes disagree")
            good = [r for r in trace["bom_requests"] if r["coordinate"] == key and r["operation_result"] == "FINISHED"]
            winner, = good
            if winner["route"] != direct["url"] or winner["sidecar_request"]:
                raise ValueError("Trace and direct route differ")
            findings.append({"coordinate": key, "pom_sha256": sha(left), "pom_bytes": len(left),
                             "signature_sha256": sha(signature), "matched_central_operation": winner["id"],
                             "central_url": winner["route"], "license_declarations": item["declarations"]["licenses"]})
        run_log = z.read("write-locks.log").decode("utf-8")
        lines = [SECRET_URL.sub("[url redacted]", l) for l in run_log.splitlines()
                 if re.search(r"parseWff2DebugLocalResources|androidApis|groovy-bom-4\.0\.29\.pom"
                              r"|junit-bom-5\.13\.3\.pom|BUILD FAILED", l)]
        if not all(sub in "\n".join(lines) for sub in
                   ("androidApis", "groovy-bom-4.0.29.pom", "junit-bom-5.13.3.pom")):
            raise ValueError("Exact build failure diagnostics missing")
        packet = z.read("bom-direct/junit-bom-signature-packet.log").decode("utf-8")
        signs = {"distribution": parse_gpg(z.read("signature-status.log")),
                 "wrapper": parse_gpg(z.read("wrapper-signature.log")),
                 "groovy": parse_gpg(z.read("bom-direct/groovy-bom-asf-key-verification.log")),
                 "junit_packet_claim_only": [l.strip() for l in packet.splitlines()
                                             if re.search(r"issuer fpr|issuer key ID|digest algo|\bkeyid\b", l, re.I)]}
        result = {"archive_sha256": PIN, "members_crc_pass": len(members),
                  "trace_sha256": TRACE_SHA, "trace_status": trace["status"],
                  "trace_integrity_counts": {k: len(graph[k]) for k in
                                             ("invalid_operation_times", "invalid_progress_times", "orphan_progress",
                                              "unfinished_operations", "unmatched_finishes")},
                  "baseline": base, "pom_reconciliations": findings,
                  "operation_ancestry": ops, "resource_finishes": failure,
                  "gradle_failure_excerpt": lines[:24], "signatures": signs,
                  "trust_approved": False, "gradle_executed_in_readback": False}
    print("GPT12_R08_READBACK " + json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
