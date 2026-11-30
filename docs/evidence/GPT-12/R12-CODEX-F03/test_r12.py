"""Exercise the byte boundary and the evidence recorder without a product build."""

import hashlib
import http.client
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit
import zipfile

from audit_inputs import label_match, sha
from byte_guard import Approved, ByteGuard, ROOT_18, ROOT_PATH, approval_entries, loopback
from retention import APKS, LOCKS, require_no_new_root, snapshot


PO = "/central/audit/guard/item/1/item-1.pom"
MO = "/central/audit/guard/item/1/item-1.module"
BODY = {PO: b"original inert POM", MO: b"original inert Module"}
SPECS = [Approved("audit.guard:item:1", path.rsplit("/", 1)[-1], path, sha(raw)) for path, raw in BODY.items()]


def guard():
    return ByteGuard(SPECS, list(BODY.items()))


def get(base, path, method="GET", headers=None):
    parts = urlsplit(base)
    with_connection = http.client.HTTPConnection(parts.hostname, parts.port, timeout=3)
    try:
        with_connection.request(method, path, headers=headers or {})
        response = with_connection.getresponse()
        return response.status, response.read(), response.getheader("X-Aura-Verified-SHA256")
    finally:
        with_connection.close()


class GuardTests(unittest.TestCase):
    def test_real_transport_matches_exact_checked_bytes(self):
        buffers = [(path, bytearray(raw)) for path, raw in BODY.items()]
        g = ByteGuard(SPECS, buffers)
        buffers[0][1][:] = b"mutated after admission"
        with loopback(g) as endpoint:
            self.assertEqual((200, b"", SPECS[0].sha256), get(endpoint, PO, "HEAD"))
            for path, expected in BODY.items():
                self.assertEqual((200, expected, sha(expected)), get(endpoint, path))
        self.assertEqual({p: sha(b) for p, b in BODY.items()}, g.reconcile(
            [(p, len(data)) for p, data in BODY.items()], list(BODY.items())))

    def test_inputs_missing_duplicate_altered_and_unexpected_stop_before_serving(self):
        for bodies in [[(PO, BODY[PO])], [(PO, BODY[PO]), (PO, BODY[PO]), (MO, BODY[MO])],
                       [(PO, b"altered"), (MO, BODY[MO])], [*BODY.items(), ("/central/a/b/c", b"unexpected")]]:
            with self.subTest(bodies=bodies), self.assertRaises(ValueError):
                ByteGuard(SPECS, bodies)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            ByteGuard(SPECS + [SPECS[0]], list(BODY.items()))

    def test_unexpected_actual_route_and_root_stop_the_whole_run(self):
        for path in ("/central" + ROOT_PATH + "kotlinx-coroutines-core-1.8.0.module", "/" + PO,
                     "/central/audit/guard/item/1/item-1.pom?x=y", "/google" + PO[len("/central"):],
                     "/central/missing/artifact/1/artifact-1.module"):
            with self.subTest(path=path):
                g = guard()
                with loopback(g) as endpoint:
                    self.assertEqual(404, get(endpoint, path)[0])
                    self.assertEqual(409, get(endpoint, PO)[0])
                with self.assertRaisesRegex(ValueError, "Denied"):
                    g.reconcile([], [])

    def test_range_and_unapproved_method_never_return_bytes(self):
        for method, headers in [("GET", {"Range": "bytes=0-3"}), ("POST", {}), ("TRACE", {}),
                                ("GET", {"Host": "foreign.invalid"})]:
            g = guard()
            with loopback(g) as endpoint:
                self.assertEqual((404, b"", None), get(endpoint, MO, method, headers))
            self.assertFalse(g.events()[0]["served"])

    def test_cache_and_trace_proof_are_mandatory(self):
        tr = [(p, len(b)) for p, b in BODY.items()]
        c = list(BODY.items())
        g = guard()
        for path in BODY:
            g.answer("GET", path)
        for trace, cache in [(tr[:-1], c), (tr + [(PO, 7)], c), (tr, c[:1]), (tr, c + c[:1]),
                             (tr, [(PO, b"wrong"), (MO, BODY[MO])]), (tr, c + [("/central/extra", b"x")])]:
            with self.subTest(trace=trace, cache=cache), self.assertRaises(ValueError):
                g.reconcile(trace, cache)
        h = guard()
        for p in BODY:
            h.answer("HEAD", p)
        with self.assertRaisesRegex(ValueError, "Unproven"):
            h.reconcile(tr, c)

    def test_linked_root_rejected_in_each_evidence_channel(self):
        clear = dict(lock_bodies=[b"org.jetbrains.kotlinx:kotlinx-coroutines-core-jvm:1.8.0=runtimeClasspath"],
                     graph_bodies=[], trace_routes=[], cache_coordinates=[])
        require_no_new_root(**clear)
        for delta in (dict(lock_bodies=[ROOT_18.encode() + b"=compile"]),
                      dict(graph_bodies=[ROOT_18.encode()]),
                      dict(trace_routes=["/central" + ROOT_PATH + "root.module"]),
                      dict(cache_coordinates=[ROOT_18])):
            with self.subTest(delta=delta), self.assertRaisesRegex(ValueError, "Previously unobserved root"):
                require_no_new_root(**(clear | delta))

    def test_unpinned_approval_manifest_and_noncanonical_cache_label(self):
        with self.assertRaisesRegex(ValueError, "Untrusted approval manifest"):
            approval_entries(b"{}", "0" * 64)
        n = next(f"bytes-{i}".encode() for i in range(128) if hashlib.sha1(f"bytes-{i}".encode()).hexdigest().startswith("0"))
        h = hashlib.sha1(n).hexdigest()
        self.assertTrue(label_match(n, h))
        self.assertTrue(label_match(n, h.lstrip("0")))
        for bad in (None, h.upper(), "0" + h, h[2:], " " + h):
            self.assertFalse(label_match(n, bad))


