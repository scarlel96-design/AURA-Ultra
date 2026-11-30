"""Stage one clean Strict replay. Execution requires a separately reviewed grant."""

import argparse
from collections import Counter
from hashlib import file_digest
import io
import json
import os
from pathlib import Path
import re
import select
import signal
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile

# Require isolated Python for the CLI. Load only this reviewed directory.
if __name__ == "__main__" and not sys.flags.isolated:
    raise SystemExit("Use python -I -B replay.py")
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from evidence import GRAPH_TASKS, MAX_LOG, TASKS, capture_cache, compare_outputs, document, snapshot
from inputs import (SOURCE, SOURCE_INVENTORY, digest, helper_modules, json_load, package, pinned_stream, regular,
                    relative, require, source_copy, write_new)


# A new reviewed commit must bind the user/lead decisions and runner bytes.
# No option, environment variable or caller file can set this grant.
AUTHORIZATION = None
DIST = "4f2135b741f272acc88c168a52202a0a63fceee0cd61ee753da79694cd2b1e4b"
WRAPPER = {
    "gradle/wrapper/gradle-wrapper.jar": "621008afc4f5d59357fcf06ffa644dd5aade5e091bdc363742710445f73cdaf8",
    "gradle/wrapper/gradle-wrapper.properties": "e0e1ce118e9872fe4222e76770a810bddb951a3eb40631ba09e78c4a3dc95447",
    "gradlew": "a5a5c199ba02189ae8c46a334223371a20599d9c298ef65e7540ede4a3f72d59",
    "gradlew.bat": "f17917f8dbe61182b149273ee78090fec1197442c3f38276af907bfa5190db16",
}
INIT = {
    "gradle_lock_pilot.init.gradle": "9f09ddffd822c7fb776d66191752e2a7a4ee0e8e752cff9db90f4c08addf1c84",
    "gradle_inventory.init.gradle": "ddc75f692bb5e70ee9362a2c4c3b70d089652612305b795d1f178029543815ef",
    "sandbox_entry.py": "d07f41cd979cdacc48c37cdef486fac45ac02bacc6af25bb4d0421d81d4dd357",
}


def status():
    return {"authorization": "HOLD" if AUTHORIZATION is None else "REVIEWED_GRANT_PRESENT",
            "product_gradle": "NOT_RUN", "source": SOURCE, "historical_holds": 6, "required_observed_routes": 363,
            "approved_metadata": 54, "isolated_inputs": 389, "exact_get_misses": 155}


def authorize():
    require(AUTHORIZATION is not None, "No reviewed product replay grant")
    grant = AUTHORIZATION
    require(set(grant) == {"lead", "user", "rootfs_sha256", "allowed_held", "bwrap_sha256", "ip_sha256"},
            "Incomplete reviewed grant")
    for field in ("lead", "user"):
        require(re.fullmatch("[0-9a-f]{40}", grant[field]), "Invalid immutable authorization reference")
    for field in ("rootfs_sha256", "bwrap_sha256", "ip_sha256"):
        require(re.fullmatch("[0-9a-f]{64}", grant[field]), "Invalid reviewed platform digest")
    return grant


def os_namespace():
    require(sys.platform == "linux" and os.geteuid() == 0, "Require the approved Linux supervisor")
    own = os.readlink("/proc/self/ns/net")
    parent = os.readlink(f"/proc/{os.getppid()}/ns/net")
    require(own != parent and own != os.readlink("/proc/1/ns/net"), "Require a distinct network namespace")
    require({name for _, name in socket.if_nameindex()} == {"lo"}, "Require loopback as the only interface")
    for line in Path("/proc/net/route").read_text().splitlines()[1:]:
        require(line.split()[0] == "lo", "Unexpected IPv4 route")
    for line in Path("/proc/net/ipv6_route").read_text().splitlines():
        require(line.split()[-1] == "lo", "Unexpected IPv6 route")
    return {"network_namespace": own, "interfaces": ["lo"]}


def pin_file(path, expected):
    path = path.absolute()
    require(path.resolve(strict=True) == path and path.is_file(), "Aliased platform input")
    with path.open("rb") as stream:
        require(file_digest(stream, "sha256").hexdigest() == expected, "Platform input digest differs: " + path.name)


