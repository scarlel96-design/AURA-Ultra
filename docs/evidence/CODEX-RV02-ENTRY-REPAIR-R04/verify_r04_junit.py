"""Check the exact R03 and R04 test identities and independent probe output."""

from pathlib import Path
import sys
import xml.etree.ElementTree as ET

R03 = Path(__file__).resolve().parent.parent / "CODEX-RV02-ENTRY-REPAIR-R03"
sys.path.insert(0, str(R03))
from verify_junit import cases, require

SUITE = "io.github.scarlel96.aura.intelligence.Rv04FaultOrderTest"
PROBE_OUTPUT = (
    "CONTROL PASS immediate fault, pre-fault rejection, post-fault publication",
    "ACTUAL late-context fault=REJECTED/STALE_FAULT withdrawal=null current=7.0 sibling=9.0 generation=1",
    "ACTUAL event-fence pre=REJECTED/FAULT_FENCE post=ACCEPTED/null generation=1",
)


def verify(xml_dir, output):
    old_domain = cases(R03 / "junit/domain")
    old_intel = cases(R03 / "junit/intelligence")
    domain = cases(xml_dir / "domain")
    intelligence = cases(xml_dir / "intelligence")
    new = {key for key in intelligence if key[0] == SUITE}
    require(len(domain) == 113 and domain.keys() == old_domain.keys(), "Domain identity mismatch")
    require(len(old_intel) == 147 and old_intel.keys() <= intelligence.keys(), "R03 identity mismatch")
    require(len(new) == 17 and intelligence.keys() == old_intel.keys() | new, "unexpected new identities")
    require(not any(domain.values()) and not any(intelligence.values()), "nonpassing result")
    new_suite = ET.parse(xml_dir / "intelligence" / f"TEST-{SUITE}.xml").getroot()
    stdout = new_suite.findtext("system-out", "")
    for line in PROBE_OUTPUT:
        require(line in stdout, "missing exact audit output: " + line)
        print(line)
    groups = {"DOMAIN": domain.keys(), "INTELLIGENCE_R03": old_intel.keys(), "INTELLIGENCE_R04": new}
    output.write_bytes(("\n".join(
        f"{group}\t{kind}\t{case}" for group, ids in groups.items() for kind, case in sorted(ids)
    ) + "\n").encode())
    print("DOMAIN 113 PASS / INTELLIGENCE 164 PASS (147 R03 + 17 R04) / FAIL=0 ERROR=0 SKIP=0")
    if (xml_dir / "rollback").exists():
        rollback = cases(xml_dir / "rollback")
        require(rollback.keys() == old_intel.keys() and not any(rollback.values()), "rollback identity mismatch")
        print("ROLLBACK INTELLIGENCE 147 PASS / FAIL=0 ERROR=0 SKIP=0")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
