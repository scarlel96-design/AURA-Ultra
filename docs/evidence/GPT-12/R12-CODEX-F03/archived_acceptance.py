"""Exercise actual archived inputs over loopback and retain original build outputs."""

import http.client
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from audit_inputs import archive, artifact_inventory, checked_record, dump, load, sha
from byte_guard import archive_scope, clean_replay_status, loopback
from retention import APKS, LOCKS, snapshot


def send(endpoint, path):
    u = urlsplit(endpoint)
    connection = http.client.HTTPConnection(u.hostname, u.port, timeout=4)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError("Scoped response rejected")
        return response.read(), response.getheader("X-Aura-Verified-SHA256")
    finally:
        connection.close()


def unpack(z, member, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    raw = z.read(member)
    with target.open("xb") as f:
        f.write(raw)
    return raw


def main(inputs, out):
    with archive(inputs / "candidate.zip") as z, TemporaryDirectory(prefix="r12-outputs-") as td:
        root = Path(td)
        work = root / "project"
        graphs = root / "graphs"
        xml = unpack(z, "pre-gate/verification-metadata.xml", work / "gradle/verification-metadata.xml")
        approvals = Path(__file__).with_name("scoped-approval.json").read_bytes()
        guard = archive_scope(inputs / "codex.zip", approvals, xml)
        receipt = load(z.read("pre-gate/capture-receipt.json"))
        products = artifact_inventory(z, receipt)
        if set(products["locks"]) != LOCKS or set(products["apks"]) != APKS:
            raise ValueError("Archived product path inventory differs")
        archived_copies = []
        sizes = []
        cache = {r["coordinate"]: r for r in receipt["metadata_cache"]}
        with loopback(guard) as endpoint:
            for path, spec in guard.routes.items():
                expected = cache[spec.coordinate]["module" if spec.file.endswith(".module") else "pom"]
                index, = expected["copies"]
                file = "pre-gate/cache/" + spec.coordinate.replace(":", "__") + "/" + index["cache_sha1_directory"] + "/" + spec.file
                cached = z.read(file)
                checked_record(cached, index)
                wire, declared = send(endpoint, path)
                if wire != cached or sha(wire) != spec.sha256 or declared != spec.sha256:
                    raise ValueError("Served bytes differ")
                archived_copies.append((path, cached))
                sizes.append((path, len(wire)))
        verified = guard.reconcile(sizes, archived_copies)
        for path in LOCKS:
            unpack(z, "pre-gate/locks/" + path, work / path)
        for path in APKS:
            unpack(z, "pre-gate/apks/" + path, work / path)
        for n, claim in receipt["graphs"].items():
            if n != Path(n).name:
                raise ValueError("Not a graph base name")
            checked_record(unpack(z, "pre-gate/graphs/" + n, graphs / n), claim)
        log = root / "write-locks.log"
        raw_log = unpack(z, "pre-gate/write-locks.log", log)
        checked_record(raw_log, receipt["raw_log"])
        command = load(z.read("write-locks-command.json"))

        def blocked(_):
            raise ValueError("Controlled R12 blocked audit after saving original R11 bytes")

        result = snapshot(work, graphs, log, out / "archive-retention", argv=command["argv"],
                          command_exit=receipt["command_exit"], graph_names=receipt["graphs"],
                          expected_lock_hashes={path: data["sha256"] for path, data in products["locks"].items()},
                          audit=blocked)
        if result["audit_status"] != "BLOCKED" or result["evidence_capture_status"] != "COMPLETE":
            raise ValueError("Archive retention did not complete before audit")
        if result["locks"] != products["locks"] or result["apks"] != products["apks"]:
            raise ValueError("Preserved original bytes differ")
        guard_result = {"approved_http_body_byte_matches": len(verified), "served": verified,
                        "artifact_source": 15349222080, "apks": result["apks"], "locks": result["locks"],
                        "graphs": result["graphs"], "archive_capture_status": result["evidence_capture_status"],
                        "controlled_audit_status": result["audit_status"], "gradle_executed": False,
                        "transport_consumer": "HTTP_CLIENT_SCOPED_ARCHIVE_TEST", **clean_replay_status()}
        dump(out / "guard-and-retention-result.json", guard_result)
        import json
        print("GPT12_R12_GUARD " + json.dumps(guard_result, sort_keys=True), flush=True)


if __name__ == "__main__":
    main(Path(os.environ["R12_INPUT"]), Path(os.environ["R12_OUTPUT"]))
