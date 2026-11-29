"""Compile exact isolated modules without adding production dependencies."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
WORKSPACE = Path(sys.argv[1]).resolve()
SCRATCH = Path(sys.argv[2]).resolve()
def require(ok, message):
    if not ok:
        raise ValueError(message)
def run(args):
    subprocess.run(args, check=True)
def load(entry):
    repo = WORKSPACE / "pinned" / entry["checkout"]
    sha = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    require(sha == entry["ref"], "wrong checkout")
    line = subprocess.check_output(["git", "-C", str(repo), "ls-tree", "HEAD", "--", entry["path"]], text=True).strip()
    require(line == entry["mode"] + " blob " + entry["blob"] + "\t" + entry["path"], "wrong tree entry")
    raw = subprocess.check_output(["git", "-C", str(repo), "cat-file", "blob", entry["blob"]])
    require(hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == entry["blob"], "wrong blob")
    return raw
def main():
    manifest = json.loads((HERE / "manifest.json").read_text())
    rows, suites = manifest["sources"], manifest["suites"]
    require(len(rows) == 40 and len({x["path"] for x in rows}) == 40 and len(suites) == 13, "inventory")
    require(not SCRATCH.exists(), "scratch exists")
    SCRATCH.mkdir()
    for row in rows:
        dst = SCRATCH / row["path"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(load(row))
    expected = {s["entry"]: load(s) for s in suites}
    print("SOURCE_BLOBS 40/40; LOG_BLOBS 13/13", flush=True)
    run(["kotlinc", "-version"])
    run(["java", "-version"])
    deps = {"domain": [], "intelligence": ["domain"], "cache": [], "weather": ["cache"],
            "health": [], "sensors": [], "complications": []}
    jars = {}
    for module, dependencies in deps.items():
        base = SCRATCH / "modules" / module
        sources = sorted(str(p) for p in (base / "src/main").rglob("*.kt"))
        require(bool(sources), "missing module")
        output = SCRATCH / (module + ".jar")
        args = ["kotlinc", *sources, "-module-name", module, "-jvm-target", "17"]
        if dependencies:
            args += ["-classpath", os.pathsep.join(str(jars[d]) for d in dependencies)]
        run(args + ["-d", str(output)])
        jars[module] = output
        print("MODULE_COMPILED", module, len(sources), flush=True)
    # Test modules against production JARs, not one flattened module.
    all_cp = os.pathsep.join(str(v) for v in jars.values())
    test_jars = {}
    for module in ("cache", "weather", "health", "sensors", "complications"):
        tests = sorted(str(p) for p in (SCRATCH / "modules" / module / "src/test").rglob("*.kt"))
        require(bool(tests), "missing test source")
        out = SCRATCH / (module + "-tests.jar")
        run(["kotlinc", *tests, "-module-name", module + "_tests", "-jvm-target", "17",
             "-classpath", all_cp, "-Xfriend-paths=" + str(jars[module]), "-include-runtime", "-d", str(out)])
        test_jars[module] = out
    total = 0
    for suite in suites:
        raw = subprocess.check_output(["java", "-cp", str(test_jars[suite["module"]]) + os.pathsep + all_cp, suite["entry"]])
        require(raw == expected[suite["entry"]], "raw log mismatch: " + suite["entry"])
        lines = [line for line in raw.decode().splitlines() if line.startswith("PASS ")]
        require(len(lines) == suite["count"] and len(set(lines)) == len(lines), "wrong test identities")
        print(raw.decode(), end="", flush=True)
        total += len(lines)
        print("SUITE_VERIFIED", suite["entry"], len(lines), flush=True)
    require(total == 232, "wrong total")
    print("MODULE_COMPATIBILITY_RESULT 7 production modules; 232 PASS; 13 exact logs", flush=True)

if __name__ == "__main__":
    main()
