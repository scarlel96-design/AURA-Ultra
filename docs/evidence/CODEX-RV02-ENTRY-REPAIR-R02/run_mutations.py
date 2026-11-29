"""Run targeted issuance-fence mutation tests in a disposable source worktree."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

MODULE = Path("modules/domain")
AUTHORITY = MODULE / "src/main/kotlin/io/github/scarlel96/aura/domain/Authority.kt"
FOCUSED = "io.github.scarlel96.aura.domain.AuthorityAcquisitionFenceTest"
MUTANTS = (
    ("equal-is-newer", "acquisitionId > lastAcquisition", "acquisitionId >= lastAcquisition",
     "comparesBeforeEqualAndAfterByIssuanceOrder()"),
    ("uses-next-id", "else record.nextAcquisition - 1", "else record.nextAcquisition",
     "firstIssueIsAfterAnEmptyFence()"),
    ("ignores-saturation",
     "if (record.acquisitionsExhausted) Long.MAX_VALUE else record.nextAcquisition - 1",
     "record.nextAcquisition - 1",
     "lastIdRemainsPermittedUntilExistingOverflowLockButEqualFenceRejectsIt()"),
    ("drops-fence-context",
     """this.seal === seal &&
                this.issuance === issuance &&
                this.sessionToken == sessionToken &&
                this.scope == scope &&
                this.generation == generation &&
                acquisitionId > lastAcquisition""", "acquisitionId > lastAcquisition",
     "aCoordinatorWithTheSameSessionTextCannotBorrowEitherToken()",
     "aFenceFromAnotherScopeCannotBlessAnAuthenticCapability()",
     "regrantRejectsTheOldFenceWithoutResettingTheCounter()"),
    ("bypasses-permits", "if (!permits(capability, scope, request)) {", "if (capability.acquisitionId < 1) {",
     "rejectsForgedCapabilityAndFenceWithoutExposingFenceValues()",
     "twoRequestsShareScopeOrderButCannotBeRetagged()"),
    ("accepts-forged-fence", "val issuedFence = fence as? IssuedAcquisitionFence ?: return false",
     "val issuedFence = fence as? IssuedAcquisitionFence ?: return permits(capability, scope, request)",
     "rejectsForgedCapabilityAndFenceWithoutExposingFenceValues()"),
    ("accepts-non-granted-snapshot",
     """fun snapshotAcquisitionFence(scope: AuthorityScope): AcquisitionFence? {
        val record = records[scope] ?: return null
        if (record.locked || record.state != AuthorityState.GRANTED) {""",
     """fun snapshotAcquisitionFence(scope: AuthorityScope): AcquisitionFence? {
        val record = records[scope] ?: return null
        if (record.locked) {""",
     "missingUnknownAndDeniedScopesDoNotProduceFencesOrNewRecords()"),
    ("consumes-acquisition-id", "        return IssuedAcquisitionFence(",
     "        record.nextAcquisition += 1\n        return IssuedAcquisitionFence(",
     "repeatedReadsPreserveScopeTicketsPermissionsAndNextId()"),
    ("creates-missing-record",
     """fun snapshotAcquisitionFence(scope: AuthorityScope): AcquisitionFence? {
        val record = records[scope] ?: return null""",
     """fun snapshotAcquisitionFence(scope: AuthorityScope): AcquisitionFence? {
        val record = records.getOrPut(scope) { ScopeRecord() }""",
     "missingUnknownAndDeniedScopesDoNotProduceFencesOrNewRecords()"),
)


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args]).decode().strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    root = args.scratch.resolve()
    out = args.output.resolve()
    if root == out or root in out.parents or out in root.parents:
        raise SystemExit("Use separate scratch and evidence paths")
    if git(root, "rev-parse", "HEAD") != args.commit or git(root, "status", "--porcelain"):
        raise SystemExit("Use a clean, exact source-only candidate worktree")
    if not root.is_relative_to(Path.cwd().resolve()):
        raise SystemExit("Use a scratch worktree within the current workspace")
    source = root / AUTHORITY
    original = source.read_bytes()
    lf = original.decode().replace("\r\n", "\n")
    patch_line_end = "\r\n" if b"\r\n" in original else "\n"
    out.mkdir(exist_ok=False)
    xml_file = root / MODULE / f"build/test-results/test/TEST-{FOCUSED}.xml"
    command = [
        str(root / "gradlew.bat"), "-p", str(root / MODULE), "test",
        "--offline", "--no-daemon", "--no-build-cache", "--tests", FOCUSED,
    ]
    summary = []
    try:
        for label, old, new, *expected in MUTANTS:
            if lf.count(old) != 1:
                raise RuntimeError(f"{label}: source fragment is not unique")
            modified = lf.replace(old, new).replace("\n", patch_line_end).encode()
            source.write_bytes(modified)
            xml_file.unlink(missing_ok=True)
            print("RUN", label, flush=True)
            result = subprocess.run(
                [os.environ["ComSpec"], "/d", "/c", *command],
                cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False,
            )
            log = b"COMMAND: " + subprocess.list2cmdline(command).encode() + b"\r\n" + result.stdout
            (out / f"{label}.log").write_bytes(log + f"\r\nGRADLE_EXIT:{result.returncode}\r\n".encode())
            if not xml_file.is_file():
                raise RuntimeError(f"{label}: no new JUnit; setup failure, not a killed mutant")
            xml = xml_file.read_bytes()
            (out / f"{label}.xml").write_bytes(xml)
            suite = ET.fromstring(xml)
            actual = {
                node.attrib["name"]: node.find("failure").attrib["type"]
                for node in suite.findall("testcase") if node.find("failure") is not None
            }
            cases = suite.findall("testcase")
            if (result.returncode != 1 or b"FAILED" not in result.stdout
                    or len(cases) != 11 or len({n.get("name") for n in cases}) != 11
                    or any(n.find("skipped") is not None or n.find("error") is not None for n in cases)
                    or not set(expected).issubset(actual)
                    or set(actual.values()) != {"org.opentest4j.AssertionFailedError"}):
                raise RuntimeError(f"{label}: unexpected outcome {result.returncode} {actual}")
            summary.append(dict(
                mutant=label, expected=expected, failed=sorted(actual), gradle_exit=result.returncode,
                mutant_sha256=hashlib.sha256(modified).hexdigest(), junit_sha256=hashlib.sha256(xml).hexdigest(),
            ))
            print("KILLED", label, len(actual), "assertion failures", flush=True)
    finally:
        source.write_bytes(original)
    if git(root, "status", "--porcelain"):
        raise RuntimeError("Mutation worktree did not return to the source candidate")
    result = dict(source_sha=args.commit, mutations=summary, restored_source_sha256=hashlib.sha256(original).hexdigest())
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"MUTATION_GATE: {len(summary)}/{len(MUTANTS)} killed; source restored")


if __name__ == "__main__":
    main()
