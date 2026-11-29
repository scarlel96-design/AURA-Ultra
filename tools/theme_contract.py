"""Validate synthetic theme contracts. Do not generate product resources."""
import argparse
import hashlib
import itertools
import json
import re

from generate_bootstrap import ROOT, exact_keys, integer, safe_path
from round_layout import DIAMETERS, parse as parse_layout, project_layout
from profile_contract import load_profiles, unique_object

FIXTURE = "tests/fixtures/theme-contract-r01.json"
THEMES = ("signature", "titanium", "crystal", "ultra", "obsidian",
          "chronograph", "aurora", "night_vision")
LAYERS = ("atmosphere", "material", "depth", "ring", "data", "glass",
          "core", "optical", "motion")
DECORATION = set(LAYERS) - {"core", "data"}
FEATURE_MIN = {"static": 2, "part_blend": 3, "reference": 4, "group_blend": 5}
QUALITIES = ("ULTRA", "BALANCED", "ECO", "AOD")
DATA_STATES = ("VALID", "STALE", "UNAVAILABLE", "DENIED", "ERROR")
# These are fixture intent categories, not approved theme artwork.
CATEGORIES = {
    "material": {"metal_glass", "brushed_metal", "glass", "technical", "black", "environment"},
    "composition": {"layered", "instrument", "lens", "dense_ring", "minimal", "hybrid", "atmospheric", "low_light"},
    "typography": {"precision", "light", "compact"},
    "motion": {"continuity", "sweep", "formation", "orbital", "none", "atmospheric"},
}
ACTIVE_LIMIT = 73_400_320
AMBIENT_LIMIT = 7_340_032
MAX_BYTES = 65_536


def require(ok, message):
    if not ok:
        raise ValueError(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def reject_constant(value):
    raise ValueError("Nonfinite JSON constant: " + value)


def parse(raw, root=ROOT):
    require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_BYTES, "Invalid fixture size")
    t = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                   parse_constant=reject_constant)
    exact_keys(t, {"schemaVersion", "purpose", "layout", "locales", "hourFormats", "themes"}, "theme catalog")
    integer(t["schemaVersion"], 1, 1, "theme schema")
    require(t["purpose"] == "synthetic-only", "Fixture is not a product contract")
    require(t["locales"] == ["ko-KR", "en-US"], "Missing locale")
    require(t["hourFormats"] == [12, 24] and all(type(x) is int for x in t["hourFormats"]),
            "Invalid hour formats")
    layout = parse_layout(canonical(t["layout"]))
    for size in DIAMETERS:
        project_layout(layout, size)
    profiles = load_profiles(root)
    require([p["version"] for p in profiles if p["enabled"]] == [2, 3, 4, 5],
            "All fixture profiles must be enabled")
    require(isinstance(t["themes"], list) and len(t["themes"]) == len(THEMES), "Incomplete theme catalog")
    ids, structures = set(), set()
    for theme in t["themes"]:
        exact_keys(theme, {"id", *CATEGORIES, "layers", "palette", "profiles", "budgetBytes"}, "theme")
        name = theme["id"]
        require(isinstance(name, str) and name in THEMES and name not in ids, "Invalid or duplicate theme")
        ids.add(name)
        for key, values in CATEGORIES.items():
            require(isinstance(theme[key], str) and theme[key] in values, "Invalid " + key)
        layers = theme["layers"]
        require(isinstance(layers, list) and all(isinstance(x, str) and x in LAYERS for x in layers),
                "Invalid layer")
        require(layers == [x for x in LAYERS if x in layers] and {"core", "data"} <= set(layers),
                "Invalid layer order, duplicate or missing core")
        require(("motion" in layers) == (theme["motion"] != "none"), "Inconsistent motion intent")
        # Ignore IDs, palettes, budget declarations and profile lists for clone detection.
        structure = canonical({k: theme[k] for k in (*CATEGORIES, "layers")})
        require(structure not in structures, "Duplicate non-color structure")
        structures.add(structure)
        palette = theme["palette"]
        exact_keys(palette, {"background", "primary"}, "palette")
        require(all(isinstance(v, str) and re.fullmatch(r"#FF[0-9A-F]{6}", v)
                    for v in palette.values()), "Invalid opaque ARGB")
        require(palette["background"] != palette["primary"], "Identical text and background")
        exact_keys(theme["profiles"], {"2", "3", "4", "5"}, "theme profiles")
        for p in profiles:
            version = p["version"]
            features = theme["profiles"][str(version)]
            require(isinstance(features, list) and all(isinstance(f, str) and f in FEATURE_MIN
                                                       for f in features), "Unknown feature")
            require(features == [f for f in FEATURE_MIN if f in features] and "static" in features,
                    "Missing static fallback or duplicate feature")
            require(all(FEATURE_MIN[f] <= version for f in features), "Feature exceeds profile")
        budget = theme["budgetBytes"]
        exact_keys(budget, {"active", "ambient"}, "declared budget")
        integer(budget["active"], 1, ACTIVE_LIMIT, "active budget")
        integer(budget["ambient"], 1, min(AMBIENT_LIMIT, budget["active"]), "ambient budget")
    require(ids == set(THEMES), "Missing required theme")
    return t


