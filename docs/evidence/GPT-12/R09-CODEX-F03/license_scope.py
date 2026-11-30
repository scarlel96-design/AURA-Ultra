"""Reconcile archived build inputs and identify incomplete NOTICE/SBOM coverage."""

from collections import Counter
import json
import os
import xml.etree.ElementTree as ET
from pathlib import Path

from groovy_signer import ARCHIVE, POM_SHA, checked_archive, digest

R05_SHA = "4a55b7091ef98250a0d5cfc1fecb415e10221d81f840bbc4a582ac3ba3eb9598"
R07_SHA = "78165d7eabbe2429b220bdeec46a889efe308fe9c46b452a2128e5f2a94df74a"
FROZEN = "11c3de04e8d215032434d3aaac2872c1870d37656f7023b67b4422c44f35968f"
NS = {"g": "https://schema.gradle.org/dependency-verification"}
MAVEN = {"m": "http://maven.apache.org/POM/4.0.0"}
POMS = (
    ("org.apache.groovy:groovy-bom:4.0.29", "groovy-bom-4.0.29.pom", POM_SHA,
     "Apache-2.0", "d945b2c8c88b494703454b067c5ea8c2124d5143"),
    ("org.junit:junit-bom:5.13.3", "junit-bom-5.13.3.pom",
     "e3b93e9bb8871969cf11c0e8ff10f507841db1885ca10578e290846f660fd68e",
     "EPL-2.0", "520713de1c3b9bcde051c7c5c707a94c3014572b"),
)


def archive_ledger(old, frozen, trace):
    licenses = json.loads(old.read("licenses.UNREVIEWED.json"))
    raw = frozen.read("verification-metadata.UNREVIEWED.xml")
    if len(licenses) != 202 or digest(raw) != FROZEN:
        raise ValueError("Pinned evidence scope differs")
    tree = ET.fromstring(raw)
    if tree.findtext("g:configuration/g:verify-metadata", namespaces=NS) != "true":
        raise ValueError("Frozen metadata verification differs")
    rows = []
    for c in tree.findall("g:components/g:component", NS):
        coordinate = ":".join(c.attrib[k] for k in ("group", "name", "version"))
        for a in c.findall("g:artifact", NS):
            sha, = [x.attrib["value"] for x in a.findall("g:sha256", NS)]
            rows.append({"coordinate": coordinate, "file": a.attrib["name"], "sha256": sha,
                         "legacy_license_status": licenses.get(coordinate, {}).get("status", "NO_R05_COORDINATE"),
                         "trust": "UNREVIEWED"})
    if len(rows) != 357 or len({(r["coordinate"], r["file"]) for r in rows}) != 357:
        raise ValueError("Frozen identity count differs")
    direct = []
    for c, filename, sha, spdx, notice_blob in POMS:
        if any(r["coordinate"] == c and r["file"] == filename for r in rows):
            raise ValueError("POM was unexpectedly added to frozen verification metadata")
        p = trace.read("bom-direct/" + filename)
        if digest(p) != sha:
            raise ValueError("Direct POM digest differs")
        cached = trace.read("bom-gradle-cache/" + sha + "-" + filename)
        if p != cached:
            raise ValueError("Cached and direct POMs differ")
        model = ET.fromstring(p)
        coord = ":".join(model.findtext("m:" + f, "", MAVEN) for f in ("groupId", "artifactId", "version"))
        if coord != c:
            raise ValueError("Direct POM coordinate differs")
        declarations = [{"name": n.findtext("m:name", namespaces=MAVEN),
                         "url": n.findtext("m:url", namespaces=MAVEN)}
                        for n in model.findall("m:licenses/m:license", MAVEN)]
        direct.append({"coordinate": c, "file": filename, "sha256": sha, "declarations": declarations,
                       "license_normalized": spdx, "upstream_notice_git_blob_r08": notice_blob,
                       "trust": "UNREVIEWED", "verification_listed": False})
    return {"frozen_xml_sha256": FROZEN, "frozen_artifacts": rows, "direct_bom_delta": direct,
            "legacy_artifact_license_counts": dict(Counter(r["legacy_license_status"] for r in rows)),
            "legacy_coordinate_license_counts": dict(Counter(x["status"] for x in licenses.values())),
            "scope": "ARCHIVED_BUILD_INPUTS_ONLY",
            "release_sbom": "NOT_RUN", "release_notice": "NOT_RUN"}


def main():
    p = Path(os.environ["RUNNER_TEMP"])
    with checked_archive(p / "r09-r05.zip", R05_SHA, 294828) as old:
        with checked_archive(p / "r09-r07.zip", R07_SHA, 140831) as frozen:
            with checked_archive(Path(os.environ["R08_TRACE_ARCHIVE"]), ARCHIVE, 884837) as trace:
                result = archive_ledger(old, frozen, trace)
    out = Path(os.environ["EVIDENCE"])
    out.mkdir(exist_ok=True)
    ledger = out / "archived-input-license-ledger.json"
    ledger.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary = {k: v for k, v in result.items() if k != "frozen_artifacts"}
    summary.update({"frozen_artifact_count": len(result["frozen_artifacts"]),
                    "ledger_sha256": digest(ledger.read_bytes())})
    print("GPT12_R09_LICENSE " + json.dumps(summary, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
