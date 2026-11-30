"""Reopen exact R13 inputs and produce R14 read-only evidence."""

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import gzip
import io
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

from product_entry import BASE, XML, original_files, project, write_copy
from projection import identity, load, route, save, sha
from supplement import zip_match
from trace_guard import checked, event_reads, lifecycle, session_reads


ARCHIVES = {
    15357811193: "bd59b8c54c2081b93cd3e7458f4ac9064341eb74612a7be3ab97a126558cc7fd",
    15356677543: "284c3d0cb585953b7ac0ec0bdad94a7c73ec74915ae313a9cc8c8106bbe57d00",
    15357167481: "23475de56bc18072cc3fbd1bf26f3c847f5aa7032fb575763c88ee4f317d7600",
    15357525695: "8e44cf02579c1fcd860b8852fad49b3eee4a4af8bfe5552c635ced68e746c2b8",
    15349222080: "704297e765687bb041b0954f76a586be0130ad10ca2debfb290f69e0fe2410c8",
    15353133725: "b49ea22c0e47130d1683fe659590683f4271a509e4ac7c958973c1bec0717cce",
    15358080044: "e12d7dfe5932ca6f296d83827db4bf1538d70170a97db2648a7b1db7dbba13a9",
}
INDEX = "87987100d10afb477555ff3c3b10474f8e873b54f191883e90e7890fd0925130"
COROUTINE = "org.jetbrains.kotlinx:kotlinx-coroutines-core"
OPEN = {COROUTINE + x for x in (":1.9.0", "-jvm:1.8.0", "-jvm:1.9.0")}
SCOPE = {
    "prior-approval.json": ("f7de1bf5a668364aefdf759971d6ae95a87b2b630fbe3946e2cf75ade3ca290b", 8),
    "lead-approval.json": ("1ad705548de7e8b7b2081ec0feefafadae9745c1061a921dffccf865176f626d", 36),
    "lead-r14.json": ("3c2d959c02e4fc06ae291a6c09479d04a52aaf4409cb7a7ad6f445bf38d341b6", 10),
}


def xml_entries(raw):
    checked(sha(raw) == XML, "Frozen verification XML differs")
    ns = "{https://schema.gradle.org/dependency-verification}"
    tree = ET.fromstring(raw)
    config = tree.find(ns + "configuration")
    checked(config.findtext(ns + "verify-metadata") == "true" and
            config.findtext(ns + "verify-signatures") == "false", "Frozen Gradle policy differs")
    pins = {}
    for node in tree.findall(f"{ns}components/{ns}component"):
        coord = ":".join(node.attrib[k] for k in ("group", "name", "version"))
        for artifact in node.findall(ns + "artifact"):
            key = coord, artifact.attrib["name"]
            pin, = artifact.findall(ns + "sha256")
            checked(key not in pins, "Duplicate verification XML entry")
            pins[key] = pin.attrib["value"]
    checked(len(pins) == 359, "Verification XML count differs")
    return pins


