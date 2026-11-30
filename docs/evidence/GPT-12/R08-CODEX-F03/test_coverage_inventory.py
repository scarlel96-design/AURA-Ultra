import json
import unittest
from unittest.mock import patch

import coverage_inventory as inv


CENTRAL = "https://repo.maven.apache.org/maven2/"
GROOVY = ("org.apache.groovy:groovy-bom:4.0.29", "groovy-bom-4.0.29.pom")
JUNIT = ("org.junit:junit-bom:5.13.3", "junit-bom-5.13.3.pom")
GROOVY_URL = CENTRAL + "org/apache/groovy/groovy-bom/4.0.29/" + GROOVY[1]
JUNIT_URL = CENTRAL + "org/junit/junit-bom/5.13.3/" + JUNIT[1]


def start(i, name, parent=None, kind=None, url=None):
    return dict(id=i, startTime=i, parentId=parent, displayName=name,
                detailsClassName=kind or "",
                details={"location": url} if url else {})


def end(i, failure=None):
    return dict(id=i, endTime=10, failure=failure)


def trace(*events, known=None):
    return inv.analyze([json.dumps(e) for e in events], known or {})


def xml(verify="true", repeated=False):
    item = '<artifact name="m-1.pom"><sha256 value="' + "a" * 64 + '"/></artifact>'
    return (f'<verification-metadata xmlns="{inv.NS["g"]}"><configuration>'
            f'<verify-metadata>{verify}</verify-metadata><verify-signatures>false</verify-signatures>'
            '</configuration><components><component group="org.example" name="m" version="1">'
            + item * (2 if repeated else 1) + '</component></components></verification-metadata>').encode()


class CoverageTest(unittest.TestCase):
    def test_task_empty_graph_can_still_request_both_poms(self):
        events = [start(1, "Task :apps:watchface:parseWff2DebugLocalResources"),
                  start(2, "Resolve dependencies of :apps:watchface:androidApis", 1),
                  start(3, "Download " + GROOVY_URL, 2),
                  start(4, "Download " + JUNIT_URL, 2), end(3), end(4), end(2), end(1)]
        known = {GROOVY[:1] + ("groovy-bom-4.0.29.module",): "a" * 64,
                 JUNIT[:1] + ("junit-bom-5.13.3.module",): "b" * 64}
        actual = trace(*events, known=known)
        self.assertEqual(actual["coverage"], "OBSERVED_ONLY")
        self.assertEqual({(r["coordinate"], r["artifact"]) for r in actual["requests"]},
                         {GROOVY, JUNIT})
        for row in actual["requests"]:
            self.assertEqual(row["callers"], [2, 1])
            self.assertEqual(row["context"], ["androidApis", "task"])
            self.assertEqual(row["list_membership"], "UNLISTED_IDENTITY")
        self.assertEqual(len(known), 2)

    def test_settings_plugin_and_detached_ancestry(self):
        events = [start(1, "Evaluate settings"), start(2, "Resolve plugin x", 1),
                  start(3, "Resolve detachedConfiguration12", 2),
                  start(4, "External resource read", 3, "ExternalResourceReadBuildOperation", JUNIT_URL),
                  end(1), end(4), end(3), end(2), dict(id=4, time=3, details={"bytes": 1})]
        row, = trace(*events, known={JUNIT: "b" * 64})["requests"]
        self.assertEqual(row["context"], ["detached", "plugin", "settings"])
        self.assertEqual(row["list_membership"], "KNOWN_IDENTITY")
        self.assertEqual(row["operation_result"], "FINISHED")

    def test_sidecar_does_not_establish_bytes_or_trust(self):
        actual = trace(start(1, "Download " + JUNIT_URL + ".asc"), end(1))
        row, = actual["requests"]
        self.assertEqual(row["artifact"], JUNIT[1])
        self.assertTrue(row["sidecar_request"])
        self.assertEqual(actual["byte_verification"], "NOT_PERFORMED")
        self.assertEqual(actual["trust"], "UNREVIEWED")

    def test_failed_or_unfinished_request_stays_visible(self):
        actual = trace(start(1, "HTTP GET " + GROOVY_URL), end(1, "failed"),
                       start(2, "HTTP HEAD " + JUNIT_URL, 99), end(9))
        self.assertEqual(actual["unfinished_operations"], [2])
        self.assertEqual(actual["unmatched_finishes"], [9])
        self.assertEqual([x["operation_result"] for x in actual["requests"]], ["FAILED", "NOT_FINISHED"])
        self.assertFalse(actual["requests"][1]["ancestry_complete"])

    def test_unmapped_and_credential_routes_are_retained_without_secrets(self):
        raw = GROOVY_URL + "?secret=example"
        a = trace(start(1, "Download " + raw), end(1),
                  start(2, "Download https://example.test/private/example.pom"), end(2),
                  start(3, "External resource read"), end(3))
        self.assertNotIn("secret", json.dumps(a))
        self.assertNotIn("/private", json.dumps(a))
        self.assertEqual([x["list_membership"] for x in a["requests"]], ["UNMAPPED"] * 3)
        self.assertEqual([x["host"] for x in a["requests"]],
                         ["repo.maven.apache.org", "example.test", None])

    def test_marker_and_google_route_do_not_collapse(self):
        prefix = "org/example/p/p.gradle.plugin/1/p.gradle.plugin-1.pom"
        a = inv.route("https://plugins.gradle.org/m2/" + prefix)
        b = inv.route("https://dl.google.com/dl/android/maven2/" + prefix)
        self.assertEqual(a[0], ("org.example.p:p.gradle.plugin:1", "p.gradle.plugin-1.pom"))
        self.assertEqual(a[0], b[0])
        self.assertNotEqual(a[1], b[1])

    def test_ambiguous_artifact_path_stays_unmapped(self):
        self.assertIsNone(inv.route(CENTRAL + "org/example/p/1/wrong.pom")[0])
        self.assertIsNone(inv.route(CENTRAL + "org/%2E%2E/p/1/p-1.pom")[0])

    def test_invalid_json_and_duplicate_starts_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            trace(start(1, "Download"), start(1, "Download"))
        with self.assertRaises(ValueError):
            inv.analyze(["{bad"], {})

    def test_cycle_and_empty_trace_rejected(self):
        with self.assertRaisesRegex(ValueError, "cycle"):
            trace(start(1, "Resolve", 2), start(2, "Download", 1))
        with self.assertRaisesRegex(ValueError, "no start"):
            trace(end(1))

    def test_frozen_metadata_rejects_changed_bytes_or_count(self):
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            inv.frozen(xml())
        with patch.object(inv, "FROZEN_SHA", inv.digest(xml())):
            with self.assertRaisesRegex(ValueError, "count mismatch"):
                inv.frozen(xml())
            with patch.object(inv, "FROZEN_COUNT", 1):
                self.assertEqual(inv.frozen(xml()), {("org.example:m:1", "m-1.pom"): "a" * 64})

    def test_metadata_policy_and_duplicate_records_rejected(self):
        with self.assertRaisesRegex(ValueError, "Expected metadata verification"):
            inv.metadata(xml(verify="false"))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            inv.metadata(xml(repeated=True))


if __name__ == "__main__":
    unittest.main()
