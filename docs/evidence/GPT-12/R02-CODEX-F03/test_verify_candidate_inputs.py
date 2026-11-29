"""Test the isolated byte gate with inert fixtures, not Gradle distributions."""

from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import verify_candidate_inputs as gate


class CandidateInputTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    @staticmethod
    def pin(filename, data):
        return gate.Pin(filename, hashlib.sha256(data).hexdigest(), "https://example.invalid/fixture")

    def run_phase(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            exit_code = gate.main(list(args))
        record = json.loads(out.getvalue())
        self.assertFalse(record["candidate_executed"])
        self.assertFalse(record["publisher_signature_verified"])
        self.assertFalse(record["trust_approved"])
        return exit_code, record

    def test_published_pins_are_exact(self):
        self.assertEqual("gradle-9.9.3-bin.zip", gate.DISTRIBUTION.filename)
        self.assertEqual(
            "4f2135b741f272acc88c168a52202a0a63fceee0cd61ee753da79694cd2b1e4b", gate.DISTRIBUTION.sha256
        )
        self.assertEqual("gradle-wrapper.jar", gate.WRAPPER.filename)
        self.assertEqual(
            "621008afc4f5d59357fcf06ffa644dd5aade5e091bdc363742710445f73cdaf8", gate.WRAPPER.sha256
        )

    def test_exact_fixture_reports_digest_and_bytes(self):
        source = self.root / "input.zip"
        source.write_bytes(b"fixture")
        expected = self.pin("input.zip", b"fixture")
        actual = gate.inspect_file(source, expected)
        self.assertEqual("SHA256_MATCH", actual["status"])
        self.assertEqual(7, actual["bytes"])
        self.assertEqual(expected.sha256, actual["observed_sha256"])

    def test_hash_mismatch_rejects_same_name_and_same_size(self):
        source = self.root / "input.zip"
        source.write_bytes(b"different")
        expected = self.pin("input.zip", b"authentic")
        self.assertEqual("DIGEST_MISMATCH", gate.inspect_file(source, expected)["status"])

    def test_wrong_filename_rejects_identical_bytes(self):
        source = self.root / "other.zip"
        source.write_bytes(b"fixture")
        self.assertEqual("WRONG_FILENAME", gate.inspect_file(source, self.pin("input.zip", b"fixture"))["status"])

    def test_directory_rejected(self):
        source = self.root / "input.zip"
        source.mkdir()
        self.assertEqual("NOT_REGULAR", gate.inspect_file(source, self.pin("input.zip", b"fixture"))["status"])

    def test_changed_input_never_reports_match(self):
        source = self.root / "input.zip"
        source.write_bytes(b"fixture")
        baseline = gate._identity
        identities = [baseline(source.stat())] * 3
        identities.append(tuple(range(5)))
        with patch.object(gate, "_identity", side_effect=identities):
            self.assertEqual("CHANGED_DURING_READ", gate.inspect_file(source, self.pin("input.zip", b"fixture"))["status"])

    def test_windows_change_time_does_not_hide_size_or_file_identity(self):
        first = SimpleNamespace(st_dev=4, st_ino=5, st_size=6, st_mtime_ns=7, st_ctime_ns=8)
        second = SimpleNamespace(**vars(first))
        second.st_ctime_ns = 9
        with patch.object(gate.os, "name", "nt"):
            self.assertEqual(gate._identity(first), gate._identity(second))
            second.st_ino += 1
            self.assertNotEqual(gate._identity(first), gate._identity(second))
            second.st_ino -= 1
            second.st_size += 1
            self.assertNotEqual(gate._identity(first), gate._identity(second))

    def test_actual_missing_distribution_blocks_without_hash(self):
        missing = self.root / gate.DISTRIBUTION.filename
        code, output = self.run_phase("distribution", str(missing))
        self.assertEqual(1, code)
        self.assertEqual("BLOCKED", output["byte_gate"])
        self.assertEqual("MISSING", output["inputs"][0]["status"])
        self.assertIsNone(output["inputs"][0]["observed_sha256"])

    def test_fixture_distribution_and_generated_wrapper_both_required(self):
        zip_input = self.root / gate.DISTRIBUTION.filename
        jar_input = self.root / gate.WRAPPER.filename
        zip_input.write_bytes(b"fixture distribution")
        zip_pin = self.pin(zip_input.name, b"fixture distribution")
        jar_pin = self.pin(jar_input.name, b"fixture wrapper")
        with patch.object(gate, "DISTRIBUTION", zip_pin), patch.object(gate, "WRAPPER", jar_pin):
            code, output = self.run_phase("wrapper", str(zip_input), str(jar_input))
            self.assertEqual(1, code)
            self.assertEqual(["SHA256_MATCH", "MISSING"], [item["status"] for item in output["inputs"]])
            jar_input.write_bytes(b"fixture wrapper")
            code, output = self.run_phase("wrapper", str(zip_input), str(jar_input))
            self.assertEqual(0, code)
            self.assertEqual("MATCH", output["byte_gate"])

    def test_wrapper_phase_checks_distribution_again(self):
        zip_input = self.root / gate.DISTRIBUTION.filename
        jar_input = self.root / gate.WRAPPER.filename
        zip_input.write_bytes(b"changed")
        jar_input.write_bytes(b"fixture wrapper")
        with patch.object(gate, "DISTRIBUTION", self.pin(zip_input.name, b"expected")), patch.object(
            gate, "WRAPPER", self.pin(jar_input.name, b"fixture wrapper")
        ):
            code, output = self.run_phase("wrapper", str(zip_input), str(jar_input))
            self.assertEqual(1, code)
            self.assertEqual("DIGEST_MISMATCH", output["inputs"][0]["status"])
            self.assertEqual("SHA256_MATCH", output["inputs"][1]["status"])


if __name__ == "__main__":
    unittest.main()