def reopen(archives, r13, r14):
    raw = archives[15357811193].read("sealed-body-inventory.json")
    checked(sha(raw) == INDEX, "Frozen inventory differs")
    index = load(raw)
    paths, bodies, rows, misses = set(), {}, {}, {}
    for row in index["bodies"]:
        key = row["coordinate"], row["file"]
        source, = row["sources"]
        path = source["route"]
        checked(key not in rows and path not in paths and route(source["source_url"]) == path
                and identity(path) == key and source["member"] == "quarantine" + path
                and key[0] != COROUTINE + ":1.8.0", "Invalid or repeated corpus identity")
        data = archives[source["artifact"]].read(source["member"])
        checked(len(data) == source["bytes"] and sha(data) == row["sha256"] == source["sha256"],
                "Immutable archive body differs")
        rows[key], bodies[path] = row, data
        paths.add(path)
    for entry in index["proposed_exact_misses_not_admitted"]:
        path = entry["route"]
        checked(entry["method"] == "GET" and entry["status"] == 404 and path not in paths
                and path not in misses and route(entry["source_url"]) == path
                and entry["original_operations"], "Invalid exact 404 route")
        misses[path] = entry
    checked(len(rows) == 389 and len(misses) == 155, "Frozen corpus or miss count differs")
    staged = original_files(archives[15349222080])
    pins = xml_entries(staged["gradle/verification-metadata.xml"])
    checked(all(row["frozen_pin"] == (pins.get(key) == row["sha256"]) for key, row in rows.items())
            and pins.keys() <= rows.keys(), "Frozen verification XML does not match corpus")
    extra = rows.keys() - pins.keys()
    checked(len(extra) == 30 and all(k[1].endswith(".pom") for k in extra), "Redirect POM set differs")
    approved = {}
    codex = archives[15353133725]
    for name, (digest, count) in SCOPE.items():
        data = ((r14 if count == 10 else r13) / name).read_bytes()
        checked(sha(data) == digest, "Exact approval manifest differs: " + name)
        approvals = load(data)["approved"]
        checked(len(approvals) == count, "Approval count differs")
        for item in approvals:
            key = item["coordinate"], item["file"]
            checked(key not in approved and key[0] not in OPEN, "Duplicate or unresolved approval")
            source, = rows[key]["sources"]
            checked(item.get("path", source["route"]) == source["route"]
                    and item.get("url", source["source_url"]) == source["source_url"]
                    and item.get("bytes", source["bytes"]) == source["bytes"]
                    and item["sha256"] == source["sha256"], "Exact lead approval differs from corpus")
            member = "official-bytes/" + key[0].replace(":", "/") + "/" + key[1]
            original = codex.read(member)
            checked(original == bodies[source["route"]], "Approved published original differs from corpus")
            if item.get("signature_sha256") is not None:
                checked(sha(codex.read(member + ".asc")) == item["signature_sha256"],
                        "Approved signature original differs")
            else:
                checked(count == 10 and key[0].startswith("com.android.tools.build.jetifier:")
                        and archives[15356677543].read("aosp-" + key[1]) == original,
                        "Approved Jetifier distribution bytes differ")
            approved[key] = item
    held = {k for k in rows if k[0] in OPEN and k[1].endswith((".pom", ".module"))}
    checked(len(approved) == 54 and len(held) == 6 and not held & approved.keys()
            and extra - approved.keys() == held & extra, "Trust inventory differs")
    return index, rows, bodies, misses, staged, approved, held


def trace_review(archives, rows, misses):
    candidate = archives[15349222080]
    record, = load(candidate.read("write-locks-trace-summary.json"))["traces"]
    raw = gzip.decompress(candidate.read(record["raw_artifact"]))
    checked(len(raw) == record["bytes"] and sha(raw) ==
            "d88e4136baaa77cfbdde24eecf75db37810ceddd0bd67d240a7faaed93c481be", "Product trace bytes differ")
    starts, ends, progresses = lifecycle(raw)
    checked((len(starts), len(ends), len(progresses)) == (11581, 11581, 170572), "Product trace counts differ")
    for item in misses.values():
        for op in item["original_operations"]:
            checked((starts[op].get("details") or {}).get("location") == item["source_url"],
                    "Original GET miss route differs")
    lab = archives[15358080044]
    raw = lab.read("neutral-trace.jsonl")
    checked(sha(raw) == "69d8b8bc562c9ce761ad2142d8658ae9e9be0b62e997c55deacf315b469e343c", "Neutral trace bytes differ")
    receipt = load(lab.read("neutral-sealed-receipt.json"))["body"]
    start, end, progress = lifecycle(raw)
    checked((len(start), len(end), len(progress)) == (244, 244, 72), "Neutral trace counts differ")
    session = receipt["session"]
    positive = [e for e in receipt["events"] if e["method"] == "GET" and e["status"] == 200]
    endpoints = {v.split("/" + session + "/", 1)[0] for s in start.values()
                 if isinstance(v := (s.get("details") or {}).get("location"), str)
                 and v.startswith("http:")}
    endpoint, = endpoints
    actual = session_reads(start, end, endpoint, session, {e["path"]: e["bytes"] for e in positive})
    checked(sum(actual.values()) == 12 and len(receipt["events"]) == 20 and
            actual == event_reads(receipt["events"], session, historical_fixture=True), "Historical neutral receipt differs")
    return {"product": [len(starts), len(ends), len(progresses)], "neutral": [len(start), len(end), len(progress)],
            "neutral_positive_requests": 12, "historical_hmac_recomputed": False}


