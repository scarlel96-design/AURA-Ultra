"""Serve admitted immutable input and bind observations to a closed supervisor session."""

from collections import Counter
from contextlib import contextmanager
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import secrets
from threading import Lock, Thread
from types import MappingProxyType
from urllib.parse import urlsplit

from projection import PATH, load, sha


ROOT_ROUTE = "/org/jetbrains/kotlinx/kotlinx-coroutines-core/1.8.0/"


class SealedGuard:
    def __init__(self, admitted, originals, expected_negative, required):
        keys, bodies, negatives = {}, {}, {}
        for path, digest in admitted:
            if not self.valid(path) or path in keys or not re.fullmatch("[0-9a-f]{64}", digest):
                raise ValueError("Duplicate or invalid admission")
            keys[path] = digest
        for path, value in originals:
            raw = bytes(value)
            if path in bodies or path not in keys or not raw or sha(raw) != keys[path]:
                raise ValueError("Duplicate, unexpected, or altered original body")
            bodies[path] = raw
        for method, path, status, provenance in expected_negative:
            key = method, path
            if (method not in {"HEAD", "GET"} or not self.valid(path) or path in keys or key in negatives
                    or status not in {404, 410} or not provenance):
                raise ValueError("Unjustified exact miss rule")
            negatives[key] = status, provenance
        if not keys or keys.keys() != bodies.keys() or not set(required) <= keys.keys():
            raise ValueError("Missing original body or required route")
        self._bodies = MappingProxyType(bodies)
        self._negative = MappingProxyType(negatives)
        self.required = frozenset(required)
        self.session = secrets.token_hex(16)
        self._auth_key = secrets.token_bytes(32)
        self._lock = Lock()
        self._events = []
        self._closed = False
        self._denied = False
        self._final = None

    @staticmethod
    def valid(path):
        return bool(PATH.fullmatch(path)) and ".." not in path and ROOT_ROUTE not in path

    def lookup(self, method, target, is_exact=True):
        with self._lock:
            prefix = "/" + self.session
            path = target[len(prefix):] if target.startswith(prefix + "/") else ""
            if self._closed:
                status, reason, data = 410, "AFTER_CLOSE", b""
                self._denied = True
            elif not is_exact or method not in {"HEAD", "GET"} or not self.valid(path):
                status, reason, data = 403, "UNEXPECTED_ROUTE", b""
                self._denied = True
            elif self._denied:
                status, reason, data = 409, "POISONED", b""
            elif path in self._bodies:
                status, reason, data = 200, "EXACT_BODY", self._bodies[path]
            elif (method, path) in self._negative:
                status, _ = self._negative[method, path]
                reason, data = "ENUMERATED_MISS", b""
            else:
                status, reason, data = 403, "UNAPPROVED_INPUT", b""
                self._denied = True
            self._events.append({"seq": len(self._events) + 1, "session": self.session, "method": method,
                                 "path": path if self.valid(path) else "<invalid>", "status": status, "reason": reason,
                                 "sha256": sha(data) if data else None, "bytes": len(data) if method == "GET" else 0})
            return status, data

    def close(self):
        with self._lock:
            self._closed = True

    def _tag(self, data):
        return hmac.new(self._auth_key, json.dumps(data, sort_keys=True, separators=(",", ":")).encode(),
                        hashlib.sha256).hexdigest()

    def finalize(self, *, trace, cache, process, expected_endpoint):
        """Read exact raw trace, compare actual cache bytes, and seal a one-use receipt."""
        with self._lock:
            if not self._closed or self._denied or self._final or process["exit"] != 0:
                raise ValueError("Open, denied, failed or previously sealed session")
            received = self._trace(trace, expected_endpoint)
            sent = Counter((e["path"], e["bytes"]) for e in self._events
                           if e["status"] == 200 and e["method"] == "GET")
            if sent != received:
                raise ValueError("Trusted HTTP service and Gradle trace disagree")
            used = {p for p, n in sent}
            if not self.required <= used:
                raise ValueError("Required consumed path missing")
            seen = set()
            for path, body in cache:
                if path in seen or path not in used or body != self._bodies[path]:
                    raise ValueError("Unexpected, duplicate, or altered cache input")
                seen.add(path)
            if seen != used:
                raise ValueError("Consumed artifact missing from actual cache evidence")
            result = {"session": self.session, "pid": process["pid"], "argv": process["argv"],
                      "trace_sha256": sha(trace), "used": sorted(used), "available": sorted(self._bodies),
                      "events": list(self._events), "result": "PASS"}
            tag = self._tag(result)
            self._final = (self.session, len(self._events), tag)
            return {"body": result, "seal": tag}

    def validate(self, receipt):
        with self._lock:
            if (self._denied or not self._final or self._final[1] != len(self._events)
                    or receipt["body"]["session"] != self.session
                    or not hmac.compare_digest(self._tag(receipt["body"]), self._final[2])
                    or not hmac.compare_digest(receipt["seal"], self._final[2])):
                raise ValueError("Forged or stale sealed evidence")

    def _trace(self, trace, endpoint):
        starts, ends = {}, {}
        for raw in trace.splitlines():
            event = load(raw)
            key = event["id"]
            selected = starts if "startTime" in event else ends if "endTime" in event else None
            if selected is not None:
                if key in selected:
                    raise ValueError("Repeated trace id")
                selected[key] = event
        if not starts or starts.keys() != ends.keys():
            raise ValueError("Incomplete raw Gradle trace")
        count = Counter()
        for op, start in starts.items():
            finish = ends[op]
            if start["startTime"] > finish["endTime"]:
                raise ValueError("Trace timestamps disagree")
            u = (start.get("details") or {}).get("location")
            value = (finish.get("result") or {}).get("bytesRead")
            if isinstance(u, str) and type(value) is int and value > 0:
                if not u.startswith(endpoint + "/" + self.session + "/"):
                    raise ValueError("Trace reached a source outside the verified session")
                path = u.removeprefix(endpoint + "/" + self.session)
                if path not in self._bodies or value != len(self._bodies[path]):
                    raise ValueError("Unexpected exact trace path or size")
                count[path, value] += 1
        return count


@contextmanager
def service(guard):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(4)
            super().setup()

        def parse_request(self):
            if not super().parse_request():
                guard.lookup("INVALID", "", False)
                return False
            return True

        def handle_read(self):
            host, port = self.server.server_address
            parts = self.requestline.split()
            valid = (len(parts) == 3 and parts[1] == self.path and
                     self.headers.get_all("Host") == [f"{host}:{port}"] and not self.headers.get("Range"))
            rc, data = guard.lookup(self.command, self.path, valid)
            self.send_response(rc)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Type", "application/octet-stream")
            self.end_headers()
            if self.command == "GET" and data:
                self.wfile.write(data)

        def __getattr__(self, name):
            if name.startswith("do_"):
                return self.handle_read
            raise AttributeError(name)

        def log_message(self, fmt, *args):
            pass

    class JoinedServer(ThreadingHTTPServer):
        daemon_threads = False

    with JoinedServer(("127.0.0.1", 0), Handler) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            guard.close()
            server.shutdown()
            worker.join()