def toolchain(bundle, scratch, grant):
    rootfs = scratch / "rootfs"
    rootfs.mkdir()
    archive = bundle / "runner-rootfs.tar"
    # The reviewed rootfs excludes Gradle, SDK caches, credentials and host homes.
    with pinned_stream(archive, grant["rootfs_sha256"], 8 * 1024**3) as stream, \
            tarfile.open(fileobj=stream, mode="r:") as z:
        names = set()
        for item in z:
            name = relative(item.name.removeprefix("./").rstrip("/"))
            require(name not in names and not item.islnk(), "Repeated or hardlinked rootfs entry")
            names.add(name)
            require(item.isdir() or item.isfile() or item.issym(), "Unexpected rootfs member")
            require(not (item.mode & 0o7000), "Privileged rootfs member")
        z.extractall(rootfs, filter="data")
    for probe in ("usr/bin/python3", "opt/jdk/release", "opt/jdk/bin/java", "opt/android/platforms/android-37/android.jar",
                  "opt/android/build-tools/36.0.0/aapt2"):
        require((rootfs / probe).is_file(), "Missing reviewed JDK17 or Android SDK37 file: " + probe)
    require(re.search(rb'(?m)^JAVA_VERSION="17(?:\.|")', regular(rootfs / "opt/jdk/release", 30_000)),
            "Reviewed JDK major differs")
    dist = regular(bundle / "gradle-9.9.3-bin.zip", 200_000_000)
    require(digest(dist) == DIST, "Official previously signed Gradle ZIP differs")
    gradle = scratch / "gradle-bin"
    gradle.mkdir()
    with zipfile.ZipFile(io.BytesIO(dist)) as z:
        seen = set()
        for item in z.infolist():
            name = relative(item.filename.rstrip("/"))
            require(name.startswith("gradle-9.9.3") and name not in seen, "Unexpected Gradle distribution member")
            seen.add(name)
            if not item.is_dir():
                tail = name.removeprefix("gradle-9.9.3/")
                write_new(gradle, tail, z.read(item), 0o755 if tail == "bin/gradle" else 0o644)
    require((gradle / "bin/gradle").is_file(), "Official Gradle entry is missing")
    return rootfs, gradle


def write_over(work, name, raw, mode):
    path = work / relative(name)
    path.unlink()
    write_new(work, name, raw, mode)


def stage_product(args, scratch, corpus, endpoint, session):
    from historical_scripts import CANDIDATE_PINS, candidate_scripts
    from product_entry import BASE, project

    work = scratch / "project"
    work.mkdir()
    source_copy(args.source, work)
    base = {name: regular(work / name, 100_000) for name in BASE}
    candidate = candidate_scripts(base)
    scoped = project(base, candidate, CANDIDATE_PINS, endpoint, session)
    for name, raw in scoped.items():
        write_over(work, name, raw, 0o644)
    for name, pin in WRAPPER.items():
        raw = regular(args.toolchain / "wrapper" / name, 100_000)
        require(digest(raw) == pin, "Historical verified Wrapper copy differs")
        write_over(work, name, raw, 0o755 if name == "gradlew" else 0o644)
    for name, raw in corpus.frozen.items():
        write_new(work, name, raw, 0o644)
    init = scratch / "init"
    init.mkdir()
    for name, pin in INIT.items():
        raw = regular(Path(__file__).with_name(name), 100_000)
        require(digest(raw) == pin, "Historical init file differs")
        write_new(init, name, raw, 0o644)
    return work, init


def child_command(*, bwrap, rootfs, gradle, work, init, state, fd):
    args = [str(bwrap), "--unshare-user", "--unshare-pid", "--unshare-ipc", "--unshare-uts",
            "--unshare-cgroup", "--uid", "65534", "--gid", "65534",
            "--disable-userns", "--cap-drop", "ALL", "--new-session", "--die-with-parent", "--clearenv",
            "--info-fd", str(fd), "--ro-bind", str(rootfs), "/", "--proc", "/proc", "--dev", "/dev",
            "--tmpfs", "/tmp", "--ro-bind", str(gradle), "/opt/gradle", "--ro-bind", str(work), "/project",
            "--ro-bind", str(init), "/init", "--bind", str(state), "/state", "--chdir", "/project"]
    for src, dst in (("root-build", "build"), ("apps-build", "apps/build"), ("wff-build", "apps/watchface/build")):
        args += ["--bind", str(state / src), "/project/" + dst]
    env = {"PATH": "/bin:/usr/bin", "HOME": "/state/home", "GRADLE_USER_HOME": "/state/gradle-home",
           "JAVA_HOME": "/opt/jdk", "ANDROID_HOME": "/opt/android", "ANDROID_SDK_ROOT": "/opt/android",
           "TMPDIR": "/tmp", "LANG": "C.UTF-8", "AURA_INVENTORY_GRAPH_DIR": "/state/graphs"}
    for k, v in env.items():
        args += ["--setenv", k, v]
    gradle_argv = ["/opt/gradle/bin/gradle", "-Dorg.gradle.internal.operations.trace.dir=/state/trace",
                   "-Dorg.gradle.internal.operations.trace.tree=false", "-Dmaven.repo.local=/state/maven",
                   "-p", "/project", "--project-cache-dir", "/state/project-cache", "--no-daemon",
                   "--no-parallel", "--no-build-cache", "--no-configuration-cache", "--console=plain",
                   "--dependency-verification=strict", "--rerun-tasks",
                   "-I", "/init/gradle_lock_pilot.init.gradle", "-I", "/init/gradle_inventory.init.gradle",
                   *GRAPH_TASKS, *TASKS]
    return args + ["--", "/usr/bin/python3", "-I", "-B", "/init/sandbox_entry.py", *gradle_argv], gradle_argv


