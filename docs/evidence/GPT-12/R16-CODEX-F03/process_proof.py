"""Bind a blocked sandbox entry to the live Linux launcher and child."""

from pathlib import Path
import re

UID = 65534
GID = 65534
PREFLIGHT = ("/usr/bin/python3", "-I", "-B", "/init/sandbox_entry.py")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def task_stat(raw):
    end = raw.rfind(")")
    fields = raw[end + 2:].split()
    require(end > 0 and len(fields) > 19, "Invalid /proc stat")
    return fields[0], int(fields[1]), int(fields[19])


def status_fields(raw):
    return dict(line.split(":\t", 1) for line in raw.splitlines() if ":\t" in line)


def proc_reader(pid, name):
    from os import readlink
    file = Path(f"/proc/{pid}") / name
    if name.startswith("ns/"):
        return readlink(file)
    return file.read_bytes() if name == "cmdline" else file.read_text()


def prove(child_info, launcher, launcher_start, target_argv, net, supervisor, read=proc_reader):
    pid = child_info.get("child-pid")
    require(type(pid) is int and pid > 1 and pid != launcher, "Invalid sandbox child identity")
    first = task_stat(read(pid, "stat"))
    require(first[0] not in ("Z", "X") and first[2] >= launcher_start, "Dead or stale sandbox child")
    ancestry, seen = [], {pid}
    current = first[1]
    for _ in range(64):
        require(current > 1 and current not in seen, "Child did not descend from launcher")
        seen.add(current)
        state, ppid, since = task_stat(read(current, "stat"))
        require(state not in ("Z", "X") and launcher_start <= since <= first[2],
                "Invalid ancestor lifetime")
        ancestry.append(current)
        if current == launcher:
            require(since == launcher_start and ppid == supervisor, "Launcher lifetime or parent differs")
            break
        current = ppid
    else:
        raise ValueError("Unbounded child ancestry")
    actual = read(pid, "cmdline").split(b"\0")
    require(actual == [*(s.encode() for s in (*PREFLIGHT, *target_argv)), b""],
            "Unexpected blocked child command")
    value = status_fields(read(pid, "status"))
    require(value["Uid"].split() == [str(UID)] * 4 and value["Gid"].split() == [str(GID)] * 4
            and not value.get("Groups", "").split(), "Unexpected child UID, GID or supplementary groups")
    require(all(int(value[k], 16) == 0 for k in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"))
            and value["NoNewPrivs"] == "1", "Child privilege mask is not empty")
    namespaces = {k: read(pid, "ns/" + k) for k in ("net", "pid", "mnt", "user")}
    require(namespaces["net"] == net, "Unexpected child network namespace")
    require(all(namespaces[k] != read(supervisor, "ns/" + k) for k in ("pid", "mnt", "user")),
            "A child namespace equals the supervisor namespace")
    ids = [int(v) for v in value["NSpid"].split()]
    require(len(ids) >= 2 and ids[0] == pid and ids[-1] == 1, "Child was not PID 1 in the isolated namespace")
    require(task_stat(read(pid, "stat")) == first and task_stat(read(launcher, "stat"))[2] == launcher_start,
            "Child or launcher changed during inspection")
    return {"pid": pid, "first_parent": first[1], "launcher_pid": launcher, "supervisor_pid": supervisor,
            "ancestor_pids": ancestry, "start_ticks": first[2], "namespace_pids": ids,
            "uid": UID, "gid": GID, "groups": [], "capabilities": 0, "no_new_privs": True,
            "namespaces": namespaces, "argv": [*PREFLIGHT, *target_argv]}


def check_session(session):
    require(re.fullmatch("[0-9a-f]{32}", session), "Invalid sandbox session")
