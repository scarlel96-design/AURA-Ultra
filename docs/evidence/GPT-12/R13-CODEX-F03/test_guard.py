"""Negative controls for the guarded repository and closed-session evidence."""

import json
import unittest

from projection import sha
from sealed_guard import SealedGuard, ROOT_ROUTE


KNOWN = "/central/audit/guard/m/1/m-1.pom"
UNUSED = "/central/audit/guard/n/1/n-1.pom"
KNOWN_MISS = "/google/audit/guard/m/1/m-1.pom"
BODIES = {KNOWN: b"example input", UNUSED: b"available but unnecessary"}
ENDPOINT = "http://127.0.0.1:12345"


def guard():
    return SealedGuard([(p, sha(v)) for p, v in BODIES.items()], BODIES.items(),
                       [("GET", KNOWN_MISS, 404, "fixture publisher evidence")], [KNOWN])


def raw(g, path=KNOWN, size=None):
    return b"\n".join(json.dumps(x).encode() for x in [
        dict(id=1, startTime=1, details={"location": ENDPOINT + "/" + g.session + path}),
        dict(id=1, endTime=2, result={"bytesRead": len(BODIES[KNOWN]) if size is None else size})])


def use(g, method="GET", path=KNOWN):
    return g.lookup(method, "/" + g.session + path)


def final(g, trace=None, cache=None):
    return g.finalize(trace=trace if trace is not None else raw(g),
                      cache=cache if cache is not None else [(KNOWN, BODIES[KNOWN])],
                      process={"exit": 0, "pid": 4321, "argv": ["fixture"]}, expected_endpoint=ENDPOINT)


class GuardTests(unittest.TestCase):
    def test_expected_miss_allows_fallback_and_available_can_be_unused(self):
        g = guard()
        self.assertEqual((404, b""), use(g, path=KNOWN_MISS))
        self.assertEqual((200, BODIES[KNOWN]), use(g))
        g.close()
        result = final(g)
        g.validate(result)
        self.assertEqual([KNOWN], result["body"]["used"])
        self.assertIn(UNUSED, result["body"]["available"])

    def test_unknown_method_and_wrong_origin_miss_poison_session(self):
        for method, path in (("HEAD", KNOWN_MISS), ("GET", "/google/audit/guard/other/1/other-1.pom"),
                             ("GET", "/central" + ROOT_ROUTE + "kotlinx-coroutines-core-1.8.0.module")):
            g = guard()
            self.assertEqual((403, b""), use(g, method, path))
            self.assertEqual((409, b""), use(g))
            g.close()
            with self.assertRaises(ValueError):
                final(g)

    def test_missing_duplicate_and_altered_inputs(self):
        manifest = [(p, sha(v)) for p, v in BODIES.items()]
        for candidate in ([(KNOWN, BODIES[KNOWN])], [(KNOWN, b"altered"), (UNUSED, BODIES[UNUSED])],
                          list(BODIES.items()) + [(KNOWN, BODIES[KNOWN])]):
            with self.assertRaises(ValueError):
                SealedGuard(manifest, candidate, [], [KNOWN])
        with self.assertRaises(ValueError):
            SealedGuard(manifest, BODIES.items(), [("GET", KNOWN_MISS, 404, "")], [])

    def test_post_close_lookup_never_serves_and_invalidates_seal(self):
        g = guard()
        use(g)
        g.close()
        receipt = final(g)
        self.assertEqual((410, b""), use(g))
        with self.assertRaises(ValueError):
            g.validate(receipt)
        with self.assertRaises(ValueError):
            final(g)

    def test_forged_receipt_and_cross_session_rejected(self):
        g = guard()
        use(g)
        g.close()
        receipt = final(g)
        g.validate(receipt)
        for other in ({**receipt, "seal": "0" * 64}, {**receipt, "body": {**receipt["body"], "pid": 9}}):
            with self.assertRaises(ValueError):
                g.validate(other)
        h = guard()
        use(h)
        h.close()
        final(h)
        with self.assertRaises(ValueError):
            h.validate(receipt)

    def test_raw_trace_and_cache_must_match_independent_server_events(self):
        g = guard()
        use(g)
        g.close()
        for trace in (b"", raw(g, size=1), raw(g).replace(ENDPOINT.encode(), b"http://192.0.2.1"),
                      raw(g) + b"\n" + raw(g)):
            with self.assertRaises(ValueError):
                final(g, trace=trace)
        for cache in ([], [(KNOWN, b"altered")], [(KNOWN, BODIES[KNOWN])] * 2):
            with self.assertRaises(ValueError):
                final(g, cache=cache)
        h = guard()
        h.close()
        with self.assertRaises(ValueError):
            final(h)


if __name__ == "__main__":
    unittest.main()