def verified_pid(value, supervisor_pid, live, readlink, network):
    pid = value.get("child-pid")
    require(type(pid) is int and pid > 1 and pid != supervisor_pid and live,
            "Sandbox supervisor did not identify a live child")
    require(readlink(f"/proc/{pid}/ns/net") == network
            and readlink(f"/proc/{pid}/ns/mnt") != readlink("/proc/self/ns/mnt"), "Actual child namespace identity differs")
    return pid


def isolated_child(command, gradle_argv, log_path, info, guard, namespace):
    record = {"pid": None, "argv": gradle_argv, "launcher_pid": None, "launcher_argv": command,
              "session": guard.session, "isolation": namespace, "exit": None, "error": None}
    read_fd, write_fd = info
    child = None
    try:
        with log_path.open("xb") as log:
            child = subprocess.Popen(command, stdin=subprocess.DEVNULL, env={"PATH": "/usr/bin:/bin"},
                                     stdout=log, stderr=subprocess.STDOUT, pass_fds=(write_fd,),
                                     start_new_session=True)
            record["launcher_pid"] = child.pid
            os.close(write_fd)
            write_fd = None
            proof = bytearray()
            deadline = time.monotonic() + 15
            while True:
                require(bool(select.select([read_fd], [], [], max(0, deadline - time.monotonic()))[0]),
                        "Sandbox child identity timed out")
                piece = os.read(read_fd, 4096)
                if not piece:
                    break
                proof.extend(piece)
                require(len(proof) < 16_384 and time.monotonic() < deadline, "Sandbox child identity exceeded bound")
            child_info = json_load(proof)
            pid = verified_pid(child_info, child.pid, child.poll() is None, os.readlink, namespace["network_namespace"])
            record["pid"] = pid
            record["sandbox_info"] = child_info
            deadline = time.monotonic() + 1200
            while child.poll() is None:
                with guard._lock:
                    require(not guard._denied, "Repository rejected a request")
                require(time.monotonic() < deadline, "Bounded child time elapsed")
                require(log_path.stat().st_size <= MAX_LOG, "Gradle log bound exceeded")
                time.sleep(0.1)
    except (OSError, ValueError) as error:
        record["error"] = str(error)
    finally:
        if child is not None:
            if child.poll() is None:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            record["exit"] = child.wait(timeout=20)
        for fd in (read_fd, write_fd):
            if fd is not None:
                os.close(fd)
    return record


def claim_once(root, lead, session):
    require(re.fullmatch("[0-9a-f]{40}", lead), "Invalid one-shot grant identity")
    require(root.is_dir() and root.resolve(strict=True) == root.absolute(), "One-shot ledger is not prepared")
    if sys.platform == "linux":
        perms = root.stat()
        require(perms.st_uid == 0 and perms.st_mode & 0o077 == 0, "One-shot ledger is not root-only")
    write_new(root, lead + ".used", (session + "\n").encode())


def replay_bodies(corpus, grant):
    require(grant["allowed_held"] == sorted(corpus.holds), "Six held routes lack an exact reviewed decision")
    require(corpus.holds <= corpus.observed <= corpus.bodies.keys(), "Observed-route inventory differs")
    # Availability evidence alone does not admit a new product request.
    return {path: corpus.bodies[path] for path in sorted(corpus.observed)}


