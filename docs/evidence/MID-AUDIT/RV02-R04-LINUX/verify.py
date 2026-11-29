"""Verify pinned source bytes and exact passing JUnit identities."""
import hashlib
import json
import sys
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
def require(ok, message):
    if not ok:
        raise ValueError(message)

def materialize(root, intel, domain):
    expected = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    require(not root.exists(), "scratch already exists")
    root.mkdir()
    for entry in expected:
        name = entry["path"]
        repo = domain if name.startswith("modules/domain/") else intel
        actual = subprocess.check_output(["git", "-C", str(repo), "ls-tree", "HEAD", "--", name], text=True).strip()
        require(actual == entry["mode"] + " blob " + entry["blob"] + "\t" + name, "tree mismatch " + name)
        raw = subprocess.check_output(["git", "-C", str(repo), "cat-file", "blob", entry["blob"]])
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        path.chmod(0o755 if entry["mode"] == "100755" else 0o644)
    sources(root)

def sources(root):
    expected = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    require(len(expected) == 67 and len(actual) == 67, "source count")
    require(actual == {x["path"] for x in expected}, "source paths")
    for entry in expected:
        path = root / entry["path"]
        raw = path.read_bytes()
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        require(blob == entry["blob"], "blob mismatch " + entry["path"])
        digest = hashlib.sha256(raw).hexdigest()
        if digest != entry["sha256"]:
            # The only explicitly CRLF checkout path in this manifest.
            require(entry["path"] == "gradlew.bat" and b"\r" not in raw and
                    hashlib.sha256(raw.replace(b"\n", b"\r\n")).hexdigest() == entry["sha256"],
                    "byte hash mismatch " + entry["path"])
            print("CHECKOUT_EOL gradlew.bat: exact LF blob; CRLF SHA256 matches Windows manifest")
        require(("100755" if path.stat().st_mode & 0o111 else "100644") == entry["mode"], "mode mismatch " + entry["path"])
    print("SOURCE_MANIFEST 67/67 exact blob and mode; SHA256 exact or explicit bat checkout EOL match", flush=True)

def verify(directory, expected):
    suites = {cls for cls, method in expected}
    seen = set()
    found = set()
    for path in sorted(directory.glob("*.xml")):
        root = ET.parse(path).getroot()
        name = root.get("name")
        require(root.tag == "testsuite" and name in suites and name not in seen, "unknown/duplicate suite")
        require(path.name == "TEST-" + name + ".xml", "suite filename")
        cases = root.findall("testcase")
        require(root.get("tests") == str(len(cases)), "test count")
        require(all(root.get(k) == "0" for k in ("failures", "errors", "skipped")), "nonpassing counter")
        metadata = set()
        for child in root:
            if child.tag == "testcase":
                continue
            require(child.tag in {"properties", "system-out", "system-err"} and child.tag not in metadata, "unexpected metadata")
            metadata.add(child.tag)
            if child.tag == "properties":
                require(all(p.tag == "property" and not len(p) for p in child), "invalid properties")
            else:
                require(not len(child), "nested log")
        for case in cases:
            key = (case.get("classname"), case.get("name"))
            require(key[0] == name and key in expected and key not in found and not len(case), "invalid/nonpassing testcase " + str(key))
            found.add(key)
        seen.add(name)
    require(found == expected and seen == suites, "missing required identities")
    return len(found)

def junit(root):
    rows = [line.split("\t") for line in (HERE / "expected.tsv").read_text(encoding="utf-8").splitlines()]
    require(len(rows) == 277 and all(len(r) == 3 for r in rows), "invalid inventory")
    require({r[0] for r in rows} == {"DOMAIN", "INTELLIGENCE_R03", "INTELLIGENCE_R04"}, "inventory labels")
    domain = {(r[1], r[2]) for r in rows if r[0] == "DOMAIN"}
    intelligence = {(r[1], r[2]) for r in rows if r[0].startswith("INTELLIGENCE_")}
    require(len(domain) == 113 and len(intelligence) == 164, "inventory size")
    print("DOMAIN_RESULT", verify(root / "modules/domain/build/test-results/test", domain), "PASS / 0 FAIL / 0 ERROR / 0 SKIP", flush=True)
    print("INTELLIGENCE_RESULT", verify(root / "modules/intelligence/build/test-results/test", intelligence), "PASS / 0 FAIL / 0 ERROR / 0 SKIP", flush=True)
    suite = root / "modules/intelligence/build/test-results/test/TEST-io.github.scarlel96.aura.intelligence.Rv04FaultOrderTest.xml"
    out = ET.parse(suite).getroot().findtext("system-out", "")
    for line in (
        "CONTROL PASS immediate fault, pre-fault rejection, post-fault publication",
        "ACTUAL late-context fault=REJECTED/STALE_FAULT withdrawal=null current=7.0 sibling=9.0 generation=1",
        "ACTUAL event-fence pre=REJECTED/FAULT_FENCE post=ACCEPTED/null generation=1",
    ):
        require(line in out, "missing probe output")
        print(line)
    print("COMPOSITE_RESULT 277 PASS / 0 FAIL / 0 ERROR / 0 SKIP")

if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "materialize":
        materialize(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
    else:
        require(len(sys.argv) == 3 and sys.argv[1] in ("sources", "junit"), "usage: verify.py materialize ROOT INTEL DOMAIN | sources|junit ROOT")
        (sources if sys.argv[1] == "sources" else junit)(Path(sys.argv[2]))
