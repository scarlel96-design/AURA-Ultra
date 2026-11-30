"""Serve only admitted original bytes. Never fetch upstream or launch Gradle."""

from contextlib import contextmanager
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
from threading import Lock, Thread
from types import MappingProxyType

from audit_inputs import LEAD, archive, load, sha, xml_pins


ROOT_18 = "org.jetbrains.kotlinx:kotlinx-coroutines-core:1.8.0"
ROOT_PATH = "/org/jetbrains/kotlinx/kotlinx-coroutines-core/1.8.0/"
APPROVAL_PIN = "f7de1bf5a668364aefdf759971d6ae95a87b2b630fbe3946e2cf75ade3ca290b"
PATH = re.compile(r"/(?:central|google)(?:/[A-Za-z0-9_][A-Za-z0-9_.+~-]*)+")
HEX = re.compile(r"[0-9a-f]{64}")


def repository_path(path):
    return bool(PATH.fullmatch(path)) and not any(".." in token for token in path.split("/"))


@dataclass(frozen=True, slots=True)
class Approved:
    coordinate: str
    file: str
    path: str
    sha256: str


def approval_entries(raw, expected):
    if sha(raw) != expected:
        raise ValueError("Untrusted approval manifest")
    item = load(raw)
    if item["authority"] != LEAD:
        raise ValueError("Wrong lead acceptance")
    return [Approved(x["coordinate"], x["file"], x["path"], x["sha256"]) for x in item["approved"]]


class ByteGuard:
    """Bind approved path/hash pairs to immutable bytes before serving requests."""

    def __init__(self, approved, bodies):
        routes, keys = {}, set()
        for spec in approved:
            g, name, ver = spec.coordinate.split(":")
            identity = spec.coordinate, spec.file
            expected = f"/{g.replace('.', '/')}/{name}/{ver}/{spec.file}"
            if (identity in keys or spec.path in routes or spec.coordinate == ROOT_18 or ROOT_PATH in spec.path
                    or not repository_path(spec.path) or not spec.path.endswith(expected)
                    or not spec.file.startswith(f"{name}-{ver}.") or not HEX.fullmatch(spec.sha256)):
                raise ValueError("Duplicate or invalid admitted identity: " + spec.path)
            routes[spec.path] = spec
            keys.add(identity)
        candidate = {}
        for path, body in bodies:
            if path in candidate or path not in routes:
                raise ValueError("Duplicate or unexpected byte input: " + path)
            raw = bytes(body)
            if not raw or sha(raw) != routes[path].sha256:
                raise ValueError("Wrong body digest: " + path)
            candidate[path] = raw
        if not routes or candidate.keys() != routes.keys():
            raise ValueError("Missing admitted byte input")
        self.routes = MappingProxyType(routes)
        self._bodies = MappingProxyType(candidate)
        self._events = []
        self._failure = False
        self._lock = Lock()

    def events(self):
        with self._lock:
            return [dict(x) for x in self._events]

    def answer(self, method, target, *, range_requested=False, host_valid=True):
        with self._lock:
            spec = self.routes.get(target)
            if (not host_valid or method not in {"GET", "HEAD"} or not repository_path(target) or range_requested
                    or spec is None or ROOT_PATH in target):
                self._failure = True
                self._events.append({"method": method, "path": target if repository_path(target) else "<invalid>",
                                     "served": False, "reason": "UNEXPECTED_OR_LINKED_ROOT_INPUT"})
                return 404, b"", None
            if self._failure:
                return 409, b"", None
            # Return the same immutable bytes whose SHA-256 was checked at startup.
            body = self._bodies[target]
            self._events.append({"method": method, "path": target, "served": True, "sha256": spec.sha256,
                                 "bytes": len(body), "coordinate": spec.coordinate})
            return 200, body, spec

    def reconcile(self, trace, cache):
        """Require exact route/byte evidence and exactly one matching cache copy."""
        with self._lock:
            if self._failure:
                raise ValueError("Denied request must block the entire run")
            served = {r["path"] for r in self._events if r["served"] and r["method"] == "GET"}
        observed = {}
        for path, size in trace:
            if path not in self.routes or size != len(self._bodies[path]):
                raise ValueError("Unexpected trace route or body length: " + path)
            observed[path] = self.routes[path].sha256
        cache_checked = {}
        for path, raw in cache:
            if path in cache_checked or path not in self.routes or raw != self._bodies[path]:
                raise ValueError("Duplicate or nonmatching cache body: " + path)
            cache_checked[path] = sha(raw)
        if set(self.routes) != served or served != set(observed) or observed != cache_checked:
            raise ValueError("Unproven service, trace, or cache coverage")
        return observed


def archive_scope(original, approvals, candidate_xml):
    """Load the eight accepted files. Refuse unreviewed and nonmatching data."""
    pins = xml_pins(candidate_xml)
    entries = approval_entries(approvals, APPROVAL_PIN)
    if len(entries) != 8:
        raise ValueError("Expected eight scoped approvals")
    with archive(original) as z:
        bodies = []
        for x in entries:
            if pins.get((x.coordinate, x.file)) != (x.sha256 if x.file.endswith(".module") else None):
                raise ValueError("359 candidate membership changed")
            raw = z.read("official-bytes/" + x.coordinate.replace(":", "/") + "/" + x.file)
            bodies.append((x.path, raw))
    return ByteGuard(entries, bodies)


@contextmanager
def loopback(guard):
    """Expose the exact byte source for isolated verification and neutral fixtures."""
    class Handler(BaseHTTPRequestHandler):
        def parse_request(self):
            if not super().parse_request():
                guard.answer("INVALID", "<invalid>")
                return False
            raw = self.requestline.split()
            if len(raw) != 3 or raw[1] != self.path:
                guard.answer("INVALID", "<invalid>")
                self.send_error(404)
                return False
            return True

        def handle_read(self):
            host, port = self.server.server_address
            code, data, spec = guard.answer(self.command, self.path, range_requested="Range" in self.headers,
                                            host_valid=self.headers.get_all("Host") == [f"{host}:{port}"])
            self.send_response(code)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Type", "application/octet-stream")
            if spec:
                self.send_header("X-Aura-Verified-SHA256", spec.sha256)
            self.end_headers()
            if self.command != "HEAD" and data:
                self.wfile.write(data)
        do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = handle_read

        def __getattr__(self, name):
            if name.startswith("do_"):
                return self.handle_read
            raise AttributeError(name)

        def log_message(self, fmt, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            worker.join()


def clean_replay_status():
    # The archived evidence does not contain a fully approved repository projection.
    # Do not start Gradle with this eight-file scoped service.
    return {"command_status": "NOT_RUN", "evidence_capture_status": "PARTIAL",
            "audit_status": "PENDING_EXACT_APPROVAL_AND_CONSUMER_ISOLATION",
            "promotion_status": "HOLD"}
