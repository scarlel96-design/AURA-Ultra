"""Check R14 controls without Gradle or external network access."""

from http.client import HTTPConnection
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import urlsplit

from historical_scripts import CANDIDATE_PINS, candidate_scripts
from product_entry import BASE, git_blob, project, write_copy
from projection import sha
from session_entry import stage_entry
from trace_guard import ProductGuard, event_reads, lifecycle, session_reads


ENDPOINT = "http://127.0.0.1:19801"
BODY = b"held-or-approved-test-data"
GOOD = "/central/test/a/1/a-1.pom"
MISS = "/google/test/a/1/a-1.pom"


def guard():
    return ProductGuard([(GOOD, sha(BODY))], [(GOOD, BODY)], [("GET", MISS, 404, "test fixture")], [GOOD])


def fixture(g):
    return [
        {"id": 1, "startTime": 1},
        {"id": 2, "parentId": 1, "startTime": 2, "details": {"location": f"{ENDPOINT}/{g.session}{GOOD}"}},
        {"id": 2, "parentId": 1, "time": 3},
        {"id": 2, "parentId": 1, "endTime": 4, "result": {"bytesRead": len(BODY)}},
        {"id": 1, "endTime": 5},
    ]


def raw(rows):
    return b"\n".join(json.dumps(x).encode() for x in rows)


class TraceControls(unittest.TestCase):
    def test_nested_progress_and_exact_process_receipt(self):
        g = guard()
        for path, result in ((MISS, (404, b"")), (GOOD, (200, BODY))):
            self.assertEqual(g.lookup("GET", "/" + g.session + path), result)
        g.close()
        r = g.finalize(trace=raw(fixture(g)), cache=[(GOOD, BODY)], expected_endpoint=ENDPOINT,
                       process={"exit": 0, "pid": 7, "argv": ["inert-test"]})
        self.assertEqual(r["body"]["used"], [GOOD])
        g.validate(r)

    def test_reject_parent_cycle_and_unknown_parent(self):
        for parent in (2, 90, 3):
            with self.subTest(parent=parent):
                rows = fixture(guard())
                rows[1]["parentId"] = rows[2]["parentId"] = rows[3]["parentId"] = parent
                rows += [{"id": 3, "parentId": 2, "startTime": 1}, {"id": 3, "endTime": 6}]
                with self.assertRaisesRegex(ValueError, "parent"):
                    lifecycle(raw(rows))

    def test_reject_orphan_progress_and_out_of_bounds_time(self):
        for mutation in ({"id": 10}, {"time": 9}, {"parentId": 10}):
            with self.subTest(mutation=mutation):
                rows = fixture(guard())
                rows[2].update(mutation)
                with self.assertRaisesRegex(ValueError, "[Pp]rogress"):
                    lifecycle(raw(rows))

    def test_reject_duplicate_ids_keys_and_phases(self):
        rows = fixture(guard())
        for data in (raw(rows + [rows[0]]), b'{"id":1,"id":2,"time":1}', raw([{**rows[0], "time": 2}, *rows[1:]])):
            with self.subTest(data=data[:60]), self.assertRaises(ValueError):
                lifecycle(data)

    def test_reject_wrong_session_even_for_zero_bytes(self):
        for size in (0, len(BODY)):
            g = guard()
            rows = fixture(g)
            rows[1]["details"]["location"] = f"{ENDPOINT}/{'0' * 32}{GOOD}"
            rows[3]["result"]["bytesRead"] = size
            starts, ends, _ = lifecycle(raw(rows))
            with self.assertRaisesRegex(ValueError, "unbound"):
                session_reads(starts, ends, ENDPOINT, g.session, {GOOD: len(BODY)})

    def test_reject_other_http_host_and_unexpected_route(self):
        for url in (f"http://example.invalid/{'a' * 32}{GOOD}", f"{ENDPOINT}/{'a' * 32}{GOOD}?wrong=1"):
            rows = fixture(guard())
            rows[1]["details"]["location"] = url
            starts, ends, _ = lifecycle(raw(rows))
            with self.assertRaises(ValueError):
                session_reads(starts, ends, ENDPOINT, "a" * 32, {GOOD: len(BODY)})

    def test_reject_transplanted_http_evidence_and_head_miss(self):
        g = guard()
        g.lookup("GET", "/" + g.session + GOOD)
        record = g._events[0]
        for mutation in ({"session": "0" * 32}, {"seq": 2},
                         {"method": "HEAD", "status": 404, "reason": "ENUMERATED_MISS"}):
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                event_reads([{**record, **mutation}], g.session)


