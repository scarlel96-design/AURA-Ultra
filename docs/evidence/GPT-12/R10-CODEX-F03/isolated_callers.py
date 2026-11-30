"""Verify existing isolated callers on a private committed Strict snapshot."""

import hashlib
import importlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

FILES = (
    "build.gradle.kts", "apps/watchface/build.gradle.kts", "gradle/wrapper/gradle-wrapper.jar",
    "gradle/wrapper/gradle-wrapper.properties", "gradlew", "gradlew.bat",
)
METADATA = "gradle/verification-metadata.xml"
CALLERS = {
    "flavor": "check_flavor_isolation",
    "basic": "check_basic_face_build",
    "material": "check_signature_material_build",
}
JARS = ("wff-validator.jar", "memory-footprint.jar")


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def git(env, cwd, *argv):
    return subprocess.check_output(["git", "-C", str(cwd), *argv], env=env, text=True, timeout=60).strip()


def prove(root, items):
    for relative, expected in items.items():
        target = root / relative
        if not target.is_file() or target.is_symlink() or sha(target) != expected:
            raise ValueError("Isolated input missing or altered: " + relative)


def check_callers(gradle, source, work, env, out, locks_init, metadata_sha, run_logged):
    if sha(work / METADATA) != metadata_sha:
        raise ValueError("Strict replay changed metadata")
    locks = [p.relative_to(work).as_posix() for p in sorted(work.rglob("*.lockfile"))]
    if not locks or any(Path(n).name not in {"gradle.lockfile", "buildscript-gradle.lockfile"} for n in locks):
        raise ValueError("Strict replay lacks expected lockfiles")
    required = {name: sha(work / name) for name in (*FILES, METADATA, *locks)}
    with tempfile.TemporaryDirectory(prefix="aura-r10-callers-") as folder:
        home = Path(folder)
        snapshot = home / "snapshot"
        snapshot.mkdir()
        tar = home / "source.tar"
        subprocess.run(["git", "-C", str(source), "archive", "-o", str(tar), "HEAD"],
                       check=True, timeout=60, env=env)
        subprocess.run(["tar", "-xf", str(tar), "-C", str(snapshot)], check=True, timeout=60, env=env)
        for name in required:
            dest = snapshot / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(work / name, dest)
        prove(snapshot, required)
        child_env = {**env, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
        git(child_env, snapshot, "init", "-q")
        git(child_env, snapshot, "-c", "core.autocrlf=false", "add", "-A")
        git(child_env, snapshot, "-c", "user.name=AURA evidence", "-c", "user.email=audit@example.invalid",
            "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", "commit", "-qm", "Exact strict audit snapshot")
        scratch_commit = git(child_env, snapshot, "rev-parse", "HEAD")
        for path, want in required.items():
            raw = subprocess.check_output(["git", "-C", str(snapshot), "show", f"{scratch_commit}:{path}"],
                                          env=child_env, timeout=10)
            if hashlib.sha256(raw).hexdigest() != want:
                raise ValueError("Private committed input differs: " + path)
        receipt = {"scratch_commit": scratch_commit, "inputs": required, "locks": locks,
                   "drivers_unchanged": list(CALLERS.values()), "commands": {}}
        file = out / "isolated-callers.json"

        def record():
            file.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")

        record()
        (snapshot / ".aura-tools").mkdir(exist_ok=True)
        for name in JARS:
            shutil.copy2(work / ".aura-tools" / name, snapshot / ".aura-tools" / name)
        data = home / "caller-inputs.json"
        data.write_text(json.dumps({"snapshot": str(snapshot), "required": required,
                                    "locks": locks, "gradle": str(gradle), "init": str(locks_init)}),
                        encoding="utf-8")
        inputs_env = {**child_env, "R10_CALLER_INPUTS": str(data)}
        regression = [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests/unit", "-v"]
        rc = run_logged(regression, snapshot, inputs_env, out / "candidate-regression.log")
        receipt["commands"]["candidate-regression"] = rc
        record()
        if rc:
            raise ValueError("Candidate regression failed")
        for label in CALLERS:
            argv = [sys.executable, "-B", __file__, label]
            if label == "material":
                argv += ["--output", str(out / "isolated-material-apks")]
            rc = run_logged(argv, snapshot, inputs_env, out / ("isolated-" + label + ".log"))
            receipt["commands"][label] = rc
            record()
            if rc:
                raise ValueError("Existing isolated caller failed: " + label)
        prove(snapshot, required)
        if git(child_env, snapshot, "status", "--porcelain", "--untracked-files=no"):
            raise ValueError("A caller changed the private committed snapshot")
        print("GPT12_R10_ISOLATED " + json.dumps(receipt, sort_keys=True), flush=True)


def child(label):
    d = json.loads(Path(os.environ["R10_CALLER_INPUTS"]).read_text())
    snapshot = Path(d["snapshot"])
    sys.path.insert(0, str(snapshot / "tools"))
    case = importlib.import_module(CALLERS[label])
    from profile_contract import enabled_profiles, debug_tasks
    copy, run = case.copy_committed_inputs, case.run
    locked = d["required"]
    prove(snapshot, locked)
    seen = False

    def copier(src, root, source, files, directories):
        exact = tuple(dict.fromkeys((*files, *d["locks"])))
        count = copy(src, root, source, exact, directories)
        prove(root, locked)
        print("R10_ISOLATED_INPUT_EXACT " + json.dumps({"caller": label, "source": source,
              "paths": sorted(locked), "snapshot_file_count": count}, sort_keys=True), flush=True)
        return count

    def execute(root, tool, *args, expected=0, timeout=600):
        nonlocal seen
        if tool != "build_profiles.py" or args != ("assemble",):
            return run(root, tool, *args, expected=expected, timeout=timeout)
        if seen or expected != 0:
            raise ValueError("Unexpected isolated assembler invocation")
        seen = True
        prove(root, {p: v for p, v in locked.items()
                     if label != "material" or p != "apps/watchface/build.gradle.kts"})
        # The original Material caller deliberately changes only its disposable PNG config.
        if label == "material":
            rel = "apps/watchface/build.gradle.kts"
            original = (snapshot / rel).read_text(encoding="utf-8")
            expected_body = original.replace("debug {", "debug {\n            isCrunchPngs = false")
            if original.count("debug {") != 1 or (root / rel).read_text(encoding="utf-8") != expected_body:
                raise ValueError("Unexpected disposable Material build configuration")
        argv = [d["gradle"], "--no-daemon", "--stacktrace", "--console=plain",
                "--no-configuration-cache", "--no-build-cache", "--dependency-verification=strict",
                "-I", d["init"], "clean", *debug_tasks(enabled_profiles(root))]
        print("R10_ISOLATED_GRADLE " + json.dumps({"caller": label, "argv": argv}), flush=True)
        subprocess.run(argv, cwd=root, timeout=timeout, check=True)
        prove(root, {p: v for p, v in locked.items()
                     if label != "material" or p != "apps/watchface/build.gradle.kts"})
        return ""

    case.copy_committed_inputs, case.run = copier, execute
    sys.argv = [sys.argv[0], *sys.argv[2:]]
    case.main()
    if not seen:
        raise ValueError("Existing caller did not execute Strict assembler")


if __name__ == "__main__":
    child(sys.argv[1])
