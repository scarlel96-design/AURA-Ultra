"""Verify single fault-order guard mutations on disposable composite copies."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

TARGET = "modules/intelligence/src/main/kotlin/io/github/scarlel96/aura/intelligence/ProtectedBoundary.kt"
SUITE = "io.github.scarlel96.aura.intelligence.Rv04FaultOrderTest"
MUTATIONS = {
    "resample-at-note": (
        "slot.fault = FaultFence(fault.generation, fault.fence)",
        "slot.fault = FaultFence(fault.generation, coordinator.snapshotAcquisitionFence(fault.key.scope))",
        "newestContextIsOneShotAndInvalidInputCannotReplaceFence",
    ),
    "withdraw-recovered-publication": (
        "if (published != null && wasAcquiredAfter(fault, published.capability))",
        "if (published != null && wasAcquiredAfter(fault, published.capability) && false)",
        "independentLateContextDoesNotWithdrawFreshPublication",
    ),
    "mistake-late-old-completion-for-recovery": (
        "wasAcquiredAfter(fault, published.capability)",
        "published.order > fault.order",
        "oldCapabilityThatPublishesAfterCaptureIsWithdrawn",
    ),
    "drop-post-event-open": (
        "open?.takeIf { wasAcquiredAfter(fault, it.capability) }",
        "open?.takeIf { wasAcquiredAfter(fault, it.capability) && false }",
        "mixedOldPublicationAndFreshOpenWithdrawsOnlyOldOrder",
    ),
    "drop-post-event-pending": (
        "pending?.takeIf { wasAcquiredAfter(fault, it.capability) }",
        "pending?.takeIf { wasAcquiredAfter(fault, it.capability) && false }",
        "pendingWithoutOldPublicationSurvivesWithEarlierTombstone",
    ),
    "drop-new-pending-revision": (
        "if (keepPending == null) slot.cursor = null",
        "slot.cursor = null",
        "mixedOldPublicationAndFreshPendingPreserveNewCursorAndFinalTime",
    ),
    "advance-tombstone-to-new-receipt": (
        "            fault.order,\n",
        "            lastIssuedOrder(slot),\n",
        "mixedStateAtMaximumStreamOrderDoesNotWithdrawNewOrder",
    ),
    "overwrite-newer-tombstone": (
        "if (slot.fence > order) return reject(ProtectionIssue.STALE_FAULT)",
        "if (slot.fence > order && false) return reject(ProtectionIssue.STALE_FAULT)",
        "delayedFaultCannotOverwriteNewerTerminalTombstone",
    ),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(ok, message):
    if not ok:
        raise ValueError(message)


def run(root, output, names):
    check(not (root / ".git").exists(), "use a disposable composite copy")
    output.mkdir(parents=True, exist_ok=True)
    source = root / TARGET
    baseline = source.read_bytes()
    project = root / "modules" / "intelligence"
    results = []
    for name in names:
        old, new, test = MUTATIONS[name]
        check(baseline.count(old.encode()) == 1, "mutation is not unique: " + name)
        changed = baseline.replace(old.encode(), new.encode())
        evidence = output / name
        evidence.mkdir()
        xml = project / "build/test-results/test" / f"TEST-{SUITE}.xml"
        xml.unlink(missing_ok=True)
        flags = ["-p", str(project), "test", "--offline", "--no-daemon", "--no-build-cache", "--tests", SUITE + "." + test]
        launcher = (["cmd.exe", "/d", "/c", str(root / "gradlew.bat")] if os.name == "nt"
                    else [str(root / "gradlew")])
        cmd = launcher + flags
        source.write_bytes(changed)
        try:
            with (evidence / "gradle.log").open("wb") as log:
                code = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=False).returncode
            suite = ET.parse(xml).getroot()
            rows = suite.findall("testcase")
            check(len(rows) == 1 and rows[0].get("name") == test + "()", "unexpected targeted test")
            failures = rows[0].findall("failure")
            check(code == 1 and len(failures) == 1 and not rows[0].findall("error") and
                  not rows[0].findall("skipped"), "no isolated failure evidence")
            failure = failures[0]
            if name == "withdraw-recovered-publication":
                check(failure.attrib["type"] == "java.lang.IllegalStateException" and
                      "R03-FAULT-ORDER-01: old same-generation fault must not erase newer publication"
                      in failure.attrib["message"], "not the audit contract check")
            else:
                check(failure.attrib["type"] == "org.opentest4j.AssertionFailedError", "not a JUnit assertion")
            shutil.copyfile(xml, evidence / xml.name)
            result = {"mutation": name, "command": cmd, "tests": 1, "failures": 1, "exit": code,
                      "expected": test, "type": failure.attrib["type"], "message": failure.attrib["message"],
                      "mutant_sha256": sha(changed), "restored_sha256": sha(baseline)}
            (evidence / "result.json").write_bytes((json.dumps(result, indent=2) + "\n").encode())
            results.append(result)
            print(f"{name} DETECTED {test} exit={code}", flush=True)
        finally:
            source.write_bytes(baseline)
            check(source.read_bytes() == baseline, "mutation was not restored")
    (output / "summary.json").write_bytes((json.dumps(results, indent=2) + "\n").encode())


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]), sys.argv[3:])