class ExactProductInputs(unittest.TestCase):
    def setUp(self):
        root = Path(os.environ["R14_PRODUCT_SOURCE"])
        self.base = {name: (root / name).read_bytes() for name in BASE}
        self.candidate = candidate_scripts(self.base)
        self.session = "a" * 32

    def test_stage_actual_source_and_preserve_non_repo_bytes(self):
        self.assertEqual({n: git_blob(v) for n, v in self.base.items()}, BASE)
        result = project(self.base, self.candidate, CANDIDATE_PINS, ENDPOINT, self.session)
        stem = f"{ENDPOINT}/{self.session}/".encode()
        self.assertEqual(result["settings.gradle.kts"].count(stem), 5)
        self.assertEqual(result["settings.gradle.kts"].count(stem + b"blocked-portal"), 1)
        self.assertEqual(result["build.gradle.kts"].count(stem), 2)
        self.assertEqual(result["apps/watchface/build.gradle.kts"], self.candidate["apps/watchface/build.gradle.kts"])
        self.assertEqual(result["gradle.properties"], self.base["gradle.properties"])
        with TemporaryDirectory() as temp:
            copy = Path(temp) / "stage"
            write_copy(copy, result)
            self.assertEqual((copy / "settings.gradle.kts").read_bytes(), result["settings.gradle.kts"])
            with self.assertRaises(FileExistsError):
                write_copy(copy, result)

    def test_reject_source_drift_and_candidate_repository_injection(self):
        for alt in ({**self.base, "settings.gradle.kts": b"unexpected"},
                    {**self.base, "init.gradle.kts": b"unexpected"}):
            with self.assertRaises(ValueError):
                project(alt, self.candidate, CANDIDATE_PINS, ENDPOINT, self.session)
        added = {**self.candidate, "build.gradle.kts": self.candidate["build.gradle.kts"] + b"mavenLocal()\n"}
        for pins in (CANDIDATE_PINS, {k: sha(v) for k, v in added.items()}):
            with self.assertRaises(ValueError):
                project(self.base, added, pins, ENDPOINT, self.session)

    def test_reject_other_loopback_host_spelling_and_unapproved_portal(self):
        with self.assertRaises(ValueError):
            project(self.base, self.candidate, CANDIDATE_PINS, "http://localhost:19801", self.session)
        g = guard()
        self.assertEqual(g.lookup("GET", "/" + g.session + "/blocked-portal/test"), (403, b""))
        self.assertEqual(g.lookup("GET", "/" + g.session + GOOD), (409, b""))

    def test_bind_actual_settings_to_live_guard_and_hold_exact_metadata(self):
        held = "/central/test/a/1/a-1.module"
        with TemporaryDirectory() as temp:
            copy = Path(temp) / "stage"
            with stage_entry(output=copy, base=self.base, candidate=self.candidate,
                             candidate_pins=CANDIDATE_PINS, exact_files={},
                             body_records=[(GOOD, sha(BODY), BODY), (held, sha(BODY), BODY)],
                             misses=[("GET", MISS, 404, "synthetic evidence")], held={held}) as result:
                prefix = result["endpoint"] + "/" + result["session"]
                self.assertIn(f'uri("{prefix}/central")', (copy / "settings.gradle.kts").read_text())
                self.assertIn(f'uri("{prefix}/central")', (copy / "build.gradle.kts").read_text())
                self.assertEqual(result["product_execution"], "NOT_RUN")
                self.assertFalse(result["production_ready"])
                port = urlsplit(result["endpoint"]).port
                http = HTTPConnection("127.0.0.1", port, timeout=2)
                try:
                    for path, status, body in ((GOOD, 200, BODY), (MISS, 404, b""), (held, 403, b""), (GOOD, 409, b"")):
                        with self.subTest(path=path, status=status):
                            http.request("GET", "/" + result["session"] + path)
                            response = http.getresponse()
                            self.assertEqual((response.status, response.read()), (status, body))
                finally:
                    http.close()


if __name__ == "__main__":
    unittest.main()