class RetentionTests(unittest.TestCase):
    def sample(self, root):
        work, graphs, out = root / "work", root / "parts", root / "archive"
        graphs.mkdir()
        spec = {}
        for name in LOCKS:
            f = work / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b"original lock")
            spec[name] = sha(f.read_bytes())
        for name in APKS:
            f = work / name
            f.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(f, "w") as apk:
                apk.writestr("fixture", b"inert bytes")
        for name in ("root.json", "apps.json", "watchface.json"):
            (graphs / name).write_bytes(b"{}")
        xm = work / "gradle"
        xm.mkdir()
        (xm / "verification-metadata.xml").write_bytes(b"neutral test XML")
        log = root / "raw.log"
        log.write_bytes(b"raw Gradle fixture event")
        return work, graphs, log, out, spec

    def test_preserve_original_outputs_before_audit_failure(self):
        with TemporaryDirectory() as temp:
            work, graphs, log, out, spec = self.sample(Path(temp))
            def deny(receipt):
                for name in APKS | LOCKS:
                    tag = "apks" if name in APKS else "locks"
                    self.assertEqual((work / name).read_bytes(), (receipt / tag / name).read_bytes())
                raise ValueError("Audit blocked after capture")
            with patch("retention.xml_pins", return_value={}):
                r = snapshot(work, graphs, log, out, argv=["neutral"], command_exit=0,
                             graph_names=[v.name for v in graphs.iterdir()], expected_lock_hashes=spec, audit=deny)
            self.assertEqual(("PASS", "COMPLETE", "BLOCKED", "HOLD"),
                             tuple(r[k] for k in ("command_status", "evidence_capture_status", "audit_status", "promotion_status")))
            self.assertEqual(log.read_bytes(), (out / "raw_log" / log.name).read_bytes())

    def test_missing_unexpected_and_corrupted_outputs_never_pass(self):
        with TemporaryDirectory() as temp:
            work, graphs, log, out, spec = self.sample(Path(temp))
            (work / sorted(LOCKS)[0]).unlink()
            (work / sorted(LOCKS)[1]).write_bytes(b"altered")
            (work / "unknown.lockfile").write_bytes(b"unknown")
            (work / sorted(APKS)[0]).write_bytes(b"not an APK")
            with patch("retention.xml_pins", return_value={}):
                r = snapshot(work, graphs, log, out, argv=["neutral"], command_exit=0,
                             graph_names=[v.name for v in graphs.iterdir()], expected_lock_hashes=spec,
                             audit=lambda _: self.fail("Invalid data reached the audit"))
            self.assertEqual("PARTIAL", r["evidence_capture_status"])
            self.assertEqual("BLOCKED_CAPTURE_OR_COMMAND", r["audit_status"])
            for expected in ("Lock path inventory differs", "Lock bytes differ", "File is not a zip file"):
                self.assertTrue(any(expected in e for e in r["errors"]))


if __name__ == "__main__":
    unittest.main()
