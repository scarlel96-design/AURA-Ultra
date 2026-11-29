"""Verify that the Kotlin CI evidence checker rejects incomplete test results."""
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from check_domain_results import (BASELINE_METHODS, D01_METHODS, D01_BRANCH,
                                  RV01_METHODS, RV01_BRANCH, ci_profile, verify)


class DomainEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        for name, methods in BASELINE_METHODS.items():
            count = len(methods)
            suite = ET.Element("testsuite", name="io.github.scarlel96.aura.domain." + name,
                               tests=str(count), failures="0", errors="0", skipped="0")
            for method in sorted(methods):
                ET.SubElement(suite, "testcase", classname=suite.get("name"), name=method)
            ET.ElementTree(suite).write(self.root / f"TEST-{suite.get('name')}.xml")

    def modify(self, edit):
        path = self.root / "TEST-io.github.scarlel96.aura.domain.PipelineTest.xml"
        tree = ET.parse(path)
        edit(tree.getroot())
        tree.write(path)

    def test_baseline(self):
        self.assertEqual(81, verify(self.root))

    def test_missing_suite(self):
        (self.root / "TEST-io.github.scarlel96.aura.domain.PipelineTest.xml").unlink()
        with self.assertRaises(ValueError):
            verify(self.root)

    def test_wrong_count(self):
        self.modify(lambda suite: suite.set("tests", "0"))
        with self.assertRaises(ValueError):
            verify(self.root)

    def test_failure(self):
        self.modify(lambda suite: suite.set("failures", "1"))
        with self.assertRaises(ValueError):
            verify(self.root)

    def test_hidden_skip(self):
        self.modify(lambda suite: ET.SubElement(suite.find("testcase"), "skipped"))
        with self.assertRaises(ValueError):
            verify(self.root)

    def test_duplicate_case(self):
        self.modify(lambda suite: suite.findall("testcase")[1].set("name", suite.findall("testcase")[0].get("name")))
        with self.assertRaises(ValueError):
            verify(self.root)

class D01InventoryTests(unittest.TestCase):
    setUp = DomainEvidenceTests.setUp
    def add_d01(self):
        name = "io.github.scarlel96.aura.domain.PayloadIntegrityTest"
        methods = D01_METHODS["PayloadIntegrityTest"]
        suite = ET.Element("testsuite", name=name, tests=str(len(methods)),
                           failures="0", errors="0", skipped="0")
        for method in sorted(methods):
            ET.SubElement(suite, "testcase", classname=name, name=method)
        self.d01_path = self.root / f"TEST-{name}.xml"
        ET.ElementTree(suite).write(self.d01_path)

    def edit_d01(self, edit):
        tree = ET.parse(self.d01_path)
        edit(tree.getroot())
        tree.write(self.d01_path)

    def test_explicit_inventory_accepts_all_88(self):
        self.add_d01()
        self.assertEqual(88, verify(self.root, "d01"))
        with self.assertRaisesRegex(ValueError, "Unknown or duplicate suite"):
            verify(self.root)

    def test_candidate_cannot_fall_back_to_81(self):
        with self.assertRaisesRegex(ValueError, "Missing baseline suites"):
            verify(self.root, "d01")

    def test_candidate_requires_every_original_suite(self):
        self.add_d01()
        (self.root / "TEST-io.github.scarlel96.aura.domain.PipelineTest.xml").unlink()
        with self.assertRaises(ValueError):
            verify(self.root, "d01")

    def test_candidate_rejects_unknown_method_same_count(self):
        self.add_d01()
        self.edit_d01(lambda s: s.find("testcase").set("name", "invented()"))
        with self.assertRaises(ValueError):
            verify(self.root, "d01")

    def test_candidate_rejects_duplicate_method(self):
        self.add_d01()
        self.edit_d01(lambda s: s.findall("testcase")[1].set("name", s.find("testcase").get("name")))
        with self.assertRaises(ValueError):
            verify(self.root, "d01")

    def test_candidate_rejects_hidden_nonpassing(self):
        self.add_d01()
        for tag in ("failure", "error", "skipped"):
            with self.subTest(tag=tag):
                self.add_d01()
                self.edit_d01(lambda s: ET.SubElement(s.find("testcase"), tag))
                with self.assertRaises(ValueError):
                    verify(self.root, "d01")

    def test_candidate_rejects_extra_suite(self):
        self.add_d01()
        extra = self.root / "TEST-extra.xml"
        extra.write_bytes(self.d01_path.read_bytes())
        with self.assertRaises(ValueError):
            verify(self.root, "d01")

    def test_unknown_profile_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unknown test inventory"):
            verify(self.root, "auto")

    def test_branch_selection_is_exact(self):
        repo = "scarlel96-design/AURA-Ultra"
        for event in ("push", "workflow_dispatch"):
            self.assertEqual("d01", ci_profile(event, "refs/heads/" + D01_BRANCH, "", "", repo))
            self.assertEqual("baseline", ci_profile(event, "refs/heads/main", "", "", repo))
            self.assertEqual("baseline", ci_profile(event, "refs/heads/" + D01_BRANCH + "-other", "", "", repo))
        self.assertEqual("d01", ci_profile("pull_request", "refs/pull/5/merge", D01_BRANCH, repo, repo))
        self.assertEqual("baseline", ci_profile("pull_request", "refs/pull/6/merge", D01_BRANCH, "other/fork", repo))
        with self.assertRaises(ValueError):
            ci_profile("pull_request", "refs/pull/5/merge", "", "", repo)
        with self.assertRaises(ValueError):
            ci_profile("unknown", "refs/heads/" + D01_BRANCH, "", "", repo)


