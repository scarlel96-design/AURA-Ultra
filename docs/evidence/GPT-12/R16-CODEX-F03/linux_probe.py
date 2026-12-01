"""Run the actual shared sandbox with an inert Python child only."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import secrets
import socketserver
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from threading import Thread

if __name__ == "__main__" and not sys.flags.isolated:
    raise SystemExit("Use python3 -I -B linux_probe.py")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import replay
from evidence import document
from inputs import LOCK_AND_XML, digest, pinned_stream, regular, relative, require, write_new


def digest_path(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def snapshot_platform(rootfs, bwrap, ip):
    release = Path("/proc/sys/kernel/osrelease").read_text().strip()
    files = {name: Path(value).resolve(strict=True) for name, value in {
        "bwrap": bwrap, "ip": ip, "unshare": "/usr/bin/unshare", "supervisor_python": sys.executable}.items()}
    data = {"kernel_release": release, "kernel_version": Path("/proc/version").read_text().strip(),
            "kernel_version_sha256": digest(Path("/proc/version").read_bytes()),
            "tools": {name: {"path": str(path), "sha256": digest_path(path)} for name, path in files.items()}}
    for name, path in (("kernel_notes_sha256", Path("/sys/kernel/notes")),
                       ("kernel_image_sha256", Path("/boot") / ("vmlinuz-" + release))):
        data[name] = digest_path(path) if path.is_file() else None
    data["rootfs"] = {"bytes": rootfs.stat().st_size, "sha256": digest_path(rootfs)}
    return data


def extract_inert_rootfs(path, pin, into):
    into.mkdir()
    with pinned_stream(path, pin, 8 * 1024**3) as stream, tarfile.open(fileobj=stream, mode="r:") as archive:
        names = set()
        for item in archive:
            name = relative(item.name.removeprefix("./").rstrip("/"))
            require(name not in names and (item.isdir() or item.isfile() or item.issym()) and not item.mode & 0o7000,
                    "Unexpected inert rootfs entry")
            names.add(name)
        archive.extractall(into, filter="data")
    require((into / "usr/bin/python3").is_file(), "Inert rootfs has no Python")


def run_test(args, mode, namespace, bwrap, out):
    out.mkdir()
    session = secrets.token_hex(16)
    with TemporaryDirectory(prefix="aura-r16-probe-") as directory:
        tmp = Path(directory)
        state, gate = replay.prepare_scratch(tmp)
        rootfs, work, init, dummy = (tmp / n for n in ("rootfs", "project", "init", "dummy"))
        extract_inert_rootfs(args.rootfs, args.sha256, rootfs)
        work.mkdir()
        init.mkdir()
        dummy.mkdir()
        write_new(work, "settings.gradle.kts", b"R16 inert fixture\n", 0o644)
        for name in LOCK_AND_XML:
            write_new(work, name, b"R16 inert fixture\n", 0o644)
        for name in ("build", "apps/build", "apps/watchface/build"):
            (work / name).mkdir()
        for name in ("sandbox_entry.py", "inert_child.py"):
            write_new(init, name, regular(Path(__file__).with_name(name), 50_000), 0o644)

        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                self.request.sendall(session.encode())

        with socketserver.TCPServer(("127.0.0.1", 18616), Handler) as local:
            thread = Thread(target=local.serve_forever, daemon=True)
            thread.start()
            target = ["/usr/bin/python3", "-I", "-B", "/init/inert_child.py", mode]
            info = os.pipe()
            command = replay.sandbox_command(bwrap=bwrap, rootfs=rootfs, gradle=dummy, work=work, init=init,
                                             state=state, gate=gate, session=session, fd=info[1], target=target)
            try:
                result = replay.isolated_child(command, target, out / "gradle.log", info, session, namespace,
                                                gate, timeout=4 if mode == "timeout" else 30)
            finally:
                local.shutdown()
                thread.join()
        raw, traces, _, errors = replay.retain(out, work, state, result, type("Inert", (), {"rows": {}})(), [])
        expected_rc = {"normal": 0, "failed": 23, "timeout": -9}[mode]
        require(result["pid"] and result["joined"] and result["exit"] == expected_rc and traces == ["inert.jsonl"],
                "Inert process did not produce the required failure/control evidence")
        require(mode != "timeout" or result["error"] == "Bounded child time elapsed", "Inert timeout reason differs")
        observed = json.loads(raw["trace/inert.jsonl"])
        require(observed["lock_and_xml_writes_denied"] and observed["mode"] == mode and
                observed["product_gradle"] == "NOT_RUN", "Inert trace verification failed")
        document(out, "result.json", {"product_gradle": "NOT_RUN", "inert_status": "PASS", "mode": mode,
                                      "fixture_has_no_apk_or_graphs": True, "capture_notes": errors})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rootfs", type=lambda p: Path(p).absolute(), required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--output", type=lambda p: Path(p).absolute(), required=True)
    args = parser.parse_args()
    try:
        require(replay.AUTHORIZATION is None, "Use an inert-only checkout")
        namespace = replay.os_namespace()
        bwrap, ip = Path("/usr/bin/bwrap").resolve(strict=True), Path("/usr/sbin/ip").resolve(strict=True)
        args.output.mkdir(mode=0o700)
        platform = snapshot_platform(args.rootfs, bwrap, ip)
        require(platform["rootfs"]["sha256"] == args.sha256, "Inert rootfs digest differs")
        document(args.output, "platform.json", platform)
        subprocess.run([str(ip), "link", "set", "dev", "lo", "up"], check=True, env={"PATH": "/usr/bin:/bin"}, timeout=5)
        namespace = replay.os_namespace()
        # This marker is used only on the disposable Linux host, outside the child mounts.
        marker = Path("/tmp/r16-host-cache-marker")
        with marker.open("xb") as f:
            f.write(b"R16 host-only cache fixture")
        try:
            for mode in ("normal", "failed", "timeout"):
                run_test(args, mode, namespace, bwrap, args.output / mode)
        finally:
            marker.unlink()
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print("R16 HOLD: " + str(error), file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
