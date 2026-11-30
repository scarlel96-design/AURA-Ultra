"""Reconcile Gradle trace requests with a frozen, unreviewed checksum list."""

import argparse
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit

FROZEN_SHA = "11c3de04e8d215032434d3aaac2872c1870d37656f7023b67b4422c44f35968f"
FROZEN_COUNT = 357
NS = {"g": "https://schema.gradle.org/dependency-verification"}
ROOTS = {
    "repo.maven.apache.org": "/maven2/",
    "repo1.maven.org": "/maven2/",
    "dl.google.com": "/dl/android/maven2/",
    "maven.google.com": "/",
    "plugins.gradle.org": "/m2/",
}
ATOM = re.compile(r"[A-Za-z0-9_+.-]+\Z")
URL = re.compile(r'https?://[^\s"<>]+', re.IGNORECASE)
SIDE = re.compile(r"\.(?:asc|sha512|sha256|sha1|md5)$")
RESOURCE = re.compile(r"external\s*resource|download|resource metadata|http (?:get|head)", re.I)
DETAIL_FIELDS = ("location", "uri", "url", "resource", "resourceName")


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def atom(value):
    return isinstance(value, str) and bool(ATOM.fullmatch(value)) and value not in (".", "..")


def metadata(raw):
    root = ET.fromstring(raw)
    if root.tag != "{" + NS["g"] + "}verification-metadata":
        raise ValueError("Invalid Gradle verification namespace")
    if root.findtext("g:configuration/g:verify-metadata", namespaces=NS) != "true":
        raise ValueError("Expected metadata verification")
    if root.findtext("g:configuration/g:verify-signatures", namespaces=NS) != "false":
        raise ValueError("Unexpected frozen R07 signature policy")
    rows = {}
    for c in root.findall("g:components/g:component", NS):
        coord = tuple(c.get(n) for n in ("group", "name", "version"))
        if not all(atom(v) for v in coord):
            raise ValueError("Invalid metadata coordinate")
        for a in c.findall("g:artifact", NS):
            name = a.get("name")
            checks = a.findall("g:sha256", NS)
            if not atom(name) or len(a) != 1 or len(checks) != 1 or len(checks[0]):
                raise ValueError("Invalid artifact checksum record")
            key = (":".join(coord), name)
            sha = checks[0].get("value", "")
            if key in rows or not re.fullmatch("[0-9a-f]{64}", sha):
                raise ValueError("Duplicate or invalid artifact SHA-256")
            rows[key] = sha
    return rows


def frozen(raw):
    if digest(raw) != FROZEN_SHA:
        raise ValueError("Frozen R07 XML SHA-256 mismatch")
    rows = metadata(raw)
    if len(rows) != FROZEN_COUNT:
        raise ValueError("Frozen R07 artifact count mismatch")
    return rows


def route(raw):
    u = urlsplit(raw)
    if not u.hostname:
        raise ValueError("Malformed resource URL")
    host = u.hostname.lower()
    # Keep no credentials, query, fragment, or unknown repository path.
    prefix = ROOTS.get(host)
    if (u.scheme.lower() != "https" or u.username or u.password or u.query or u.fragment
            or u.port not in (None, 443) or prefix is None or not u.path.startswith(prefix)):
        return None, None, host, False
    segments = u.path[len(prefix):].split("/")
    if not all(atom(part) for part in segments):
        return None, None, host, False
    path = f"https://{host}{u.path}"
    if len(segments) < 4:
        return None, path, host, True
    *groups, module, version, filename = segments
    name = SIDE.sub("", filename, count=1)
    if not groups or not name.startswith(f"{module}-{version}.") and not name.startswith(f"{module}-{version}-"):
        return None, path, host, True
    return (".".join(groups) + ":" + module + ":" + version, name), path, host, True


def unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def reject_constant(_value):
    raise ValueError("Nonfinite JSON number")


def trace_index(lines):
    starts, finishes, progress = {}, {}, []
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line, object_pairs_hook=unique_json_object,
                               parse_constant=reject_constant)
        except ValueError as err:
            # Do not echo input lines. A trace can contain sensitive URLs.
            reason = "Duplicate JSON key" if str(err) == "Duplicate JSON key" else "Invalid JSON"
            raise ValueError(f"{reason} at line {number}") from None
        if not isinstance(event, dict) or type(event.get("id")) is not int:
            raise ValueError(f"Invalid trace operation at line {number}")
        key = event["id"]
        fields = [f for f in ("startTime", "endTime", "time") if f in event]
        if len(fields) != 1 or type(event[fields[0]]) is not int:
            raise ValueError(f"Invalid trace time at line {number}")
        if fields[0] == "startTime":
            target = starts
            if (not isinstance(event.get("displayName"), str)
                    or event.get("parentId") is not None and type(event["parentId"]) is not int):
                raise ValueError(f"Invalid trace start at line {number}")
        elif fields[0] == "endTime":
            target = finishes
        else:
            progress.append(event)
            continue
        if key in target:
            raise ValueError(f"Duplicate trace operation at line {number}")
        target[key] = event
    if not starts:
        raise ValueError("Trace has no start operations")
    return starts, finishes, progress