class RV01InventoryTests(unittest.TestCase):
    setUp = DomainEvidenceTests.setUp
    add_d01 = D01InventoryTests.add_d01

    def add_rv01(self):
        name = "io.github.scarlel96.aura.domain.AuthorityContractTest"
        methods = RV01_METHODS["AuthorityContractTest"]
        suite = ET.Element("testsuite", name=name, tests=str(len(methods)),
                           failures="0", errors="0", skipped="0")
        for method in sorted(methods):
            ET.SubElement(suite, "testcase", classname=name, name=method)
        self.rv01_path = self.root / f"TEST-{name}.xml"
        ET.ElementTree(suite).write(self.rv01_path)

    def edit_rv01(self, edit):
        tree = ET.parse(self.rv01_path)
        edit(tree.getroot())
        tree.write(self.rv01_path)

    def test_exact_102_rejects_older_profiles(self):
        self.add_d01()
        self.add_rv01()
        self.assertEqual(102, verify(self.root, "rv01"))
        for profile in ("baseline", "d01"):
            with self.subTest(profile=profile), self.assertRaises(ValueError):
                verify(self.root, profile)

    def test_no_fallback_to_81_or_88(self):
        with self.assertRaises(ValueError):
            verify(self.root, "rv01")
        self.add_d01()
        with self.assertRaises(ValueError):
            verify(self.root, "rv01")

    def test_requires_original_and_d01_suites(self):
        self.add_rv01()
        with self.assertRaises(ValueError):
            verify(self.root, "rv01")
        self.add_d01()
        (self.root / "TEST-io.github.scarlel96.aura.domain.PipelineTest.xml").unlink()
        with self.assertRaises(ValueError):
            verify(self.root, "rv01")

    def test_rejects_renamed_or_duplicate_method(self):
        self.add_d01()
        for kind in ("renamed", "duplicate"):
            with self.subTest(kind=kind):
                self.add_rv01()
                self.edit_rv01(lambda s: s.findall("testcase")[1].set(
                    "name", "invented()" if kind == "renamed" else s.find("testcase").get("name")))
                with self.assertRaises(ValueError):
                    verify(self.root, "rv01")

    def test_rejects_wrong_class_and_missing_method(self):
        self.add_d01()
        self.add_rv01()
        self.edit_rv01(lambda s: s.find("testcase").set("classname", "other.Class"))
        with self.assertRaises(ValueError):
            verify(self.root, "rv01")
        self.add_rv01()
        self.edit_rv01(lambda s: (s.remove(s.find("testcase")), s.set("tests", "13")))
        with self.assertRaises(ValueError):
            verify(self.root, "rv01")

    def test_rejects_nonpassing_counters_and_hidden_results(self):
        self.add_d01()
        for counter_name, tag in (("failures", "failure"), ("errors", "error"), ("skipped", "skipped")):
            with self.subTest(tag=tag):
                self.add_rv01()
                self.edit_rv01(lambda s: s.set(counter_name, "1"))
                with self.assertRaises(ValueError):
                    verify(self.root, "rv01")
                self.add_rv01()
                self.edit_rv01(lambda s: ET.SubElement(s.find("testcase"), tag))
                with self.assertRaises(ValueError):
                    verify(self.root, "rv01")

    def test_rejects_extra_suite(self):
        self.add_d01()
        self.add_rv01()
        (self.root / "TEST-extra.xml").write_bytes(self.rv01_path.read_bytes())
        with self.assertRaises(ValueError):
            verify(self.root, "rv01")

    def test_registered_branch_selection(self):
        repo = "scarlel96-design/AURA-Ultra"
        for event in ("push", "workflow_dispatch"):
            for branch, profile in ((RV01_BRANCH, "rv01"), (D01_BRANCH, "d01"),
                                    ("main", "baseline"), (RV01_BRANCH + "-other", "baseline"),
                                    (RV01_BRANCH.lower(), "baseline")):
                with self.subTest(event=event, branch=branch):
                    self.assertEqual(profile, ci_profile(event, "refs/heads/" + branch, "", "", repo))
        self.assertEqual("baseline", ci_profile("push", "refs/tags/" + RV01_BRANCH, "", "", repo))
        self.assertEqual("rv01", ci_profile("pull_request", "refs/pull/6/merge", RV01_BRANCH, repo, repo))
        self.assertEqual("baseline", ci_profile("pull_request", "refs/pull/6/merge", RV01_BRANCH, "other/fork", repo))
        self.assertEqual("baseline", ci_profile("pull_request", "refs/pull/6/merge", RV01_BRANCH + "-other", repo, repo))
        with self.assertRaises(ValueError):
            ci_profile("pull_request", "refs/pull/6/merge", RV01_BRANCH, "", repo)

    def test_exact_inventory_through_selected_profile(self):
        self.add_d01()
        self.add_rv01()
        repo = "scarlel96-design/AURA-Ultra"
        self.assertEqual(102, verify(self.root, ci_profile("push", "refs/heads/" + RV01_BRANCH, "", "", repo)))
        with self.assertRaises(ValueError):
            verify(self.root, ci_profile("pull_request", "refs/pull/6/merge", RV01_BRANCH, "other/fork", repo))


