"""Run one temporary guard mutation at a time on an isolated composite."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from verify_junit import cases, require


TARGET = "modules/intelligence/src/main/kotlin/io/github/scarlel96/aura/intelligence/ProtectedBoundary.kt"
PREFIX = "io.github.scarlel96.aura.intelligence."
R03 = PREFIX + "Rv02ReceiptBoundaryTest"
MUTATIONS = {
    "no-final-watermark": (
        "slot.finalTime?.let { referenceTime < it } == true",
        "slot.finalTime?.let { referenceTime < it && false } == true",
        PREFIX + "EntryFinalTimeGapTest",
        "laterFinalReadThenEarlierTickAtOrAfterAcceptedAt",
    ),
    "no-begin-generation-reconciliation": (
        "        reconcile(slot, key)\n        if (capability.acquisitionId",
        "        if (capability.acquisitionId",
        PREFIX + "EntryDirectRegrantTest",
        "freshBeginAfterDirectRegrantWithOldOpenReceipt",
    ),
    "stale-sibling-clears-current": (
        "        if (reconcile(slot, key)) return withdrawn(slot)\n        return when (receipt)",
        "        if (reconcile(slot, key)) {\n"
        "            for ((siblingKey, sibling) in slots) {\n"
        "                if (siblingKey.scope == key.scope && sibling !== slot) {\n"
        "                    clearSlot(sibling, WithdrawalReason.NOT_PERMITTED, siblingKey, receipt.generation)\n"
        "                }\n            }\n            return withdrawn(slot)\n        }\n"
        "        return when (receipt)",
        PREFIX + "EntryDirectRegrantTest",
        "oldPublishedSiblingCheckKeepsFreshGeneration",
    ),
    "no-issuance-fence": (
        "(fault.fence == null || !coordinator.wasAcquiredAfter(capability, fault.fence, scope, request))",
        "(fault.fence == null || !coordinator.wasAcquiredAfter(capability, fault.fence, scope, request) && false)",
        PREFIX + "EntryCompletionSemanticsTest",
        "preFaultCapabilityFirstBeginAfterFaultFailsClosed",
    ),
    "retry-budget-reset": (
        "        bound.attempts += 1",
        "        bound.attempts = 1",
        R03,
        "sixthFailureIsTerminalAndDoesNotClearExistingPublication",
    ),
    "deadline-allows-equality": (
        "return if (tick >= receipt.deadline) ProtectionIssue.RECEIPT_EXPIRED else null",
        "return if (tick > receipt.deadline) ProtectionIssue.RECEIPT_EXPIRED else null",
        R03,
        "openDeadlineIsFixedAndExpiresAtEqualityDespiteRetries",
    ),
    "no-deadline-overflow-check": (
        "if (tick > Long.MAX_VALUE - receiptLifetimeMs)",
        "if (tick > Long.MAX_VALUE - receiptLifetimeMs && false)",
        R03,
        "deadlineOverflowDoesNotConsumeOrderOrCapability",
    ),
    "untrusted-fault-context": (
        "if (slot.faultContext !== issued || issued.generation != view.generation ||\n"
        "            issued.state != view.state || issued.locked != view.locked",
        "if (false",
        R03,
        "staleFaultReceiptAndContextCannotClearNewGeneration",
    ),
    "accept-missing-provenance": (
        "if (provenance != ResultProvenance.CURRENT)",
        "if (provenance != null && provenance != ResultProvenance.CURRENT)",
        R03,
        "missingUnknownAndForeignProvenanceFailClosed",
    ),
    "cancel-leaves-open": (
        "if (bound === slot.open) {\n            slot.open = null\n            return reject",
        "if (bound === slot.open) {\n            return reject",
        R03,
        "cancelledOpenPreservesPublicationAndCancelledPendingWithdraws",
    ),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def execute(root, output, names):
    require(not (root / ".git").exists(), "use a separate materialized composite")
    source = root / TARGET
    original = source.read_bytes()
    project = root / "modules" / "intelligence"
    output.mkdir(parents=True, exist_ok=True)
    results = []
    for name in names:
        before, after, suite, expected = MUTATIONS[name]
        old, new = before.encode(), after.encode()
        require(original.count(old) == 1, f"unexpected mutation location: {name}")
        altered = original.replace(old, new)
        evidence = output / name
        evidence.mkdir()
        xml = project / "build" / "test-results" / "test"
        for stale in xml.glob("TEST-*.xml"):
            stale.unlink()
        source.write_bytes(altered)
        command = [
            "cmd.exe", "/d", "/c", str(root / "gradlew.bat"), "-p", str(project),
            "test", "--offline", "--no-daemon", "--no-build-cache", "--tests", suite,
        ] if os.name == "nt" else [
            str(root / "gradlew"), "-p", str(project), "test", "--offline", "--no-daemon",
            "--no-build-cache", "--tests", suite,
        ]
        try:
            with (evidence / "gradle.log").open("wb") as log:
                run = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=False)
            parsed = cases(xml)
            require(all(key[0] == suite for key in parsed), f"unexpected test suite: {name}")
            expected_fail = parsed.get((suite, expected + "()"), {}).get("failure", "")
            require(run.returncode == 1 and expected_fail == "org.opentest4j.AssertionFailedError", f"mutation not detected: {name}")
            require(all(set(events) <= {"failure"} for events in parsed.values()), f"non-assertion result: {name}")
            require(all(not events or events["failure"] == "org.opentest4j.AssertionFailedError"
                        for events in parsed.values()), f"setup or runtime failure: {name}")
            for path in xml.glob("TEST-*.xml"):
                shutil.copyfile(path, evidence / path.name)
            result = {
                "mutation": name, "command": command, "input_sha256": digest(altered), "exit": run.returncode,
                "tests": len(parsed), "assertion_failures": [key[1] for key, events in parsed.items() if events],
                "expected": expected, "source_restored_sha256": digest(original),
            }
            (evidence / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            results.append(result)
            print(f"{name}: expected assertion failed, gradle exit={run.returncode}", flush=True)
        finally:
            source.write_bytes(original)
            require(source.read_bytes() == original, "scratch source not restored")
    (output / "summary.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    execute(Path(sys.argv[1]).resolve(), Path(sys.argv[2]), sys.argv[3:] or list(MUTATIONS))
