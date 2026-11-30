"""Bind an isolated product projection to one in-memory repository session."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from product_entry import project, write_copy
from projection import sha
from trace_guard import ProductGuard, checked


@contextmanager
def serve(guard):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def setup(self):
            self.request.settimeout(4)
            super().setup()

        def parse_request(self):
            if not super().parse_request():
                guard.lookup("INVALID", "", False)
                return False
            return True

        def handle_expect_100(self):
            self.close_connection = True
            guard.lookup("INVALID", "", False)
            self.send_error(417)
            return False

        def handle_read(self):
            host, port = self.server.server_address
            parts = self.requestline.split()
            valid = (len(parts) == 3 and parts[1] == self.path
                     and self.headers.get_all("Host") == [f"{host}:{port}"]
                     and not self.headers.get_all("Range")
                     and not self.headers.get_all("Transfer-Encoding")
                     and self.headers.get_all("Content-Length") in (None, ["0"]))
            status, data = guard.lookup(self.command, self.path, valid)
            if not valid:
                self.close_connection = True
            self.send_response(status)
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

        def handle_error(self, request, client_address):
            # A client can reset a socket after it receives a complete response.
            import sys
            if not isinstance(sys.exception(), ConnectionResetError):
                super().handle_error(request, client_address)

    with JoinedServer(("127.0.0.1", 0), Handler) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            guard.close()
            server.shutdown()
            worker.join()


@contextmanager
def stage_entry(*, output, base, candidate, candidate_pins, exact_files, body_records, misses, held):
    """Prepare a closed-by-default product entry. Do not start a build."""
    physical = {}
    admitted, originals = [], []
    for path, expected, raw in body_records:
        checked(path not in physical and sha(raw) == expected, "Repeated or altered product input")
        physical[path] = expected
        if path not in held:
            admitted.append((path, expected))
            originals.append((path, raw))
    checked(set(held) <= physical.keys(), "Held metadata is not present in quarantine")
    negative = []
    for method, path, status, evidence in misses:
        checked(method == "GET" and status == 404 and path not in physical, "Invalid approved miss")
        negative.append((method, path, status, evidence))
    checked(not (set(base) | set(candidate)) & exact_files.keys(), "Exact files overlap product scripts")
    guard = ProductGuard(admitted, originals, negative, required=[])
    with serve(guard) as endpoint:
        files = project(base, candidate, candidate_pins, endpoint, guard.session)
        write_copy(output, {**files, **exact_files})
        yield {"guard": guard, "endpoint": endpoint, "session": guard.session, "product_execution": "NOT_RUN",
               "production_ready": False, "held_count": len(held)}
