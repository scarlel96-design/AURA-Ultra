"""Check a synthetic theme acceptance inventory, not actual rendering evidence."""
import argparse
import itertools
import json
import re
import sys
from pathlib import Path

import theme_contract as tc
from committed_build_inputs import clean_commit
from signature_dev_bundle import sha
from profile_contract import unique_object

MAX_BYTES = 12 * 1024 * 1024
KIND = "synthetic-theme-inventory-v1"


def build(catalog, source_commit):
    """Build expected records from a validated catalog and trusted source identity."""
    tc.require(isinstance(source_commit, str) and re.fullmatch(r"[0-9a-f]{40}", source_commit),
               "Invalid source commit")
    rows = []
    for theme in sorted(catalog["themes"], key=lambda t: t["id"]):
        for size in tc.DIAMETERS:
            projected = tc.project_layout(catalog["layout"], size)
            for version, quality, contrast, reduced, state in itertools.product(
                    (2, 3, 4, 5), tc.QUALITIES, (False, True), (False, True), tc.DATA_STATES):
                decision = tc.resolve(theme, projected, version, quality, contrast, reduced, state)
                for locale, hours in itertools.product(catalog["locales"], catalog["hourFormats"]):
                    key = [theme["id"], size, version, quality, contrast, reduced, state, locale, hours]
                    rows.append([key, sha(tc.canonical([key, decision]))])
    return {"schemaVersion": 1, "kind": KIND, "sourceCommit": source_commit,
            "catalogSha256": sha(tc.canonical(catalog)), "records": rows}


def check(raw, expected):
    """Compare untrusted bytes with a separately built, trusted inventory."""
    tc.require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_BYTES, "Invalid inventory size")
    actual = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                        parse_constant=tc.reject_constant)
    tc.exact_keys(actual, {"schemaVersion", "kind", "sourceCommit", "catalogSha256", "records"},
                  "theme inventory")
    tc.require(type(actual["schemaVersion"]) is int and actual["schemaVersion"] == 1,
               "Unsupported schema")
    for field in ("kind", "sourceCommit", "catalogSha256"):
        tc.require(type(actual[field]) is str and actual[field] == expected[field],
                   "Inventory identity mismatch: " + field)
    rows = actual["records"]
    tc.require(isinstance(rows, list) and len(rows) == len(expected["records"]),
               "Incomplete or excessive inventory")
    remaining = {tc.canonical(key): digest for key, digest in expected["records"]}
    for row in rows:
        tc.require(isinstance(row, list) and len(row) == 2 and isinstance(row[0], list)
                   and len(row[0]) == 9 and type(row[1]) is str, "Invalid record")
        key = tc.canonical(row[0])
        tc.require(key in remaining, "Duplicate or unsupported record key")
        tc.require(row[1] == remaining.pop(key), "Decision digest mismatch")
    tc.require(not remaining, "Missing records")
    return {"kind": KIND, "sourceCommit": expected["sourceCommit"],
            "catalogSha256": expected["catalogSha256"], "records": len(rows),
            "scope": "synthetic inventory only; actual visual and runtime evidence NOT RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--emit", action="store_true", help="Emit expected synthetic inventory")
    group.add_argument("--check", type=Path, help="Check an independently supplied inventory")
    args = parser.parse_args()
    source_commit = clean_commit(tc.ROOT)
    catalog = tc.parse(tc.safe_path(tc.ROOT, tc.FIXTURE).read_bytes())
    expected = build(catalog, source_commit)
    if args.emit:
        sys.stdout.buffer.write(tc.canonical(expected) + b"\n")
    else:
        with args.check.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        print("THEME_INVENTORY_RESULT " + tc.canonical(check(raw, expected)).decode("ascii"))


if __name__ == "__main__":
    main()
