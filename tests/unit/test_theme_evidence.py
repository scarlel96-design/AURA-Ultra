"""Check exact inventory coverage and synthetic layer policy."""
import itertools
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import theme_contract as tc
import theme_evidence as te


class ThemeEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = tc.parse((tc.ROOT / tc.FIXTURE).read_bytes())
        cls.expected = te.build(cls.catalog, "a" * 40)
        cls.raw = tc.canonical(cls.expected)

    def change(self, **fields):
        return tc.canonical(dict(self.expected, **fields))

    def reject(self, **fields):
        with self.assertRaises(ValueError):
            te.check(self.change(**fields), self.expected)

    def replace_row(self, row):
        rows = list(self.expected["records"])
        rows[0] = row
        self.reject(records=rows)

    def test_complete_inventory(self):
        self.assertEqual(40960, len(self.expected["records"]))
        self.assertEqual(40960, len({tc.canonical(r[0]) for r in self.expected["records"]}))
        self.assertEqual(40960, te.check(self.raw, self.expected)["records"])
        self.assertIn("NOT RUN", te.check(self.raw, self.expected)["scope"])

    def test_dimensions(self):
        keys = {tuple(r[0]) for r in self.expected["records"]}
        required = set(itertools.product(
            ("signature", "titanium", "crystal", "ultra", "obsidian", "chronograph", "aurora", "night_vision"),
            (432, 438, 480, 498), (2, 3, 4, 5), ("ULTRA", "BALANCED", "ECO", "AOD"),
            (False, True), (False, True), ("VALID", "STALE", "UNAVAILABLE", "DENIED", "ERROR"),
            ("ko-KR", "en-US"), (12, 24)))
        self.assertEqual(required, keys)

    def test_deterministic(self):
        self.assertEqual(self.raw, tc.canonical(te.build(self.catalog, "a" * 40)))

    def test_unordered_inventory(self):
        rows = list(reversed(self.expected["records"]))
        self.assertEqual(40960, te.check(self.change(records=rows), self.expected)["records"])

    def test_invalid_source_identity(self):
        for bad in ("", "a" * 39, "A" * 40, "z" * 40, None):
            with self.assertRaises(ValueError):
                te.build(self.catalog, bad)

    def test_stale_commit(self):
        self.reject(sourceCommit="b" * 40)

    def test_stale_catalog(self):
        self.reject(catalogSha256="0" * 64)

    def test_schema_and_scope(self):
        for value in (True, 1.0, 2, "1"):
            self.reject(schemaVersion=value)
        self.reject(kind="device-rendering")
        self.reject(approved=True)

    def test_missing_and_extra(self):
        rows = self.expected["records"]
        self.reject(records=rows[1:])
        self.reject(records=rows + [rows[0]])
        self.reject(records=[])

    def test_duplicate_replaces_required_key(self):
        rows = self.expected["records"]
        self.reject(records=[rows[1]] + rows[1:])

    def test_invalid_dimensions(self):
        key, digest = self.expected["records"][0]
        for index, invalid in ((0, "unknown"), (1, 450), (2, 6), (3, "UNKNOWN"),
                               (4, 0), (5, 0), (6, "UNKNOWN"), (7, "fr-FR"), (8, 12.0)):
            changed = list(key)
            changed[index] = invalid
            self.replace_row([changed, digest])

    def test_digest_mismatch(self):
        key, digest = self.expected["records"][0]
        self.replace_row([key, "0" * 64])
        self.replace_row([key, self.expected["records"][1][1]])
        self.replace_row([key, None])

    def test_invalid_record(self):
        for value in (None, [], [[], "x"], {"key": []}):
            self.replace_row(value)

    def test_invalid_json(self):
        for value in (b"", b"[]", b"null", b'{"schemaVersion":1,"schemaVersion":1}',
                      b'{"x":NaN}', b"\xff", b" " * (te.MAX_BYTES + 1)):
            with self.assertRaises(ValueError):
                te.check(value, self.expected)

    def assert_exact_layers(self):
        count = 0
        for theme, size, version, quality, contrast, reduced, state in itertools.product(
                self.catalog["themes"], (432, 438, 480, 498), (2, 3, 4, 5),
                ("ULTRA", "BALANCED", "ECO", "AOD"), (False, True), (False, True),
                ("VALID", "STALE", "UNAVAILABLE", "DENIED", "ERROR")):
            p = tc.project_layout(self.catalog["layout"], size)
            allowed = {
                "ULTRA": {"atmosphere", "material", "depth", "ring", "data", "glass", "core", "optical", "motion"},
                "BALANCED": {"material", "depth", "ring", "data", "glass", "core", "optical", "motion"},
                "ECO": {"material", "ring", "data", "glass", "core"},
                "AOD": {"core"},
            }[quality]
            if contrast:
                allowed &= {"core", "data"}
            if reduced or state != "VALID":
                allowed -= {"optical", "motion"}
            expected = [layer for layer in theme["layers"] if layer in allowed]
            result = tc.resolve(theme, p, version, quality, contrast, reduced, state)
            self.assertEqual(expected, result["layers"], (theme["id"], quality, contrast, reduced, state))
            count += 1
        self.assertEqual(10240, count)

    def test_exact_positive_layer_policy(self):
        self.assert_exact_layers()

    def test_detect_balanced_atmosphere_mutation(self):
        original = tc.resolve

        def mutant(theme, projected, version, quality, contrast, reduced, state):
            result = original(theme, projected, version, quality, contrast, reduced, state)
            if quality == "BALANCED" and not contrast and "atmosphere" in theme["layers"]:
                result["layers"].insert(0, "atmosphere")
            return result

        with patch.object(tc, "resolve", mutant), self.assertRaises(AssertionError):
            self.assert_exact_layers()
