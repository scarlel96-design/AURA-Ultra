"""Trace one pinned Strict diagnosis without altering the frozen XML."""

import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from coverage_inventory import analyze, digest, frozen

AUDIT_SHA = "fa74ed550565fef3d8d3aa11457d8cea0fdedfa4"
R07_ZIP_SHA = "78165d7eabbe2429b220bdeec46a889efe308fe9c46b452a2128e5f2a94df74a"
XML_NAME = "verification-metadata.UNREVIEWED.xml"
POMS = {"groovy-bom-4.0.29.pom", "junit-bom-5.13.3.pom"}
TARGETS = (("org.apache.groovy", "groovy-bom", "4.0.29"), ("org.junit", "junit-bom", "5.13.3"))
REDACT = re.compile(
    rb"https?://[^\s/\"<>]*@|https?://[^\s\"<>]+\?[^\s\"<>]+"
    rb"|\b(?:gh[pousr]_|github_pat_|Bearer\s+)[A-Za-z0-9_\-]{9,}"
    rb"|-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----", re.I)


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def baseline(inputs, out):
    from frozen_inputs import read_bundle
    from audit_gradle_lock_pilot import read_graph_parts, compare_graphs
    r05_xml, _rows, graph, _osv, r05 = read_bundle(inputs / "r05.zip")
    raw = (inputs / "r07.zip").read_bytes()
    if digest(raw) != R07_ZIP_SHA:
        raise ValueError("Original R07 ZIP digest mismatch")
    with zipfile.ZipFile(inputs / "r07.zip") as z:
        members = z.namelist()
        if len(members) != 30 or len(set(members)) != 30 or z.testzip():
            raise ValueError("Original R07 ZIP count, uniqueness, or CRC mismatch")
        vm = z.read(XML_NAME)
        current = frozen(vm)
        if len(r05) != 351 or len(current.keys() - r05.keys()) != 6:
            raise ValueError("Original R05/R07 identity count drift")
        if any(current.get(k) != v for k, v in r05.items()):
            raise ValueError("Original 351 checksums changed")
        missing = {name for name in POMS if not any(key[1] == name for key in current)}
        if missing != POMS or not all(any(key[1] == n.replace(".pom", ".module")
                                          for key in current) for n in POMS):
            raise ValueError("Historical BOM identity drift")
        summary = json.loads(z.read("strict-summary.json"))
        if summary.get("sourceCommit") != AUDIT_SHA or summary.get("metadataSha256") != digest(vm):
            raise ValueError("Original R07 summary pin mismatch")
        html = [n for n in members if n.endswith("/dependency-verification-report.html")]
        log = z.read("write-locks.log")
        if not html or not all(n.encode() in log and any(n.encode() in z.read(h) for h in html)
                               for n in POMS):
            raise ValueError("Both BOM failures must occur in original log and HTML")
        with tempfile.TemporaryDirectory(prefix="r08-original-graph-") as tmp:
            part_paths = [n for n in members if n.startswith("lock-graph-parts/")
                          and n.endswith(".json") and n.count("/") == 1]
            if len(part_paths) != 3:
                raise ValueError("Original R07 graph part count mismatch")
            for name in part_paths:
                (Path(tmp) / name.rsplit("/", 1)[1]).write_bytes(z.read(name))
            resolved = read_graph_parts(Path(tmp), (":", ":apps", ":apps:watchface"))
            additions = compare_graphs(graph, resolved, "android")
        if (len(graph) != 86 or len(resolved) != 87
                or additions != [(":apps:watchface", "project", "androidApis")]):
            raise ValueError("Original R07 androidApis delta mismatch")
    write_json(out / "r07-baseline.json", {
        "source": AUDIT_SHA, "r07_zip_sha256": digest(raw), "zip_members": 30,
        "r05_xml_sha256": digest(r05_xml), "r07_xml_sha256": digest(vm),
        "prior_checksums_unchanged": 351, "additional": 6, "frozen_total": len(current),
        "original_graph_keys": len(graph), "r07_graph_keys": len(resolved),
        "additional_empty_configuration": additions, "missing_poms": sorted(missing),
        "original_commands": summary["commands"], "original_fixture": summary["fixture"],
        "trust": "UNREVIEWED",
    })
    return current, vm


