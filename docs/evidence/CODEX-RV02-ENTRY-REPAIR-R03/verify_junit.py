"""Compare RV02 result identities without changing a shared checker."""

from pathlib import Path
import sys
import xml.etree.ElementTree as ET


def cases(folder):
    result = {}
    files = list(folder.glob("TEST-*.xml"))
    if not files:
        raise ValueError(f"no XML: {folder}")
    for path in files:
        root = ET.parse(path).getroot()
        tests = root.findall("testcase")
        if len(tests) != int(root.attrib["tests"]):
            raise ValueError(f"count mismatch: {path}")
        for test in tests:
            key = (test.attrib["classname"], test.attrib["name"])
            if key in result:
                raise ValueError(f"duplicate: {key}")
            result[key] = {
                event.tag: event.attrib.get("type", "")
                for event in list(test) if event.tag in {"failure", "error", "skipped"}
            }
        for tag, count_name in (("failure", "failures"), ("error", "errors"), ("skipped", "skipped")):
            if len(root.findall(f"testcase/{tag}")) != int(root.attrib.get(count_name, "0")):
                raise ValueError(f"{tag} count mismatch: {path}")
    return result


def require(condition, message):
    if not condition:
        raise ValueError(message)


def inventory(root, previous, r02, output):
    domain = cases(root / "domain")
    old_domain = cases(r02 / "junit" / "modified")
    intelligence = cases(root / "intelligence")
    old_intelligence = cases(previous / "junit" / "baseline-intelligence")
    focused = cases(previous / "junit" / "red-intelligence")
    new = {key for key in intelligence if key[0].endswith(".Rv02ReceiptBoundaryTest")}
    require(len(domain) == 113 and domain.keys() == old_domain.keys(), "Domain identity mismatch")
    require(len(old_intelligence) == 124 and old_intelligence.keys() <= intelligence.keys(), "Intelligence identity mismatch")
    require(len(focused) == 7 and focused.keys() <= intelligence.keys(), "focused identity mismatch")
    require(len([key for key, events in focused.items() if events]) == 4, "expected four original failures")
    require(intelligence.keys() == old_intelligence.keys() | focused.keys() | new and new, "unexpected result identities")
    require(not any(domain.values()) and not any(intelligence.values()), "nonpassing result")
    long_run = [key for key in old_intelligence if key[1] == "longRunKeepsInvariants()"]
    require(len(long_run) == 1, "long-run identity missing")
    groups = {"DOMAIN": domain.keys(), "LEGACY": old_intelligence.keys(), "FOCUSED": focused.keys(), "R03": new}
    output.write_text("\n".join(
        f"{group}\t{klass}\t{method}" for group, ids in groups.items() for klass, method in sorted(ids)
    ) + "\n", encoding="utf-8")
    print(f"DOMAIN 113 PASS / INTELLIGENCE {len(intelligence)} PASS / 124 legacy / 7 focused / {len(new)} R03")
    print("4 historical failures now PASS / longRunKeepsInvariants PASS / FAIL=0 ERROR=0 SKIP=0")


if __name__ == "__main__":
    inventory(*(Path(value) for value in sys.argv[1:]))
