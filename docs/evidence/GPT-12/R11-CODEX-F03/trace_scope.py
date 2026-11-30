"""Reconcile published metadata with R10 archive requests. Do not execute Gradle."""

import gzip
import json
from pathlib import Path
import re
import sys


def main():
    from readback_r10 import archive, parse
    from coverage_inventory import trace_index
    from capture import digest, save
    root, out = map(Path, sys.argv[1:3])
    rows = json.loads((root / "r10-routes.json").read_bytes())["identities"]
    focus = re.compile(r"kotlinx-coroutines-core(?:-jvm)?[-/:]1\.(?:8|9)\.0")
    with archive(root / "r10.zip") as z:
        summary = parse(z, "write-locks-trace-summary.json")
        trace, = summary["traces"]
        raw = gzip.decompress(z.read(trace["raw_artifact"]))
        if digest(raw) != trace["sha256"] or len(raw) != trace["bytes"]:
            raise ValueError("Original trace mismatch")
        starts, finishes, progress = trace_index(raw.decode().splitlines())
        positive, related, mapping = {}, [], []
        for op, item in starts.items():
            location = (item.get("details") or {}).get("location")
            if not isinstance(location, str):
                continue
            result = finishes.get(op, {}).get("result") or {}
            size = result.get("bytesRead") if isinstance(result, dict) else None
            record = {"id": op, "parent": item.get("parentId"), "location": location, "bytes_read": size}
            if focus.search(location) and not re.search(r"https?://[^/\s]*@|\?", location):
                related.append(record)
            if type(size) is int and size > 0:
                positive.setdefault(location, []).append((op, item.get("parentId"), size))
        for row in rows:
            pom_url = row["route"]
            mod_url = pom_url[:-4] + ".module"
            pairs = [{"pom_operation": p, "module_operation": m, "parent": pp,
                      "pom_bytes": ps, "module_bytes": ms}
                     for p, pp, ps in positive.get(pom_url, []) for m, mp, ms in positive.get(mod_url, [])
                     if pp is not None and pp == mp and finishes[p]["endTime"] <= starts[m]["startTime"]]
            mapping.append({"coordinate": row["coordinate"], "pom_url": pom_url, "module_url": mod_url,
                            "same_parent_after_pom_read": pairs})
        if len(mapping) != 30 or not all(r["same_parent_after_pom_read"] for r in mapping):
            raise ValueError("R10 paired requests differ")
        graph_refs = []
        root_name = "org.jetbrains.kotlinx:kotlinx-coroutines-core:1.8.0"
        for name in z.namelist():
            if name.startswith("lock-graph-parts/") and name.endswith(".json"):
                document = z.read(name)
                if root_name.encode() in document:
                    graph_refs.append(name)
        extra = "https://repo.maven.apache.org/maven2/org/jetbrains/kotlinx/kotlinx-coroutines-core/1.8.0/kotlinx-coroutines-core-1.8.0.module"
        result = {"trace_sha256": digest(raw), "archived_graph_parts_containing_root_coordinate": graph_refs,
                  "root_1_8_positive_reads": positive.get(extra, []),
                  "root_1_8_url": extra,
                  "root_1_8_resource_attempts": [r for r in related if "/kotlinx-coroutines-core/1.8.0/" in r["location"]],
                  "archive_graph_text_search_only": True, "selected_source": "NOT_ESTABLISHED",
                  "paired_count": len(mapping), "pairs": mapping, "operations": len(starts),
                  "scope": "R10_START_LOCATION_READ_BYTES_ONLY"}
    save(out / "r10-request-reconciliation.json", result)
    print("GPT12_R11_TRACE_RECONCILIATION " + json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
