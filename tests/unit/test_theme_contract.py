"""Check synthetic theme contract and reject unsafe fixture changes."""
import copy
import itertools
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import theme_contract as tc


class ThemeContractTests(unittest.TestCase):
    def setUp(self):
        self.raw = (tc.ROOT / tc.FIXTURE).read_bytes()
        self.t = tc.parse(self.raw)

    def reject(self, change):
        t = copy.deepcopy(self.t)
        change(t)
        with self.assertRaises(ValueError):
            tc.parse(json.dumps(t).encode())

    def test_exact_catalog(self):
        self.assertEqual(set(tc.THEMES), {x["id"] for x in self.t["themes"]})
        self.assertEqual(8, len(self.t["themes"]))

    def test_version(self):
        self.reject(lambda t: t.update(schemaVersion=True))
        self.reject(lambda t: t.update(schemaVersion=2))

    def test_synthetic_only(self):
        self.reject(lambda t: t.update(purpose="production"))

    def test_duplicate_json_key(self):
        with self.assertRaises(ValueError):
            tc.parse(b'{"schemaVersion":1,"schemaVersion":1}')
        with self.assertRaises(ValueError):
            tc.parse(self.raw.replace(b'"active":', b'"active":1,"active":', 1))

    def test_nonfinite(self):
        for value in (float("nan"), float("inf"), -float("inf")):
            self.reject(lambda t: t["themes"][0]["budgetBytes"].update(active=value))

    def test_oversize_and_empty(self):
        for raw in (b"", b" " * (tc.MAX_BYTES + 1)):
            with self.assertRaises(ValueError):
                tc.parse(raw)

    def test_unknown_field(self):
        self.reject(lambda t: t.update(approved=True))

    def test_missing_theme(self):
        self.reject(lambda t: t["themes"].pop())

    def test_duplicate_theme(self):
        self.reject(lambda t: t["themes"][1].update(id=t["themes"][0]["id"]))

    def test_unknown_theme(self):
        self.reject(lambda t: t["themes"][0].update(id="other"))

    def test_color_only_clone(self):
        def mutate(t):
            a, b = t["themes"][:2]
            for k in (*tc.CATEGORIES, "layers"):
                b[k] = copy.deepcopy(a[k])
        self.reject(mutate)

    def test_invalid_category(self):
        self.reject(lambda t: t["themes"][0].update(material="invented"))
        self.reject(lambda t: t["themes"][0].update(motion=[]))

    def test_layers(self):
        for layers in (["data"], ["core"], ["data", "core", "core"], ["core", "data"],
                       ["data", "core", "custom_shader"]):
            self.reject(lambda t: t["themes"][0].update(layers=layers))

    def test_motion_mismatch(self):
        self.reject(lambda t: t["themes"][0].update(motion="none"))

    def test_invalid_palette(self):
        for color in ("#00FFFFFF", "#FFFFFF", "#ffFFFFFF", "#FF000000"):
            self.reject(lambda t: t["themes"][0]["palette"].update(primary=color))

    def test_missing_profile(self):
        self.reject(lambda t: t["themes"][0]["profiles"].pop("5"))

    def test_profile_ceiling(self):
        for version, feature in (("2", "part_blend"), ("3", "reference"), ("4", "group_blend")):
            self.reject(lambda t: t["themes"][0]["profiles"][version].append(feature))

    def test_profile_feature_inventory(self):
        for features in ([], ["static", "static"], ["static", "network"], ["part_blend"]):
            self.reject(lambda t: t["themes"][0]["profiles"].update({"3": features}))

    def test_budgets(self):
        for field, value in (("active", tc.ACTIVE_LIMIT+1), ("ambient", tc.AMBIENT_LIMIT+1),
                             ("active", True), ("ambient", 0), ("active", 1)):
            self.reject(lambda t: t["themes"][0]["budgetBytes"].update({field: value}))

    def test_locale_and_hour_format(self):
        self.reject(lambda t: t.update(locales=["en-US"]))
        self.reject(lambda t: t.update(hourFormats=[12.0, 24]))

    def test_geometry_off_circle(self):
        self.reject(lambda t: t["layout"]["regions"].update(brand=[0, 0, 160, 24]))

    def test_geometry_overlap(self):
        self.reject(lambda t: t["layout"]["regions"].update(date=t["layout"]["regions"]["battery"]))

    def test_geometry_float(self):
        self.reject(lambda t: t["layout"]["regions"]["time"].__setitem__(0, 44.0))

    def test_ambient_missing_ampm(self):
        self.reject(lambda t: t["layout"]["ambient"].pop())

    def test_invalid_state(self):
        theme = self.t["themes"][0]
        p = tc.project_layout(self.t["layout"], 432)
        for args in ((True, "AOD", False, False, "VALID"), (2, "UNKNOWN", False, False, "VALID"),
                     (2, "AOD", 1, False, "VALID"), (2, "AOD", False, False, "FORGED")):
            with self.assertRaises(ValueError):
                tc.resolve(theme, p, *args)

    def test_matrix(self):
        count = 0
        for theme, size, version, quality, contrast, reduced, state in itertools.product(
                self.t["themes"], (432, 438, 480, 498), (2, 3, 4, 5),
                ("ULTRA", "BALANCED", "ECO", "AOD"), (False, True), (False, True),
                ("VALID", "STALE", "UNAVAILABLE", "DENIED", "ERROR")):
            p = tc.project_layout(self.t["layout"], size)
            r = tc.resolve(theme, p, version, quality, contrast, reduced, state)
            layers = set(r["layers"])
            self.assertIn("core", layers)
            self.assertEqual({k: p["regions"][k] for k in ("date", "time", "ampm")}, r["core"])
            self.assertEqual("12-hour-only", r["ampm"])
            self.assertEqual(state, r["dataState"])
            self.assertEqual("candidate-only" if state == "VALID" and quality != "AOD"
                             else "withhold", r["dataPolicy"])
            if quality == "AOD":
                self.assertEqual({"core"}, layers)
                self.assertLessEqual(r["budgetLimitBytes"], 7_340_032)
            else:
                self.assertLessEqual(r["budgetLimitBytes"], 73_400_320)
                self.assertIn("data", layers)
            if quality == "ECO":
                self.assertFalse(layers & {"atmosphere", "depth", "optical", "motion"})
            if contrast:
                self.assertLessEqual(layers, {"core", "data"})
            if reduced or state != "VALID":
                self.assertFalse(layers & {"motion", "optical"})
            self.assertEqual("motion" in layers, r["motionAllowed"])
            for feature in r["declaredProfileFeatures"]:
                self.assertLessEqual({"static": 2, "part_blend": 3, "reference": 4, "group_blend": 5}[feature], version)
            count += 1
        self.assertEqual(10240, count)

    def test_deterministic_report(self):
        a = tc.summarize(self.t)
        self.assertEqual(10240, a["cases"])
        self.assertEqual(a, tc.summarize(tc.parse(tc.canonical(self.t))))
        t = copy.deepcopy(self.t)
        t["themes"].reverse()
        self.assertEqual(a["matrixSha256"], tc.summarize(t)["matrixSha256"])

    def test_cli(self):
        args = [sys.executable, str(tc.ROOT / "tools/theme_contract.py"), "--check"]
        a = subprocess.check_output(args)
        self.assertEqual(a, subprocess.check_output(args))
        self.assertEqual(tc.summarize(self.t), json.loads(a.decode().split(" ", 1)[1]))
