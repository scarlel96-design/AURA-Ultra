"""Preserve actual candidate evidence before the original audit gate stops execution."""
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
EVIDENCE = Path(os.environ["EVIDENCE"]).resolve()
SOURCE = Path(os.environ["R07_WORKTREE"]).resolve()
FROZEN = Path(os.environ["FROZEN_INPUT"]).resolve()
INTAKE_SHA = "806f8c314857edcbb23c0935c479b13f4386900bd06506bc4fdf36be43e96697"
XML_SHA = "2a4961934ebb93fa9060fb11f438f5a62681a0c08b393f3e728aaa3c7f8bde06"
EXPECTED_LOCKS = {"buildscript-gradle.lockfile", "apps/buildscript-gradle.lockfile",
                  "apps/watchface/gradle.lockfile", "apps/watchface/buildscript-gradle.lockfile"}
def sha(data):
    return hashlib.sha256(data).hexdigest()
def dump(path, data):
    path.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n", encoding="utf-8")
def copy_file(path, dest, limit):
    if not path.is_file() or path.is_symlink() or path.stat().st_size > limit:
        raise ValueError("Invalid evidence file: " + path.name)
    data = path.read_bytes()
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as stream:
        stream.write(data)
    return {"bytes": len(data), "sha256": sha(data)}
def intake():
    raw = (FROZEN / "r11-intake.zip").read_bytes()
    if sha(raw) != INTAKE_SHA:
        raise ValueError("Intake archive identity mismatch")
    result = {}
    with zipfile.ZipFile(FROZEN / "r11-intake.zip") as z:
        if len(z.namelist()) != 118 or len(set(z.namelist())) != 118 or z.testzip():
            raise ValueError("Intake archive inventory mismatch")
        rows = json.loads(z.read("intake.json"))["rows"]
        for row in rows:
            coord = row["coordinate"]
            if coord in result or len(coord.split(":")) != 3:
                raise ValueError("Duplicate intake coordinate")
            files = {}
            for kind in ("pom", "module"):
                r = row[kind]
                name = r["file"]
                data = z.read(coord.replace(":", "__") + "/" + name)
                if len(data) != r["bytes"] or sha(data) != r["sha256"]:
                    raise ValueError("Intake body mismatch")
                files[kind] = (name, data)
            result[coord] = files
    if len(result) != 30:
        raise ValueError("Intake count mismatch")
    return result
def cache_label_matches(data, label):
    """Accept Gradle's full or canonical unpadded SHA-1 directory label."""
    if not isinstance(label, str) or not re.fullmatch(r"[0-9a-f]{1,40}", label):
        return False
    digest = hashlib.sha1(data).hexdigest()
    return label in (digest, digest.lstrip("0") or "0")


def collect_cache(cache, coord, name, expected, dest):
    g, a, v = coord.split(":")
    if any(not x or "/" in x or "\\" in x or x in (".", "..") for x in (g,a,v,name)):
        raise ValueError("Unsafe cache path")
    directory = cache / g / a / v
    matches = []
    if directory.is_dir():
        for path in sorted(directory.glob("*/" + name)):
            if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
                raise ValueError("Invalid cache file")
            data = path.read_bytes()
            if len(data) > 2_000_000:
                raise ValueError("Cache body too large")
            item = copy_file(path, dest / path.parent.name / name, 2_000_000)
            item.update({"cache_sha1_directory": path.parent.name,
                         "sha1_directory_match": cache_label_matches(data, path.parent.name),
                         "authoritative_bytes_match": data == expected if expected is not None else None})
            matches.append(item)
    return {"artifact": name, "copies": matches,
            "exact_match": len(matches) == 1 and matches[0]["authoritative_bytes_match"] is True and matches[0]["sha1_directory_match"]}