def ancestors(op, starts):
    seen = {op["id"]}
    result = []
    parent = op.get("parentId")
    while parent is not None:
        if parent in seen:
            raise ValueError("Trace contains an operation cycle")
        if parent not in starts:
            return result, False
        seen.add(parent)
        node = starts[parent]
        result.append(node)
        parent = node.get("parentId")
    return result, True


def context(chain):
    flags = set()
    for op in chain:
        name = URL.sub("[url]", op["displayName"]).lower()
        kind = str(op.get("detailsClassName", "")).lower()
        joined = name + " " + kind
        if "settings" in joined:
            flags.add("settings")
        if "plugin" in joined:
            flags.add("plugin")
        if "detachedconfiguration" in joined or "detached configuration" in joined:
            flags.add("detached")
        if ("executetaskbuildoperation" in kind or "taskexecution" in kind
                or re.search(r"\b(?:task|action) (?:\(|:)", name)):
            flags.add("task")
        if "androidapis" in joined:
            flags.add("androidApis")
        if "classpath" in joined:
            flags.add("classpath")
    return sorted(flags)


def analyze(lines, known):
    starts, finishes, progress = trace_index(lines)
    rows = []
    orphan = sorted(finishes.keys() - starts.keys())
    missing_finish = sorted(starts.keys() - finishes.keys())
    reversed_times = {id_ for id_ in starts.keys() & finishes.keys()
                      if finishes[id_]["endTime"] < starts[id_]["startTime"]}
    orphan_progress, invalid_progress = [], []
    lineage = {key: ancestors(op, starts) for key, op in starts.items()}

    def resource_rows(event, start, phase, result):
        key = event["id"]
        parents, linked = lineage.get(key, ([], False))
        label = event.get("displayName", "")
        kind = str(event.get("detailsClassName" if phase != "finish" else "resultClassName", "") or "")
        details = event.get("result" if phase == "finish" else "details")
        candidates = [details.get(name) for name in DETAIL_FIELDS] if isinstance(details, dict) else []
        urls = sorted({m.group() for value in [label, *candidates] if isinstance(value, str)
                       for m in URL.finditer(value)})
        if not urls:
            if phase != "start" or not RESOURCE.search(kind + " " + label):
                return
            urls = [None]
        elif phase == "start" and not RESOURCE.search(kind + " " + label):
            return
        stamp = event[{"start": "startTime", "finish": "endTime", "progress": "time"}[phase]]
        for raw in urls:
            try:
                identity, path, host, mapped = route(raw) if raw else (None, None, None, False)
            except ValueError:
                identity, path, host, mapped = None, None, None, False
            rows.append({
                "id": key, "callers": [p["id"] for p in parents], "ancestry_complete": linked,
                "context": context([start, *parents]) if start else [],
                "route": path, "host": host, "registered_route": mapped, "operation_kind": kind,
                "coordinate": identity[0] if identity else None,
                "artifact": identity[1] if identity else None,
                "sidecar_request": bool(path and SIDE.search(path)),
                "list_membership": ("UNMAPPED" if identity is None else
                                    "KNOWN_IDENTITY" if identity in known else "UNLISTED_IDENTITY"),
                "event_kind": phase, "event_time": stamp, "operation_result": result,
            })

    def operation_result(key):
        finish = finishes.get(key)
        if key in reversed_times:
            return "INVALID_TIME_ORDER"
        return ("NOT_FINISHED" if finish is None else
                "FAILED" if finish.get("failure") else "FINISHED")

    for key, op in starts.items():
        resource_rows(op, op, "start", operation_result(key))
        finish = finishes.get(key)
        if finish is not None:
            resource_rows(finish, op, "finish", operation_result(key))
    for event in progress:
        key, time = event["id"], event["time"]
        start, finish = starts.get(key), finishes.get(key)
        if start is None:
            orphan_progress.append({"id": key, "time": time})
            outcome = "ORPHAN_PROGRESS"
        elif time < start["startTime"] or (finish is not None and time > finish["endTime"]):
            invalid_progress.append({"id": key, "time": time})
            outcome = "INVALID_TIME_ORDER"
        else:
            outcome = operation_result(key)
        resource_rows(event, start, "progress", outcome)
    return {"requests": rows, "operation_count": len(starts), "unmatched_finishes": orphan,
            "unfinished_operations": missing_finish, "progress_event_count": len(progress),
            "orphan_progress": orphan_progress, "invalid_operation_times": sorted(reversed_times),
            "invalid_progress_times": invalid_progress, "coverage": "OBSERVED_ONLY",
            "trust": "UNREVIEWED", "byte_verification": "NOT_PERFORMED"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metadata", type=Path, help="Exact frozen R07 XML")
    parser.add_argument("traces", type=Path, nargs="+", help="Gradle trace logs, one per invocation")
    args = parser.parse_args()
    try:
        raw = args.metadata.read_bytes()
        known = frozen(raw)
        logs = []
        for path in args.traces:
            capture = path.read_bytes()
            logs.append({"trace_file": path.name, "trace_sha256": digest(capture),
                         **analyze(capture.decode("utf-8").splitlines(), known)})
        print(json.dumps({"metadata_sha256": digest(raw), "metadata_count": len(known),
                          "traces": logs}, indent=2))
        return 0
    except (OSError, ValueError, ET.ParseError) as err:
        print(f"INPUT_REJECTED: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