def notices(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as bundle:
        result = {}
        for item in bundle.infolist():
            leaf = item.filename.lower().rsplit("/", 1)[-1]
            if not leaf.startswith(("notice", "license", "copying", "third-party")) or item.is_dir():
                continue
            checked(item.file_size <= 2_000_000 and item.filename not in result, "Invalid notice entry")
            result[item.filename] = sha(bundle.read(item))
        return result


def input_inventory(rows, bodies, approved, held):
    licenses, parents = {}, {}
    for key, row in rows.items():
        if not key[1].endswith(".pom"):
            continue
        source, = row["sources"]
        body = bodies[source["route"]]
        checked(b"<!DOCTYPE" not in body.upper() and b"<!ENTITY" not in body.upper(), "Unexpected POM XML declaration")
        root = ET.fromstring(body)
        for element in root.iter():
            element.tag = element.tag.rsplit("}", 1)[-1]
        parent = root.find("parent")
        if parent is not None:
            parents[key[0]] = ":".join(parent.findtext(t, "") for t in ("groupId", "artifactId", "version"))
        licenses[key[0]] = [{"name": x.findtext("name"), "url": x.findtext("url")}
                            for x in root.findall("licenses/license") if x.findtext("name")]
    def lineage(coord):
        seen = set()
        while coord and coord not in seen:
            if licenses.get(coord):
                return coord, licenses[coord]
            seen.add(coord)
            coord = parents.get(coord)
        return None, []
    results = []
    for key, row in rows.items():
        source, = row["sources"]
        origin, license_rows = lineage(key[0])
        name = key[1]
        bundle_notes = notices(bodies[source["route"]]) if name.endswith((".jar", ".aar", ".zip")) else None
        results.append({"coordinate": key[0], "file": name, "sha256": row["sha256"], "source": source,
                        "historical_gradle_pin": row["frozen_pin"], "exact_lead_approval": key in approved,
                        "publisher_hold": key in held, "license_source": origin, "declared_licenses": license_rows,
                        "notice_and_license_members": bundle_notes})
    return {"scope": "PRE-EXECUTION_INPUT_INVENTORY_NOT_RELEASE_SBOM", "files": results,
            "counts": {"files": len(results), "declared_license_evidence": sum(bool(x["declared_licenses"]) for x in results),
                       "no_declared_license_found": sum(not x["declared_licenses"] for x in results),
                       "embedded_notices_or_licenses": sum(bool(x["notice_and_license_members"]) for x in results)}}


def main(args):
    out = args.output
    with ExitStack() as stack:
        archives = {i: stack.enter_context(zip_match(args.archives / f"{i}.zip", digest))
                    for i, digest in ARCHIVES.items()}
        index, rows, bodies, misses, staged, approvals, held = reopen(archives, args.r13, args.r14)
        save(out / "exact-readback.json", {"archive_sha256": ARCHIVES, "bodies": len(bodies), "GET_404": len(misses),
             "approved": sorted(approvals), "locked_pending": sorted(held),
             "locks_and_xml": {p: {"sha256": sha(v), "bytes": len(v)} for p, v in staged.items()},
             "product_gradle": "NOT_RUN"})
        save(out / "input-inventory.json", input_inventory(rows, bodies, approvals, held))
        save(out / "trace-readback.json", trace_review(archives, rows, misses))
        if args.product:
            from historical_scripts import candidate_scripts, CANDIDATE_PINS
            base = {name: (args.product / name).read_bytes() for name in BASE}
            candidate = candidate_scripts(base)
            # This port and session are inert. No service or launcher is created.
            sample = project(base, candidate, CANDIDATE_PINS, "http://127.0.0.1:1", "d" * 32)
            write_copy(out / "inert-product-scripts", {**sample, **staged})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for option in ("archives", "r13", "r14", "output", "product"):
        parser.add_argument("--" + option, type=Path, required=option != "product")
    main(parser.parse_args())