def capture(cwd, env, log, rc, expected):
    out = EVIDENCE / "pre-gate"
    out.mkdir(exist_ok=False)
    result = {"command_exit": rc, "capture_status": "PARTIAL", "audit_status": "PENDING_ORIGINAL_GATE",
              "promotion_status": "NOT_AUTHORIZED", "locks": {}, "apks": {}, "graphs": {}, "lint": {}, "metadata_cache": []}
    def save():
        dump(out / "capture-receipt.json", result)
    save()
    try:
        result["raw_log"] = copy_file(log, out / "write-locks.log", 20_000_000)
        result["metadata"] = copy_file(cwd / "gradle/verification-metadata.xml", out / "verification-metadata.xml", 2_000_000)
        result["metadata_match"] = result["metadata"]["sha256"] == XML_SHA
        locks = sorted(cwd.rglob("*.lockfile"))
        for f in locks:
            rel = f.relative_to(cwd).as_posix()
            result["locks"][rel] = copy_file(f, out / "locks" / rel, 10_000_000)
        parts = Path(env["AURA_INVENTORY_GRAPH_DIR"])
        for f in sorted(parts.glob("*.json")):
            result["graphs"][f.name] = copy_file(f, out / "graphs" / f.name, 20_000_000)
        for f in sorted((cwd / "apps/watchface/build/outputs/apk").glob("*/*/*.apk")):
            rel = f.relative_to(cwd).as_posix()
            result["apks"][rel] = copy_file(f, out / "apks" / rel, 50_000_000)
            with zipfile.ZipFile(f) as z:
                result["apks"][rel]["zip_crc_ok"] = not z.testzip() and len(z.namelist()) == len(set(z.namelist()))
        for f in sorted((cwd / "apps/watchface/build/reports").glob("lint-results*")):
            if f.is_file():
                result["lint"][f.name] = copy_file(f, out / "lint" / f.name, 20_000_000)
        save()
        cache = Path(env["GRADLE_USER_HOME"]) / "caches/modules-2/files-2.1"
        for coord, files in sorted(expected.items()):
            target = out / "cache" / coord.replace(":", "__")
            result["metadata_cache"].append({"coordinate": coord,
                **{kind: collect_cache(cache, coord, name, data, target) for kind, (name, data) in files.items()},
                "publisher_trust": "UNREVIEWED", "effective_source": "NOT_ESTABLISHED"})
        result["linked_root_cache"] = []
        for version in ("1.8.0", "1.9.0"):
            coord = "org.jetbrains.kotlinx:kotlinx-coroutines-core:" + version
            for ext in ("pom", "module"):
                name = "kotlinx-coroutines-core-" + version + "." + ext
                result["linked_root_cache"].append({"coordinate": coord,
                    **collect_cache(cache, coord, name, None, out / "linked-root" / coord.replace(":", "__"))})
        from audit_gradle_lock_pilot import read_graph_parts, lock_index, graph_index
        rows = read_graph_parts(out / "graphs", (":", ":apps", ":apps:watchface"))
        result["graph_count"] = len(rows)
        result["lock_graph_match"] = lock_index(out / "locks", sorted((out / "locks").rglob("*.lockfile"))) == graph_index(rows)
        result["counts"] = {"pom_matches": sum(r["pom"]["exact_match"] for r in result["metadata_cache"]),
                            "module_matches": sum(r["module"]["exact_match"] for r in result["metadata_cache"]),
                            "locks": len(result["locks"]), "apks": len(result["apks"]), "graphs": len(result["graphs"])}
        result["capture_status"] = "COMPLETE" if (rc == 0 and result["metadata_match"] and set(result["locks"]) == EXPECTED_LOCKS
            and result["lock_graph_match"] and len(result["graphs"]) == 3 and len(result["apks"]) == 8
            and all(x["zip_crc_ok"] for x in result["apks"].values())
            and result["counts"]["pom_matches"] == result["counts"]["module_matches"] == 30) else "PARTIAL"
    except Exception as exc:
        result["capture_error"] = type(exc).__name__ + ": " + str(exc)
        raise
    finally:
        save()
        print("GPT_R11_CAPTURE " + json.dumps({"command_exit":rc, "capture_status":result["capture_status"], "counts":result.get("counts"), "lock_graph_match":result.get("lock_graph_match"), "error":result.get("capture_error")}), flush=True)
def main():
    expected = intake()
    if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=SOURCE, text=True).strip() != "fa74ed550565fef3d8d3aa11457d8cea0fdedfa4":
        raise ValueError("Original source mismatch")
    sys.path[:0] = [str(SOURCE / "docs/evidence/GPT-12/R03/tools"), str(ROOT.parent / "R10-CODEX-F03")]
    import run_strict
    import run_r10
    original = run_strict.run_logged
    invoked = False
    def hook(argv, cwd, env, path):
        nonlocal invoked
        if path.name == "strict-pilot.log":
            raise ValueError("Diagnostic scope ends before clean replay")
        if path.name != "write-locks.log":
            return original(argv, cwd, env, path)
        if invoked or "--dependency-verification=strict" not in argv or "--write-locks" not in argv:
            raise ValueError("Unexpected diagnostic invocation")
        invoked = True
        rc = original(argv, cwd, env, path)
        capture(Path(cwd), env, path, rc, expected)
        return rc
    run_strict.run_logged = hook
    try:
        run_r10.main()
    finally:
        receipt = EVIDENCE / "pre-gate/capture-receipt.json"
        if receipt.is_file():
            row = json.loads(receipt.read_text())
            row["audit_status"] = "ORIGINAL_GATE_BLOCKED_OR_DIAGNOSTIC_STOP"
            summary = EVIDENCE / "strict-summary.json"
            if summary.is_file():
                row["original_runner_error"] = json.loads(summary.read_text()).get("error")
            dump(receipt, row)
if __name__ == "__main__":
    main()