def collect_trace(raw_dir, out, known):
    files, requests = [], []
    for path in sorted(raw_dir.glob("*.jsonl")):
        raw_bytes = path.read_bytes()
        item = {"file": path.name, "sha256": digest(raw_bytes), "bytes": len(raw_bytes)}
        if not REDACT.search(raw_bytes):
            with path.open("rb") as source, gzip.open(out / (path.name + ".gz"), "wb") as output:
                shutil.copyfileobj(source, output)
            item["raw_artifact"] = path.name + ".gz"
        else:
            item["raw_artifact"] = "WITHHELD_POTENTIALLY_SENSITIVE"
        try:
            parsed = analyze(raw_bytes.decode("utf-8").splitlines(), known)
        except (UnicodeDecodeError, ValueError) as exc:
            item["parser_error"] = str(exc)
        else:
            write_json(out / (path.name + ".inventory.json"), parsed)
            item["operations"] = parsed["operation_count"]
            item["progress_events"] = parsed["progress_event_count"]
            item["request_records"] = len(parsed["requests"])
            for row in parsed["requests"]:
                if row["artifact"] in POMS:
                    requests.append({"trace": path.name, **row})
        files.append(item)
    status = ("OBSERVED_ONLY" if any(x.get("operations") for x in files)
              else "TRACE_CAPTURE_OR_PARSE_BLOCKED")
    result = {"source": AUDIT_SHA, "status": status, "trace_files": files,
              "bom_requests": requests, "previous_hashes_modified": 0, "trust": "UNREVIEWED"}
    write_json(out / "r08-trace-summary.json", result)
    print("GPT12_R08_TRACE " + json.dumps(result, sort_keys=True), flush=True)


def collect_cache(env, out):
    base = Path(env["GRADLE_USER_HOME"]) / "caches/modules-2/files-2.1"
    dest = out / "bom-gradle-cache"
    dest.mkdir()
    rows = []
    for group, module, version in TARGETS:
        pom = f"{module}-{version}.pom"
        for path in sorted((base / group / module / version).glob("*/" + pom)):
            raw = path.read_bytes()
            if not 0 < len(raw) <= 2_000_000:
                raise ValueError("Unexpected Gradle cached POM length")
            sha = digest(raw)
            file = sha + "-" + pom
            (dest / file).write_bytes(raw)
            rows.append({"coordinate": ":".join((group, module, version)), "file": file,
                         "sha256": sha, "bytes": len(raw),
                         "source": "EXACT_PRIVATE_GRADLE_CACHE_ROUTE_REQUIRES_TRACE"})
    result = {"entries": rows, "trust": "UNREVIEWED"}
    write_json(out / "r08-gradle-cache.json", result)
    print("GPT12_R08_CACHE " + json.dumps(result, sort_keys=True), flush=True)


def main():
    checkout = Path(os.environ["R07_WORKTREE"]).resolve()
    src = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=checkout, text=True).strip()
    if src != AUDIT_SHA:
        raise ValueError("Original R07 source pin mismatch")
    sys.path.insert(0, str(checkout / "docs/evidence/GPT-12/R03/tools"))
    import run_strict
    out = Path(os.environ["EVIDENCE"]).resolve()
    out.mkdir(exist_ok=True)
    inputs = Path(os.environ["FROZEN_INPUT"]).resolve()
    known, vm = baseline(inputs, out)
    # Use the exact archived XML. Keep the runner's independent identity/digest checks.
    run_strict.prepare = lambda *_args: vm
    with tempfile.TemporaryDirectory(prefix="aura-r08-trace-") as trace_dir:
        raw_dir = Path(trace_dir)
        original = run_strict.run_logged
        trace_calls = 0

        def trace_once(command, cwd, env, path):
            nonlocal trace_calls
            if path.name == "write-locks.log":
                trace_calls += 1
                if trace_calls != 1 or "--dependency-verification=strict" not in command:
                    raise ValueError("Unexpected Strict tracing invocation")
                command = [command[0], "-Dorg.gradle.internal.operations.trace.dir=" + str(raw_dir),
                           "-Dorg.gradle.internal.operations.trace.tree=false", *command[1:]]
                assert not os.environ.get("GH_TOKEN")
                write_json(out / "r08-strict-command.json",
                           {"command": command, "cwd": str(cwd), "source": src})
                try:
                    return original(command, cwd, env, path)
                finally:
                    collect_cache(env, out)
            return original(command, cwd, env, path)

        run_strict.run_logged = trace_once
        try:
            run_strict.main()
        finally:
            collect_trace(raw_dir, out, known)


if __name__ == "__main__":
    main()
