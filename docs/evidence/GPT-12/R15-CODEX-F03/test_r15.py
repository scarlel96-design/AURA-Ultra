"""Exercise new R15 gates with inert fixtures. Never run Gradle."""

from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import os
import sys
import unittest
from unittest.mock import patch
import warnings
import zipfile

from evidence import TASKS, capture_cache, snapshot
from inputs import (HELPERS, LOCK_AND_XML, ROOT, digest, exact_zip, frozen_project,
                    held_identities, helper_modules, reconcile_policy, regular)
from license_scope import nested_notices
from replay import child_command, claim_once, main, os_namespace, replay_bodies, verified_pid


def corpus_fixture():
    rows = {key: {"sha256": pin} for key, pin in held_identities().items()}
    rows.update({(f"fixture:entry:{i}", "entry.pom"): {"sha256": "0" * 64} for i in range(383)})
    approved = {(f"fixture:entry:{i}", "entry.pom"): {} for i in range(54)}
    return rows, approved, set(held_identities())


def bundle(rows):
    out = BytesIO()
    with warnings.catch_warnings(), zipfile.ZipFile(out, "w") as z:
        warnings.simplefilter("ignore", UserWarning)
        for name, raw in rows:
            z.writestr(name, raw)
    return out.getvalue()


class PolicyControls(unittest.TestCase):
    def test_reject_no_grant_before_process_or_input(self):
        with redirect_stderr(StringIO()) as output, patch("replay.helper_modules") as code, \
                patch("replay.attempt") as start:
            self.assertEqual(main(["execute"]), 3)
            self.assertIn("No reviewed product replay grant", output.getvalue())
            code.assert_not_called()
            start.assert_not_called()

    def test_reject_caller_authorization_argument_and_ambient_grant(self):
        with patch.dict(os.environ, {"AURA_REPLAY_APPROVED": "true"}, clear=True), \
                redirect_stderr(StringIO()), patch("replay.attempt") as start:
            self.assertEqual(main(["execute", "--output", "unused"]), 3)
            with self.assertRaises(SystemExit) as error:
                main(["execute", "--held", "none"])
            self.assertEqual(error.exception.code, 2)
            start.assert_not_called()

    def test_status_never_claims_product_execution(self):
        with redirect_stdout(StringIO()) as output, patch("replay.attempt") as start:
            self.assertEqual(main(["status"]), 0)
            self.assertIn('"product_gradle": "NOT_RUN"', output.getvalue())
            start.assert_not_called()

    def test_exact_held_set_cannot_be_omitted_or_changed(self):
        rows, approvals, held = corpus_fixture()
        reconcile_policy(rows, approvals, held)
        key = sorted(held)[0]
        for changed in (set(), held - {key}, held | {("example:new:1", "new.pom")}):
            with self.assertRaisesRegex(ValueError, "Held identity"):
                reconcile_policy(rows, approvals, changed)
        with self.assertRaisesRegex(ValueError, "Held identity"):
            reconcile_policy(rows, {**approvals, key: {}}, held)

    def test_reject_substituted_held_bytes_and_new_unobserved_root(self):
        rows, approvals, held = corpus_fixture()
        key = sorted(held)[0]
        with self.assertRaisesRegex(ValueError, "Held body hash"):
            reconcile_policy({**rows, key: {"sha256": digest(b"changed")}}, approvals, held)
        with self.assertRaisesRegex(ValueError, "Unobserved Coroutines root"):
            reconcile_policy({**rows, (ROOT, "root.pom"): {"sha256": "0" * 64}}, approvals, held)

    def test_missing_and_changed_lock_or_xml_never_pass(self):
        wrong = {name: b"unchanged-looking fixture" for name in LOCK_AND_XML}
        for name in LOCK_AND_XML:
            with self.assertRaisesRegex(ValueError, "inventory"):
                frozen_project({k: b for k, b in wrong.items() if k != name})
        with self.assertRaisesRegex(ValueError, "bytes"):
            frozen_project(wrong)

    def test_verify_exact_bytes_and_reject_changed_or_duplicate_archives(self):
        with TemporaryDirectory() as temp:
            file = Path(temp) / "original.zip"
            good = bundle([("pom", b"original")])
            file.write_bytes(good)
            with exact_zip(file, digest(good)) as opened:
                self.assertEqual(opened.read("pom"), b"original")
            forged = bundle([("pom", b"changed")])
            file.write_bytes(forged)
            with self.assertRaisesRegex(ValueError, "hash differs"), exact_zip(file, digest(good)):
                self.fail("Unapproved archive appeared")
            duplicate = bundle([("pom", b"one"), ("pom", b"two")])
            file.write_bytes(duplicate)
            with self.assertRaisesRegex(ValueError, "index or CRC"), exact_zip(file, digest(duplicate)):
                self.fail("Duplicate record appeared")

    def test_unmodified_helpers_load_and_substituted_code_fails_before_load(self):
        root = Path(os.environ["R15_FIXTURE_ROOT"]).absolute()
        r13 = root / "gpt12-r13-f03/docs/evidence/GPT-12/R13-CODEX-F03"
        r14 = root / "gpt12-r14-f03/docs/evidence/GPT-12/R14-CODEX-F03"
        with TemporaryDirectory() as temp:
            modified = Path(temp)
            (modified / "projection.py").write_text("raise AssertionError('must not execute')")
            with self.assertRaisesRegex(ValueError, "Helper script differs"):
                helper_modules(modified, r14)
        self.assertNotIn("projection", sys.modules)
        try:
            reviewer, adapter = helper_modules(r13, r14)
            self.assertEqual(len(reviewer.ARCHIVES), 7)
            self.assertEqual(adapter.ProductGuard.__name__, "ProductGuard")
        finally:
            for _, name, _ in HELPERS:
                sys.modules.pop(name, None)