def attempt(args, grant, corpus, adapter):
    bodies = replay_bodies(corpus, grant)
    namespace = os_namespace()
    bwrap, ip = Path("/usr/bin/bwrap"), Path("/usr/sbin/ip")
    for path, field in ((bwrap, "bwrap_sha256"), (ip, "ip_sha256")):
        pin_file(path, grant[field])
    subprocess.run([str(ip), "link", "set", "dev", "lo", "up"], check=True,
                   env={"PATH": "/usr/bin:/bin"}, timeout=5)
    namespace = os_namespace()
    args.output.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix="aura-r15-") as directory:
        scratch = Path(directory)
        rootfs, gradle = toolchain(args.toolchain, scratch, grant)
        state = scratch / "state"
        state.mkdir(mode=0o700)
        os.chown(state, 65534, 65534)
        for name in ("trace", "graphs", "gradle-home", "project-cache", "maven", "home", "root-build", "apps-build", "wff-build"):
            p = state / name
            p.mkdir(mode=0o700)
            os.chown(p, 65534, 65534)
        guard = adapter.ProductGuard([(p, digest(raw)) for p, raw in bodies.items()],
                                     bodies.items(), corpus.misses, corpus.observed)
        with adapter.serve(guard) as endpoint:
            work, init = stage_product(args, scratch, corpus, endpoint, guard.session)
            for path in ("build", "apps/build", "apps/watchface/build"):
                (work / path).mkdir()
            document(args.output, "stage.json", {"source": SOURCE, "source_inventory_sha256": SOURCE_INVENTORY,
                      "approval": grant, "session": guard.session, "observed": sorted(corpus.observed),
                      "held": sorted(corpus.holds), "exact_get_misses": len(corpus.misses),
                      "retained": {name: digest(body) for name, body in corpus.frozen.items()},
                      "gradle_distribution_sha256": DIST, "wrapper": WRAPPER, "init": INIT})
            claim_once(Path("/var/lib/aura-f03/replay-ledger"), grant["lead"], guard.session)
            info = os.pipe()
            command, argv = child_command(bwrap=bwrap, rootfs=rootfs, gradle=gradle, work=work, init=init, state=state, fd=info[1])
            result = isolated_child(command, argv, args.output / "gradle.log", info, guard, namespace)
        # No child can write after the PID namespace exits. Preserve before adjudication.
        document(args.output, "http-events.json", guard._events)
        # Bind-mounted output is visible under state once the child mount namespace closes.
        for path, name in (("build", "root-build"), ("apps/build", "apps-build"), ("apps/watchface/build", "wff-build")):
            (work / path).rmdir()
            (state / name).rename(work / path)
        capture, raw, traces = snapshot(args.output, work, state, result)
        report = {"capture": digest((args.output / "capture.json").read_bytes()), "audit": "BLOCKED",
                  "session": guard.session, "process_exit": result["exit"]}
        try:
            served = {e["path"] for e in guard._events if e["status"] == 200 and e["method"] == "GET"}
            files, cache_errors = capture_cache(state, args.output, corpus, served)
            require(not result["error"] and result["exit"] == 0 and not capture["capture_errors"] and not cache_errors,
                    "Product process, capture or cache gate failed")
            compare_outputs(raw, corpus.graphs)
            sealed = guard.finalize(trace=raw["trace/" + traces[0]], cache=files.items(),
                                    process=result, expected_endpoint=endpoint)
            guard.validate(sealed)
            report.update(audit="PASS_CANDIDATE_ONLY", cache=digest((args.output / "cache.json").read_bytes()),
                          transport=document(args.output, "session.json", sealed))
        except (OSError, ValueError, KeyError) as error:
            report["reason"] = str(error)
        report["approval"] = {k: grant[k] for k in ("lead", "user")}
        report["http_events"] = digest((args.output / "http-events.json").read_bytes())
        document(args.output, "review.json", report)
        return 0 if report["audit"] == "PASS_CANDIDATE_ONLY" else 4


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("status", "verify-inputs", "execute"))
    for name in ("archives", "r13", "r14", "source", "toolchain", "output"):
        parser.add_argument("--" + name, type=lambda v: Path(v).absolute())
    args = parser.parse_args(argv)
    if args.mode == "status":
        print(json.dumps(status(), sort_keys=True))
        return 0
    try:
        grant = authorize() if args.mode == "execute" else None
        require(args.archives and args.r13 and args.r14, "Supply exact original input archive and helper paths")
        if grant:
            require(args.source and args.toolchain and args.output, "Supply historical source, reviewed toolchain, and new evidence path")
            os_namespace()
        indexer, adapter = helper_modules(args.r13, args.r14)
        corpus = package(indexer, args.archives, args.r13, args.r14)
        if grant:
            return attempt(args, grant, corpus, adapter)
        if args.output:
            from license_scope import catalog
            args.output.mkdir()
            document(args.output, "license-scope.json", catalog(corpus))
        print(json.dumps({**status(), "index": indexer.INDEX, "inputs": "VERIFIED_NO_BUILD",
                          "held_routes": sorted(corpus.holds)}, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print("R15 HOLD: " + str(error), file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