def resolve(theme, projected, version, quality, high_contrast, reduced_motion, data_state):
    """Return fixture decisions, not actual renderer commands or authority."""
    require(type(version) is int and version in (2, 3, 4, 5), "Invalid profile")
    require(isinstance(quality, str) and quality in QUALITIES, "Invalid quality")
    require(type(high_contrast) is bool and type(reduced_motion) is bool, "Invalid overlay")
    require(isinstance(data_state, str) and data_state in DATA_STATES, "Invalid data state")
    layers = set(theme["layers"])
    if quality == "AOD":
        layers = {"core"}
    elif quality == "ECO":
        layers -= {"atmosphere", "depth", "optical", "motion"}
    elif quality == "BALANCED":
        layers.discard("atmosphere")
    if high_contrast:
        layers -= DECORATION
    if reduced_motion:
        layers -= {"motion", "optical"}
    if data_state != "VALID":
        layers -= {"motion", "optical"}
    # Core positions never depend on an overlay or data state.
    core = {name: projected["regions"][name] for name in ("date", "time", "ampm")}
    return {"layers": [x for x in LAYERS if x in layers], "core": core,
            "ampm": "12-hour-only", "dataState": data_state,
            "dataPolicy": "candidate-only" if "data" in layers and data_state == "VALID" else "withhold",
            "motionAllowed": "motion" in layers,
            "declaredProfileFeatures": theme["profiles"][str(version)],
            "budgetLimitBytes": theme["budgetBytes"]["ambient" if quality == "AOD" else "active"]}


def summarize(t):
    digest = hashlib.sha256()
    count = 0
    for theme in sorted(t["themes"], key=lambda x: x["id"]):
        for size in DIAMETERS:
            projected = project_layout(t["layout"], size)
            for version, quality, contrast, reduced, data_state in itertools.product(
                    (2, 3, 4, 5), QUALITIES, (False, True), (False, True), DATA_STATES):
                result = resolve(theme, projected, version, quality, contrast, reduced, data_state)
                record = [theme["id"], size, version, quality, contrast, reduced, data_state, result]
                digest.update(canonical(record) + b"\n")
                count += 1
    return {"scope": "synthetic-only; no rendering, SDK or measured memory",
            "catalogSha256": hashlib.sha256(canonical(t)).hexdigest(),
            "matrixSha256": digest.hexdigest(), "cases": count, "themes": len(t["themes"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", required=True)
    parser.parse_args()
    t = parse(safe_path(ROOT, FIXTURE).read_bytes())
    print("THEME_CONTRACT_RESULT " + canonical(summarize(t)).decode("ascii"))


if __name__ == "__main__":
    main()
