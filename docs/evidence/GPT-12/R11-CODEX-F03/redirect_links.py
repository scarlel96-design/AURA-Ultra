"""Validate the two frozen multiplatform links before the first Gradle diagnostic."""

import argparse
import json
from pathlib import Path
import sys
from urllib.parse import urljoin

from capture import digest, fetch, save
from readback import archive


EXPERIMENT = (867195, "b49ea22c0e47130d1683fe659590683f4271a509e4ac7c958973c1bec0717cce")
REVIEW = (23720, "3a03191649748b16ae1450621b92377c4b8648b83f441465d030a6b3736c7cbe")
G = "org.jetbrains.kotlinx"
BASE = "https://repo.maven.apache.org/maven2/org/jetbrains/kotlinx/"
ROOT, JVM = "kotlinx-coroutines-core", "kotlinx-coroutines-core-jvm"
VERSIONS = {"1.8.0", "1.9.0"}


def gav(record):
    return ":".join(record[k] for k in ("group", "module", "version"))


def run(experiment, review, out, r10):
    sys.path.insert(0, str(r10))
    from approved_poms import index
    with archive(experiment, *EXPERIMENT) as z, archive(review, *REVIEW) as old:
        rows = json.loads(old.read("r11-review/metadata-ledger.json"))
        cases = json.loads(old.read("r11-review/redirect-fixture.json"))
        xml = z.read("verification-metadata.359.xml")
        pinned = index(xml)
        if len(pinned) != 359 or digest(xml) != "2a4961934ebb93fa9060fb11f438f5a62681a0c08b393f3e728aaa3c7f8bde06":
            raise ValueError("359 candidate differs")
        expected = {f"{G}:{JVM}:{v}" for v in VERSIONS}
        if {r["coordinate"] for r in rows if not r["module"].get("component_matches")} != expected:
            raise ValueError("Unexpected component differences")
        result = []
        for v in sorted(VERSIONS):
            leaf = next(x for x in rows if x["coordinate"] == f"{G}:{JVM}:{v}")
            jvm = leaf["module"]
            path = "official-bytes/" + leaf["coordinate"].replace(":", "/") + "/" + jvm["path"]
            raw = z.read(path)
            if digest(raw) != jvm["frozen_sha256"]:
                raise ValueError("Variant bytes differ")
            leaf_meta = json.loads(raw)
            root_name = f"{ROOT}-{v}.module"
            root_gav = f"{G}:{ROOT}:{v}"
            root_url = f"{BASE}{ROOT}/{v}/{root_name}"
            root_path = out / root_name
            root_row = next((x for x in rows if x["coordinate"] == root_gav), None)
            if root_row is not None:
                module = root_row["module"]
                path = "official-bytes/" + root_gav.replace(":", "/") + "/" + module["path"]
                root_raw = z.read(path)
                root_path.write_bytes(root_raw)
                acquisition = {k: module[k] for k in ("url", "sha256", "bytes")}
            else:
                acquisition = fetch(root_url, root_path, 2097152)
                root_raw = root_path.read_bytes() if root_path.exists() else b""
            root_sha = pinned.get((root_gav, root_name))
            row = {"requested": leaf["coordinate"], "variant_url": jvm["url"],
                   "variant_sha256": digest(raw), "component": leaf_meta.get("component"),
                   "root_intake": acquisition, "root_expected_sha256": root_sha,
                   "root_matches_frozen": bool(root_sha and digest(root_raw) == root_sha),
                   "reciprocal_variants": []}
            leaf_component = leaf_meta.get("component") or {}
            if root_raw:
                root_data = json.loads(root_raw)
                if gav(root_data.get("component") or {}) == root_gav:
                    for variant in root_data.get("variants", []):
                        at = variant.get("available-at") or {}
                        if at and gav(at) == leaf["coordinate"] and urljoin(root_url, at["url"]) == jvm["url"]:
                            row["reciprocal_variants"].append(variant["name"])
            row["exact_link_verified"] = (gav(leaf_component) == root_gav
                and urljoin(jvm["url"], leaf_component.get("url", "")) == root_url
                and row["root_matches_frozen"] and bool(row["reciprocal_variants"]))
            leaf["module"]["exact_frozen_reciprocal_variant_link"] = row["exact_link_verified"]
            result.append(row)
        save(out / "variant-links.json", result)
        save(out / "metadata-ledger.json", rows)
        save(out / "redirect-fixture.json", cases)
        print("GPT12_R11_VARIANT_LINKS " + json.dumps(result, sort_keys=True), flush=True)
        if not all(r["exact_link_verified"] for r in result):
            raise SystemExit(1)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("experiment", "review", "out", "r10"):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    run(a.experiment, a.review, a.out, a.r10)
