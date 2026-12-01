"""Check the live sandbox before replacing this process with Gradle."""

import os
from pathlib import Path
import re
import socket
import sys
import time


def need(condition, message):
    if not condition:
        raise SystemExit("R15 SANDBOX HOLD: " + message)


def main():
    need(os.getuid() == os.geteuid() == 65534 and os.getgid() == os.getegid() == 65534, "wrong consumer identity")
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    need(all(int(status[k].strip(), 16) == 0 for k in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")),
         "consumer capabilities are present")
    need(not status.get("Groups", "").split(), "supplementary groups are present")
    need(status["NoNewPrivs"].strip() == "1", "no_new_privs was not set")
    need({name for _, name in socket.if_nameindex()} == {"lo"}, "unexpected network interface")
    need(all(line.split()[0] == "lo" for line in Path("/proc/net/route").read_text().splitlines()[1:]),
         "unexpected IPv4 route")
    need(all(line.split()[-1] == "lo" for line in Path("/proc/net/ipv6_route").read_text().splitlines()),
         "unexpected IPv6 route")
    need(os.environ.get("HOME") == "/state/home" and os.environ.get("GRADLE_USER_HOME") == "/state/gradle-home",
         "consumer environment has another home")
    need(all(not any(Path("/state", n).iterdir()) for n in ("gradle-home", "maven", "home", "project-cache")),
         "ambient cache or init script")
    need(all(not os.access(path, os.W_OK) for path in ("/project", "/project/settings.gradle.kts",
                                                       "/project/gradle/verification-metadata.xml", "/init", "/opt/gradle")),
         "immutable project or toolchain is writable")
    args = sys.argv[1:]
    product = bool(args) and args[0] == "/opt/gradle/bin/gradle"
    inert = args in (["/usr/bin/python3", "-I", "-B", "/init/inert_child.py", "normal"],
                     ["/usr/bin/python3", "-I", "-B", "/init/inert_child.py", "failed"],
                     ["/usr/bin/python3", "-I", "-B", "/init/inert_child.py", "timeout"])
    need(inert or product and "--dependency-verification=strict" in args and "--write-locks" not in args,
         "wrong child command")
    session = os.environ.get("AURA_SESSION", "")
    need(re.fullmatch("[0-9a-f]{32}", session) and not os.access("/gate", os.W_OK),
         "invalid or writable supervisor gate")
    end = time.monotonic() + 25
    go = Path("/gate/continue")
    while not go.is_file():
        need(time.monotonic() < end, "supervisor did not release the child")
        time.sleep(0.025)
    need(go.read_text().strip() == session, "the supervisor gate was not issued to this session")
    print("R15_SANDBOX_READY uid=65534 network=lo homes=empty permissions=readonly", flush=True)
    os.execv(args[0], args)


if __name__ == "__main__":
    main()
