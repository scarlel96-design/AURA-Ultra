"""Reopen all archived bodies and build a single immutable availability index."""

import os
from pathlib import Path
import sys

from compiler_exact import EXPECTED, MAVEN, NAME, SIZE
from projection import identity, load, route, save, sha
from supplement import CORPUS, zip_match


SUPPLEMENT = "23475de56bc18072cc3fbd1bf26f3c847f5aa7032fb575763c88ee4f317d7600"
COMPILER = "8e44cf02579c1fcd860b8852fad49b3eee4a4af8bfe5552c635ced68e746c2b8"
PROBE = "e12d7dfe5932ca6f296d83827db4bf1538d70170a97db2648a7b1db7dbba13a9"
REFS = {15356677543: CORPUS, 15357167481: SUPPLEMENT, 15357525695: COMPILER, 15358080044: PROBE}


def main(inputs, out, r12):
    sys.path.insert(0, str(r12))
    from audit_inputs import xml_pins
    with zip_match(inputs / "initial-corpus.zip", CORPUS) as first, \
         zip_match(inputs / "supplement.zip", SUPPLEMENT) as second, \
         zip_match(inputs / "compiler.zip", COMPILER) as third, \
         zip_match(inputs / "lab.zip", PROBE) as probe:
        xml = xml_pins(first.read("verification-metadata.359.xml"))
        projection = load(first.read("projection.json"))
        supplemental = load(second.read("availability-26.json"))
        negatives = load(second.read("reviewed-negative-candidates.json"))
        c = load(third.read("compiler-exact.json"))
        lab = load(probe.read("neutral-summary.json"))
        if len(xml) != 359 or len(projection) != 389 or len(supplemental) != 26 or len(negatives) != 155:
            raise ValueError("Expected exact archive inventories")
        if c["status"] != "EXACT_AVAILABILITY_ONLY" or c["expected_sha256"] != EXPECTED:
            raise ValueError("Compiler route not established")
        if (lab["command_exit"] != 0 or len(lab["contexts"]) != 5 or lab["product_executed"]
                or sha(probe.read("neutral-trace.jsonl")) != lab["trace_sha256"]):
            raise ValueError("Neutral Gradle evidence differs")
        supplemental_by_key = {(x["coordinate"], x["file"]): x for x in supplemental}
        observed, available, scope, manifest, routes = 0, 0, 0, [], set()
        for row in projection:
            key = row["coordinate"], row["file"]
            if row["candidate_pin"] != (xml.get(key) == row["sha256"]):
                raise ValueError("Projected frozen trust membership differs")
            scope += bool(row["scope_acceptance"])
            items = []

            def add(url, member, archive, identifier, status):
                p = route(url)
                if p in routes or not p or identity(p) != key or member != "quarantine" + p:
                    raise ValueError("Distinct projected route identity required")
                body = archive.read(member)
                if sha(body) != row["sha256"]:
                    raise ValueError("One of the projected bytes differs")
                routes.add(p)
                items.append({"route": p, "source_url": url, "sha256": sha(body), "bytes": len(body),
                              "artifact": identifier, "member": member, "observation": status})

            if row["sources"]:
                for source in row["sources"]:
                    if source.get("content_status") != "EXACT":
                        raise ValueError("One of the observed routes differs")
                    add(source["url"], source["path"], first, 15356677543, "ORIGINAL_PRODUCT_POSITIVE_READ")
                observed += 1
            else:
                entry = supplemental_by_key[key]
                if entry["status"] == "EXACT_AVAILABILITY_ONLY":
                    add(entry["url"], entry["artifact_path"], second, 15357167481, "AVAILABILITY_ONLY")
                elif key == ("org.jetbrains.kotlin:kotlin-compiler-embeddable:2.4.0", NAME):
                    add(MAVEN, "quarantine" + route(MAVEN), third, 15357525695, "AVAILABILITY_ONLY")
                    if items[0]["bytes"] != SIZE:
                        raise ValueError("Compiler size differs")
                else:
                    raise ValueError("Unavailable identity remains")
                available += 1
            manifest.append({"coordinate": key[0], "file": key[1], "sha256": row["sha256"],
                             "frozen_pin": row["candidate_pin"], "scoped_acceptance": row["scope_acceptance"],
                             "sources": items})
        reviewed_misses = []
        seen = set()
        for r in negatives:
            p = route(r["url"])
            key = r["method"], p
            if (key in seen or p in routes or not p or r["method"] not in {"GET", "HEAD"}
                    or r["classification"] != "EXACT_MISS_CANDIDATE_NOT_ADMITTED" or r["current_http"] not in {404, 410}):
                raise ValueError("Reviewed negative conflicts or is incomplete")
            seen.add(key)
            reviewed_misses.append({"method": key[0], "route": p, "status": r["current_http"],
                                    "original_operations": [x["id"] for x in r["observations"]],
                                    "source_url": r["url"]})
        if (observed, available, scope) != (363, 26, 44):
            raise ValueError("Unexpected origin and approval totals")
        receipt = {"bodies_reopened": len(manifest), "routes": len(routes), "pinned_xml_entries": len(xml),
                   "observed_product_identities": observed, "availability_only_identities": available,
                   "scoped_approved_files": scope, "pending_exact_files": 16, "reviewable_misses": len(reviewed_misses),
                   "body_admission": "QUARANTINED_PENDING_LEAD", "miss_admission": "PENDING_LEAD",
                   "product_replay": "NOT_RUN", "archives_sha256": REFS}
        save(out / "sealed-body-inventory.json", {"receipt": receipt, "bodies": manifest,
                                                  "proposed_exact_misses_not_admitted": reviewed_misses})
        save(out / "assembly-receipt.json", receipt)
        import json
        print("GPT12_R13_ASSEMBLY " + json.dumps(receipt, sort_keys=True), flush=True)


if __name__ == "__main__":
    main(Path(os.environ["R13_INPUT"]), Path(os.environ["R13_OUTPUT"]), Path(os.environ["R12_SOURCE"]))