class ExecutionAndEvidenceControls(unittest.TestCase):
    def test_child_command_exposes_only_fixed_mounts_and_strict_task_set(self):
        command, child = child_command(bwrap="/usr/bin/bwrap", rootfs="/synthetic/rootfs", gradle="/synthetic/gradle",
                                       work="/synthetic/product", init="/synthetic/init", state=Path("/synthetic/state"), fd=9)
        self.assertIn("--disable-userns", command)
        self.assertIn("--unshare-pid", command)
        self.assertIn("--clearenv", command)
        self.assertEqual(command[command.index("--uid") + 1], "65534")
        self.assertNotIn("--write-locks", child)
        self.assertIn("--dependency-verification=strict", child)
        self.assertEqual(set(child) & set(TASKS), set(TASKS))
        self.assertNotIn("--share-net", command)
        self.assertFalse(any(str(x).lower() in ("/home", "/root", "/etc") for x in command))

    def test_windows_or_nonisolated_host_does_not_pass_guard(self):
        with patch("replay.sys.platform", "win32"):
            with self.assertRaisesRegex(ValueError, "approved Linux"):
                os_namespace()

    def test_same_grant_cannot_claim_two_replays(self):
        with TemporaryDirectory() as temp:
            ledger = Path(temp)
            with patch("replay.sys.platform", "win32"):
                claim_once(ledger, "a" * 40, "first")
                with self.assertRaises(FileExistsError):
                    claim_once(ledger, "a" * 40, "second")
            self.assertEqual((ledger / ("a" * 40 + ".used")).read_text(), "first\n")

    def test_availability_only_is_quarantined_and_exact_holds_require_review(self):
        c = SimpleNamespace(bodies={"observed": b"one", "held": b"two", "available": b"three"},
                            observed={"observed", "held"}, holds={"held"})
        self.assertEqual(replay_bodies(c, {"allowed_held": ["held"]}), {"observed": b"one", "held": b"two"})
        for records in ([], ["held", "available"]):
            with self.assertRaisesRegex(ValueError, "exact reviewed decision"):
                replay_bodies(c, {"allowed_held": records})

    def test_actual_cache_positive_bytes_and_forged_or_extra_bytes(self):
        route = "/central/fixture/a/1/a-1.pom"
        corpus = SimpleNamespace(rows={("fixture:a:1", "a-1.pom"): {"sources": [{"route": route}]}},
                                 bodies={route: b"trusted fixture"})
        for content, served in ((b"trusted fixture", {route}), (b"substituted", {route}),
                                (b"trusted fixture", set())):
            with self.subTest(content=content, served=served), TemporaryDirectory() as temp:
                root = Path(temp)
                state, out = root / "state", root / "out"
                full = state / "gradle-home/caches/modules-2/files-2.1/fixture/a/1/label/a-1.pom"
                full.parent.mkdir(parents=True)
                out.mkdir()
                full.write_bytes(content)
                raw, errors = capture_cache(state, out, corpus, served)
                self.assertTrue((out / "cache.json").is_file())
                if content == b"trusted fixture" and served:
                    self.assertEqual(raw, {route: content})
                    self.assertEqual(errors, [])
                else:
                    self.assertTrue(errors)
                    self.assertEqual(raw, {})

    def test_capture_retains_log_and_trace_on_failed_inert_process(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            state, work, out = root / "state", root / "work", root / "out"
            (state / "trace").mkdir(parents=True)
            work.mkdir()
            out.mkdir()
            (state / "trace/one.jsonl").write_bytes(b"raw trace")
            (out / "gradle.log").write_bytes(b"raw log")
            record, raw, names = snapshot(out, work, state, {"pid": 4, "argv": ["fixture"], "exit": 23, "session": "one"})
            self.assertEqual(names, ["one.jsonl"])
            self.assertEqual(raw["trace/one.jsonl"], b"raw trace")
            self.assertEqual(raw["captured-gradle.log"], b"raw log")
            self.assertEqual(record["gradle_status"], "FAIL")
            self.assertTrue(record["capture_errors"])
            self.assertTrue((out / "capture.json").is_file())

    def test_reject_hardlinked_cache_bytes(self):
        with TemporaryDirectory() as temp:
            target = Path(temp) / "shared"
            target.write_bytes(b"trusted")
            try:
                os.link(target, target.with_name("clone"))
            except PermissionError:
                self.skipTest("Local Windows host denied native hardlink creation")
            with self.assertRaisesRegex(ValueError, "hardlinked"):
                regular(target, 100)

    def test_two_link_stat_rejected_before_file_read(self):
        target = Path("rooted").absolute()
        with patch.object(Path, "resolve", return_value=target), \
                patch.object(Path, "stat", return_value=SimpleNamespace(st_mode=0o100644, st_nlink=2, st_size=10)), \
                patch.object(Path, "open") as reader:
            with self.assertRaisesRegex(ValueError, "hardlinked"):
                regular(target, 100)
            reader.assert_not_called()

    def test_fake_pid_or_foreign_namespace_rejected(self):
        names = {"/proc/8/ns/net": "private", "/proc/8/ns/mnt": "private-mount", "/proc/self/ns/mnt": "host-mount"}
        self.assertEqual(verified_pid({"child-pid": 8}, 9, True, names.__getitem__, "private"), 8)
        for child, live in ((9, True), (8, False), ("8", True)):
            with self.assertRaisesRegex(ValueError, "live child"):
                verified_pid({"child-pid": child}, 9, live, names.__getitem__, "private")
        with self.assertRaisesRegex(ValueError, "namespace identity"):
            verified_pid({"child-pid": 8}, 9, True, names.__getitem__, "foreign")

    def test_notice_scanner_keeps_nested_name_and_exact_digest(self):
        inner = bundle([("META-INF/NOTICE", b"nested notice")])
        outer = bundle([("LICENSE", b"outer license"), ("libs/embedded.jar", inner)])
        self.assertEqual(nested_notices(outer), {"LICENSE": digest(b"outer license"),
                                                 "libs/embedded.jar!/META-INF/NOTICE": digest(b"nested notice")})


if __name__ == "__main__":
    unittest.main()