class RV02FenceInventoryTests(unittest.TestCase):
    setUp = DomainEvidenceTests.setUp
    add_d01 = D01InventoryTests.add_d01
    add_rv01 = RV01InventoryTests.add_rv01

    def add_fence(self):
        from check_domain_results import RV02_FENCE_METHODS
        name = "io.github.scarlel96.aura.domain.AuthorityAcquisitionFenceTest"
        methods = RV02_FENCE_METHODS["AuthorityAcquisitionFenceTest"]
        suite = ET.Element("testsuite", name=name, tests=str(len(methods)),
                           failures="0", errors="0", skipped="0")
        for method in sorted(methods):
            ET.SubElement(suite, "testcase", classname=name, name=method)
        self.fence_path = self.root / f"TEST-{name}.xml"
        ET.ElementTree(suite).write(self.fence_path)

    def edit_fence(self, edit):
        tree = ET.parse(self.fence_path)
        edit(tree.getroot())
        tree.write(self.fence_path)

    def full_inventory(self):
        self.add_d01()
        self.add_rv01()
        self.add_fence()

    def test_exact_113_and_older_profiles(self):
        self.full_inventory()
        self.assertEqual(113, verify(self.root, "rv02-fence"))
        for profile in ("baseline", "d01", "rv01"):
            with self.subTest(profile=profile), self.assertRaises(ValueError):
                verify(self.root, profile)
        self.fence_path.unlink()
        self.assertEqual(102, verify(self.root, "rv01"))
        self.rv01_path.unlink()
        self.assertEqual(88, verify(self.root, "d01"))
        self.d01_path.unlink()
        self.assertEqual(81, verify(self.root))

    def test_requires_every_suite(self):
        self.full_inventory()
        paths = list(self.root.glob("*.xml"))
        self.assertEqual(10, len(paths))
        for path in paths:
            with self.subTest(path=path.name):
                original = path.read_bytes()
                path.unlink()
                with self.assertRaises(ValueError):
                    verify(self.root, "rv02-fence")
                path.write_bytes(original)

    def test_rejects_renamed_duplicate_wrong_class_and_missing(self):
        self.full_inventory()
        edits = (
            lambda s: s.find("testcase").set("name", "invented()"),
            lambda s: s.findall("testcase")[1].set("name", s.find("testcase").get("name")),
            lambda s: s.find("testcase").set("classname", "other.Class"),
            lambda s: (s.remove(s.find("testcase")), s.set("tests", "10")),
        )
        for i, edit in enumerate(edits):
            with self.subTest(edit=i):
                self.add_fence()
                self.edit_fence(edit)
                with self.assertRaises(ValueError):
                    verify(self.root, "rv02-fence")

    def test_rejects_nonpassing_and_hidden_results(self):
        self.full_inventory()
        for counter_name, tag in (("failures", "failure"), ("errors", "error"), ("skipped", "skipped")):
            with self.subTest(tag=tag):
                self.add_fence()
                self.edit_fence(lambda s: s.set(counter_name, "1"))
                with self.assertRaises(ValueError):
                    verify(self.root, "rv02-fence")
                self.add_fence()
                self.edit_fence(lambda s: ET.SubElement(s.find("testcase"), tag))
                with self.assertRaises(ValueError):
                    verify(self.root, "rv02-fence")

    def test_rejects_extra_suite(self):
        self.full_inventory()
        (self.root / "TEST-extra.xml").write_bytes(self.fence_path.read_bytes())
        with self.assertRaises(ValueError):
            verify(self.root, "rv02-fence")

    def test_exact_branch_selection(self):
        from check_domain_results import RV02_FENCE_BRANCH
        repo = "scarlel96-design/AURA-Ultra"
        for event in ("push", "workflow_dispatch"):
            for branch, profile in ((RV02_FENCE_BRANCH, "rv02-fence"), (RV01_BRANCH, "rv01"),
                                    (D01_BRANCH, "d01"), ("main", "baseline"),
                                    (RV02_FENCE_BRANCH + "-other", "baseline"),
                                    ("codex/rv02-domain-fence", "baseline")):
                with self.subTest(event=event, branch=branch):
                    self.assertEqual(profile, ci_profile(event, "refs/heads/" + branch, "", "", repo))
        self.assertEqual("baseline", ci_profile("push", "refs/tags/" + RV02_FENCE_BRANCH, "", "", repo))
        self.assertEqual("rv02-fence", ci_profile("pull_request", "refs/pull/8/merge", RV02_FENCE_BRANCH, repo, repo))
        self.assertEqual("baseline", ci_profile("pull_request", "refs/pull/8/merge", RV02_FENCE_BRANCH, "other/fork", repo))
        with self.assertRaises(ValueError):
            ci_profile("pull_request", "refs/pull/8/merge", RV02_FENCE_BRANCH, "", repo)
