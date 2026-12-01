"""Verify live mounts and egress with disposable fixtures, never Gradle."""

import errno
import json
import os
from pathlib import Path
import socket
import sys
import time


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def egress():
    proof = {}
    for family, address in ((socket.AF_INET, ("198.51.100.1", 443)),
                            (socket.AF_INET6, ("2001:db8::1", 443, 0, 0))):
        with socket.socket(family, socket.SOCK_STREAM) as s:
            s.settimeout(1)
            code = s.connect_ex(address)
        check(code in {errno.ENETUNREACH, errno.EHOSTUNREACH}, "External route is not proved absent")
        proof[family.name] = code
    return proof


def main():
    mode = sys.argv[1]
    for path in ("/tmp/r16-host-cache-marker", "/root/.gradle", "/root/.m2/repository"):
        check(not os.path.lexists(path), "Host cache appeared: " + path)
    mounts = {}
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        bits = line.split()
        mounts[bits[4]] = bits[5].split(",")
    for path in ("/project", "/opt/gradle", "/init", "/state", "/gate"):
        check("ro" in mounts.get(path, []), "Read-only mount is missing: " + path)
    names = ("buildscript-gradle.lockfile", "apps/buildscript-gradle.lockfile",
             "apps/watchface/buildscript-gradle.lockfile", "apps/watchface/gradle.lockfile",
             "gradle/verification-metadata.xml")
    for name in names:
        path = Path("/project", name)
        check(path.read_text() == "R16 inert fixture\n", "Fixture bytes differ")
        try:
            with path.open("ab") as out:
                out.write(b"forbidden")
        except OSError as error:
            check(error.errno in {errno.EROFS, errno.EACCES, errno.EPERM}, "Unexpected fixture failure")
        else:
            raise ValueError("Fixture is writable")
    with socket.create_connection(("127.0.0.1", 18616), timeout=2) as client:
        check(client.recv(128).decode() == os.environ["AURA_SESSION"], "Local supervisor reply differs")
    proof = {"mode": mode, "uid": os.getuid(), "gid": os.getgid(), "egress_errno": egress(),
             "lock_and_xml_writes_denied": list(names), "product_gradle": "NOT_RUN"}
    Path("/state/trace/inert.jsonl").write_text(json.dumps(proof) + "\n")
    print("R16 INERT " + json.dumps(proof, sort_keys=True), flush=True)
    if mode == "timeout":
        time.sleep(90)
    return 23 if mode == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
