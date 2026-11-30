"""Validate the Gradle operation lifecycle and its sealed repository session."""

from collections import Counter
import re
from urllib.parse import urlsplit

from projection import load
from sealed_guard import SealedGuard


def checked(condition, message):
    if not condition:
        raise ValueError(message)


def natural(value):
    return type(value) is int and value >= 0


def lifecycle(raw):
    starts, ends, progress = {}, {}, []
    for line in raw.splitlines():
        row = load(line)
        checked(isinstance(row, dict) and natural(row.get("id")), "Invalid trace operation ID")
        op = row["id"]
        phase = {"startTime", "endTime", "time"} & row.keys()
        checked(len(phase) == 1, "Invalid trace event phase")
        event_time = phase.pop()
        checked(natural(row[event_time]), "Invalid event timestamp")
        if event_time == "time":
            progress.append(row)
        else:
            target = starts if event_time == "startTime" else ends
            checked(op not in target, "Duplicate trace lifecycle event")
            target[op] = row
    checked(starts and starts.keys() == ends.keys(), "Incomplete raw Gradle trace")
    roots = set()
    parents = {}
    for op, start in starts.items():
        parent = start.get("parentId")
        parents[op] = parent
        if parent is None:
            roots.add(op)
        else:
            checked(natural(parent) and parent in starts and parent != op, "Unknown or self parent")
        end = ends[op]
        checked("parentId" not in end or end["parentId"] == parent, "Finish parent differs")
        checked(start["startTime"] <= end["endTime"], "Reversed operation time")
    checked(roots, "No trace root")
    completed = set(roots)
    for op in starts:
        chain = set()
        current = op
        while current not in completed:
            checked(current not in chain, "Trace parent cycle")
            chain.add(current)
            current = parents[current]
        completed.update(chain)
    for row in progress:
        op = row["id"]
        checked(op in starts and starts[op]["startTime"] <= row["time"] <= ends[op]["endTime"],
                "Orphan or out-of-range progress event")
        checked("parentId" not in row or row["parentId"] == parents[op], "Progress parent differs")
    return starts, ends, progress


def endpoint_prefix(endpoint, session):
    checked(re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}", endpoint)
            and 1 <= urlsplit(endpoint).port <= 65535, "Invalid loopback endpoint")
    checked(re.fullmatch("[0-9a-f]{32}", session), "Invalid repository session")
    return endpoint + "/" + session


def session_reads(starts, ends, endpoint, session, admitted):
    prefix = endpoint_prefix(endpoint, session)
    reads = Counter()
    for op, start in starts.items():
        response = ends[op].get("result") or {}
        details = start.get("details") or {}
        size = response.get("bytesRead")
        location = details.get("location")
        if size is not None:
            checked(natural(size) and isinstance(location, str), "Invalid traced resource result")
        if not isinstance(location, str) or not location.startswith(("http:", "https:")):
            checked(not size, "Resource read has no session URL")
            continue
        checked(location.startswith(prefix + "/"), "Trace reached an unbound repository session")
        path = location.removeprefix(prefix)
        checked(SealedGuard.valid(path), "Malformed traced repository route")
        if size:
            checked(admitted.get(path) == size, "Traced path or body length differs")
            reads[path, size] += 1
    return reads


def event_reads(events, session, historical_fixture=False):
    reads = Counter()
    for index, event in enumerate(events, 1):
        checked(event["seq"] == index and event["session"] == session, "HTTP event session or sequence differs")
        if event["status"] == 200 and event["method"] == "GET":
            reads[event["path"], event["bytes"]] += 1
        else:
            allowed = {
                ("HEAD", 200, "EXACT_BODY"), ("GET", 404, "ENUMERATED_MISS")
            }
            if historical_fixture:
                allowed.add(("HEAD", 404, "ENUMERATED_MISS"))
            checked((event["method"], event["status"], event["reason"]) in allowed, "Unexpected HTTP event")
    return reads


class ProductGuard(SealedGuard):
    """Extend the R13 check. Supply child exit, PID, and argv from the supervisor."""

    def _trace(self, trace, endpoint):
        starts, ends, _ = lifecycle(trace)
        result = session_reads(starts, ends, endpoint, self.session,
                               {path: len(raw) for path, raw in self._bodies.items()})
        checked(result == event_reads(self._events, self.session), "HTTP and trace observations disagree")
        return result
