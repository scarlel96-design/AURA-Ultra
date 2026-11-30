"""Check exact input restrictions and diagnostic retention failure behavior."""

import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import capture
import diagnostic
import fixture


class AuditTests(unittest.TestCase):
    def test_original_routes_and_wrong_host(self):
        rows = json.loads(Path(__file__).with_name("r10-routes.json").read_bytes())
        self.assertEqual(30, len(list(capture.routes(rows))))
        rows["identities"][0]["route"] = rows["identities"][0]["route"].replace("dl.google.com", "dl.google.com.example")
        with self.assertRaisesRegex(ValueError, "route"):
            list(capture.routes(rows))

    def test_only_xml_comments_are_markers(self):
        pom = b"<project><description>do_not_remove: published-with-gradle-metadata</description></project>"
        self.assertFalse(capture.pom_facts(pom)["redirect_marker_in_xml_comment"])
        self.assertTrue(capture.pom_facts(pom.replace(b"</project>", fixture.MARKER.encode() + b"</project>"))
                        ["redirect_marker_in_xml_comment"])
        with self.assertRaises(ValueError):
            capture.pom_facts(b'<!DOCTYPE project SYSTEM "fixture"><project/>')

    def test_fixtures_change_only_intended_metadata(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for name, (style, fault, _expected) in fixture.CASES.items():
                case = root / name
                case.mkdir()
                fixture.setup(case, style, fault)
                files = case / "repository/audit/r11/target/1"
                xml = (case / "gradle/verification-metadata.xml").read_text()
                self.assertIn("<verify-metadata>true</verify-metadata>", xml)
                self.assertEqual(style != "absent", (files / "target-1.module").is_file())
                self.assertEqual(style in {"redirect", "absent", "redirect-parent-bom"},
                                 capture.pom_facts((files / "target-1.pom").read_bytes())["redirect_marker_in_xml_comment"])
                if fault in {"module", "pom"}:
                    path = files / f"target-1.{fault}"
                    self.assertNotIn(capture.digest(path.read_bytes()), xml)
                    self.assertIn(path.name, xml)

    def test_evidence_survives_missing_lock_and_keeps_command_success(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            work, out = root / "work", root / "out"
            work.mkdir()
            out.mkdir()
            parts = out / "lock-graph-parts"
            parts.mkdir()
            (parts / "root.json").write_text("{}")
            (work / "my.lockfile").write_text("lock")
            (out / "gradle.log").write_text("> Task :probe\n")
            r10 = SimpleNamespace(SENSITIVE=re.compile(b"secret"), check_tasks=lambda _log, _tasks: [":probe"])
            driver = SimpleNamespace(read_graph_parts=lambda *_: {},
                                     lock_index=lambda *_: {"lock": 1}, lock_graph_index=lambda *_: {})
            env = {"AURA_INVENTORY_GRAPH_DIR": str(parts), "GRADLE_USER_HOME": str(root / "gradle-home")}
            result = diagnostic.capture_outputs(work, env, out, out / "gradle.log", [], 0, ["gradle"], [":probe"], driver, r10)
            self.assertEqual("PASS", result["command_status"])
            self.assertEqual(0, result["exit_code"])
            self.assertEqual("PARTIAL", result["evidence_capture_status"])
            self.assertEqual("PENDING", result["audit_status"])
            self.assertEqual("HOLD", result["promotion_status"])
            self.assertIn("PROJECT_LOCK_OR_GRAPH_INCOMPLETE", result["errors"])
            self.assertTrue((out / "project-locks/my.lockfile").is_file())
            self.assertEqual(result, json.loads((out / "diagnostic-status.json").read_bytes()))


if __name__ == "__main__":
    unittest.main()
