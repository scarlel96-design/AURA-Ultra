"""Test the new R16 controls with no product process and no archived rescan."""

from hashlib import sha1
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import replay
from evidence import cache_label_matches, capture_cache
from process_proof import PREFLIGHT, prove


def stat(parent, start, state="S"):
    return "30 (name with ) chars) " + " ".join([state, str(parent), *(["0"] * 17), str(start), "0"])


def proc_fixture(target):
    fields = {"Uid": "65534 65534 65534 65534", "Gid": "65534 65534 65534 65534",
              "Groups": "", "NoNewPrivs": "1", "NSpid": "30 1"}
    fields.update({name: "0000000000000000" for name in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")})
    cells = {(30, "stat"): stat(20, 120), (20, "stat"): stat(15, 115), (15, "stat"): stat(10, 110),
             (30, "cmdline"): b"\0".join([*(p.encode() for p in (*PREFLIGHT, *target)), b""]),
             (30, "ns/net"): "net:[6]"}
    for name in ("pid", "mnt", "user"):
        cells[30, "ns/" + name] = name + ":6"
        cells[10, "ns/" + name] = name + ":5"
    return fields, cells


class ProcessProof(unittest.TestCase):
    target = ["/usr/bin/python3", "-I", "-B", "/init/inert_child.py", "normal"]

    def verify(self, fields, cells):
        cells[30, "status"] = "\n".join(f"{k}:\t{v}" for k, v in fields.items())
        return prove({"child-pid": 30}, 15, 110, self.target, "net:[6]", 10,
                     read=lambda pid, name: cells[pid, name])

    def test_lifetime_ancestry_identity_and_command_are_recorded(self):
        fields, cells = proc_fixture(self.target)
        info = self.verify(fields, cells)
        self.assertEqual(info["ancestor_pids"], [20, 15])
        self.assertEqual(info["first_parent"], 20)
        self.assertEqual(info["namespace_pids"], [30, 1])
        self.assertEqual((info["uid"], info["gid"], info["capabilities"]), (65534, 65534, 0))

    def test_reject_unrelated_dead_or_reparented_process(self):
        for key, value in (((30, "stat"), stat(1, 120)), ((30, "stat"), stat(20, 120, "Z")),
                           ((15, "stat"), stat(99, 110)), ((20, "stat"), stat(20, 115))):
            with self.subTest(key=key, value=value):
                fields, cells = proc_fixture(self.target)
                cells[key] = value
                with self.assertRaises(ValueError):
                    self.verify(fields, cells)

    def test_reject_forged_privilege_or_namespace_mapping(self):
        for key, value in (("Uid", "0 0 0 0"), ("Gid", "0 0 0 0"), ("Groups", "999"),
                           ("CapBnd", "1"), ("NoNewPrivs", "0"), ("NSpid", "30"), ("NSpid", "30 2")):
            with self.subTest(key=key):
                fields, cells = proc_fixture(self.target)
                fields[key] = value
                with self.assertRaises(ValueError):
                    self.verify(fields, cells)

    def test_reject_wrong_command_and_shared_namespace(self):
        for key, value in (((30, "cmdline"), b"fixture\0"), ((30, "ns/net"), "net:[7]"),
                           ((30, "ns/pid"), "pid:5"), ((30, "ns/user"), "user:5")):
            with self.subTest(key=key):
                fields, cells = proc_fixture(self.target)
                cells[key] = value
                with self.assertRaises(ValueError):
                    self.verify(fields, cells)

    def test_mount_plan_has_protected_parent_and_only_explicit_writable_children(self):
        cmd = replay.sandbox_command(bwrap="/usr/bin/bwrap", rootfs="/fake/rootfs", gradle="/fake/tool",
                                     work="/fake/work", init="/fake/init", state=Path("state"), gate="/fake/gate",
                                     session="a" * 32, fd=9, target=self.target)
        self.assertIn(["--ro-bind", "state", "/state"], [cmd[i:i+3] for i in range(len(cmd))])
        self.assertIn(["--ro-bind", "/fake/gate", "/gate"], [cmd[i:i+3] for i in range(len(cmd))])
        self.assertIn("--as-pid-1", cmd)
        self.assertEqual(sum(x == "--bind" for x in cmd), len(replay.PRIVATE_DIRS) + 3)
        self.assertEqual(cmd[cmd.index("--") + 1:], [*PREFLIGHT, *self.target])


class NewEvidence(unittest.TestCase):
    def test_sha1_label_full_and_old_leading_zero_format(self):
        raw = next(str(i).encode() for i in range(5000) if sha1(str(i).encode()).hexdigest().startswith("00"))
        label = sha1(raw).hexdigest()
        self.assertTrue(cache_label_matches(raw, label))
        self.assertTrue(cache_label_matches(raw, label.lstrip("0")))
        for bad in (label.upper(), label[1:], label[3:], "wrong", "-" + label):
            self.assertFalse(cache_label_matches(raw, bad))

    def test_wrong_sha1_path_preserves_original_and_prevents_admission(self):
        raw = b"R16 exact fixture"
        route = "/central/inert/dep/1/dep-1.pom"
        corpus = SimpleNamespace(rows={("inert:dep:1", "dep-1.pom"): {"sources": [{"route": route}]}},
                                 bodies={route: raw})
        for label, allowed in (("0" * 40, False), (sha1(raw).hexdigest(), True)):
            with self.subTest(label=label), TemporaryDirectory() as directory:
                top = Path(directory)
                rel = f"inert/dep/1/{label}/dep-1.pom"
                f = top / "state/gradle-home/caches/modules-2/files-2.1" / rel
                f.parent.mkdir(parents=True)
                f.write_bytes(raw)
                out = top / "out"
                out.mkdir()
                files, errors = capture_cache(top / "state", out, corpus, {route})
                self.assertEqual((out / "cache" / rel).read_bytes(), raw)
                self.assertEqual(bool(files), allowed)
                self.assertEqual(not errors, allowed)

    def test_real_host_child_exit_23_preserves_log_trace_and_process(self):
        with TemporaryDirectory() as directory:
            top = Path(directory)
            out, work, state = (top / n for n in ("out", "project", "state"))
            for p in (out, work, state / "trace"):
                p.mkdir(parents=True)
            # Simulate a malformed/missing APK output mount with an inert file.
            (state / "wff-build").write_bytes(b"not an output directory")
            action = ("from pathlib import Path; import sys; "
                      "Path(sys.argv[1]).write_bytes(b'actual inert trace'); "
                      "print('actual inert failure', flush=True); sys.exit(23)")
            command = [sys.executable, "-I", "-B", "-c", action, str(state / "trace/inert.jsonl")]
            with (out / "gradle.log").open("wb") as stream:
                child = subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT)
                rc = child.wait(timeout=10)
            self.assertEqual(rc, 23)
            process = {"pid": child.pid, "exit": rc, "argv": command, "joined": True}
            raw, traces, _, errors = replay.retain(out, work, state, process, SimpleNamespace(rows={}), [])
            self.assertEqual(traces, ["inert.jsonl"])
            self.assertEqual(raw["trace/inert.jsonl"], b"actual inert trace")
            self.assertIn(b"actual inert failure", raw["captured-gradle.log"])
            self.assertIn('"exit": 23', (out / "process.json").read_text())
            self.assertIn("Actual APK inventory differs", errors)

    def test_snapshot_error_cannot_prevent_independent_cache_and_receipt(self):
        with TemporaryDirectory() as directory:
            top = Path(directory)
            with patch("replay.snapshot", side_effect=OSError("inert snapshot failure")), \
                    patch("replay.capture_cache", return_value=({}, [])) as capture:
                _, _, _, errors = replay.retain(top, top, top, {"pid": 7, "exit": -9, "joined": True},
                                                 SimpleNamespace(rows={}), [])
                capture.assert_called_once()
            self.assertIn("snapshot: inert snapshot failure", errors)
            self.assertIn('"exit": -9', (top / "process.json").read_text())
            self.assertTrue((top / "retention.json").exists())

    def test_unjoined_child_does_not_expose_writable_paths(self):
        with TemporaryDirectory() as directory, patch("replay.snapshot") as snapshot, \
                patch("replay.capture_cache") as capture:
            top = Path(directory)
            _, _, _, errors = replay.retain(top, top, top, {"pid": 17, "exit": None, "joined": False},
                                             SimpleNamespace(rows={}), [])
            snapshot.assert_not_called()
            capture.assert_not_called()
            self.assertTrue(errors)
            self.assertTrue((top / "process.json").is_file())


if __name__ == "__main__":
    unittest.main()
