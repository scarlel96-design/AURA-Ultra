"""Add only the two approved hashes to the exact disposable R07 XML."""

import hashlib
import re
import xml.etree.ElementTree as ET
from xml.parsers import expat

APPROVAL = "ed7b5f393bca79d530d8e8cb456ba7bade641e98"
FROZEN = "11c3de04e8d215032434d3aaac2872c1870d37656f7023b67b4422c44f35968f"
NS = "https://schema.gradle.org/dependency-verification"
T = "{" + NS + "}"
APPROVED = {
    ("org.apache.groovy:groovy-bom:4.0.29", "groovy-bom-4.0.29.pom"): (
        "c24277dec93f146bcda25f5ae4391d6527e384e2132efa32184c1e852b42bca9", 27277,
        "18cefff302dd9d0db04daeda26cf6c418168611f82ae690506c7d3ad10848edf", 848,
        "34441E504A937F43EB0DAEF96A65176A0FB1CD0B",
    ),
    ("org.junit:junit-bom:5.13.3", "junit-bom-5.13.3.pom"): (
        "e3b93e9bb8871969cf11c0e8ff10f507841db1885ca10578e290846f660fd68e", 5669,
        "69c397bd033242ef85c9723e94259ccdbbde1c8b1635be2a585d4798c1b5f726", 863,
        "FF6E2C001948C5F2F38B0CC385911F425EC61B51",
    ),
}
SAFE = re.compile(r"[A-Za-z0-9_.+-]+\.pom\Z")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def index(raw):
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise ValueError("XML declarations not permitted")
    root = ET.fromstring(raw)
    if (root.tag != T + "verification-metadata"
            or root.findtext(f"{T}configuration/{T}verify-metadata") != "true"
            or root.findtext(f"{T}configuration/{T}verify-signatures") != "false"):
        raise ValueError("Frozen verification settings differ")
    entries = {}
    for c in root.findall(f"{T}components/{T}component"):
        coord = ":".join(c.attrib[k] for k in ("group", "name", "version"))
        for a in c.findall(T + "artifact"):
            key = coord, a.attrib["name"]
            if key in entries or len(a) != 1 or a[0].tag != T + "sha256" or len(a[0]):
                raise ValueError("Duplicate or unexpected checksum record")
            sha = a[0].attrib["value"]
            if not re.fullmatch(r"[a-f0-9]{64}", sha):
                raise ValueError("Invalid SHA-256 value")
            entries[key] = sha
    return entries


def insert_exact(raw, expected, additions):
    if index(raw) != expected or expected.keys() & additions.keys() or not additions:
        raise ValueError("Unexpected original input or overlap")
    by_coordinate = {}
    for (coord, filename), checksum in additions.items():
        if not SAFE.fullmatch(filename) or not re.fullmatch(r"[a-f0-9]{64}", checksum):
            raise ValueError("Unsafe literal artifact or digest")
        by_coordinate.setdefault(coord, []).append((filename, checksum))
    parser = expat.ParserCreate(namespace_separator="|")
    stack, edits, placed = [], [], set()
    path = [NS + "|verification-metadata", NS + "|components", NS + "|component"]

    def enter(name, attrs):
        key = ":".join(attrs[k] for k in ("group", "name", "version")) if name == path[-1] else None
        stack.append((name, key))

    def leave(_name):
        names, coord = [n for n, _ in stack], stack[-1][1]
        stack.pop()
        if names != path or coord not in by_coordinate:
            return
        if coord in placed:
            raise ValueError("Ambiguous approved component")
        placed.add(coord)
        at = parser.CurrentByteIndex
        if not raw.startswith(b"</component>", at):
            raise ValueError("Unexpected preserved XML tag boundary")
        append = b"".join(
            (f'<artifact name="{file}"><sha256 value="{sha}" origin="R10 isolated approval {APPROVAL}"/>'
             f'</artifact>').encode("ascii")
            for file, sha in sorted(by_coordinate[coord])
        )
        edits.append((at, append))

    parser.StartElementHandler, parser.EndElementHandler = enter, leave
    parser.Parse(raw, True)
    if placed != set(by_coordinate):
        raise ValueError("Approved component lacking existing anchor")
    updated = raw
    for at, insertion in sorted(edits, reverse=True):
        updated = updated[:at] + insertion + updated[at:]
    if index(updated) != expected | additions:
        raise ValueError("Preserved checksum map does not match")
    return updated


def approved_xml(raw):
    if digest(raw) != FROZEN:
        raise ValueError("Frozen R07 XML digest differs")
    old = index(raw)
    if len(old) != 357:
        raise ValueError("Frozen R07 XML count differs")
    delta = {identity: values[0] for identity, values in APPROVED.items()}
    updated = insert_exact(raw, old, delta)
    if len(index(updated)) != 359:
        raise ValueError("Expected exactly 359 checksum identities")
    return updated
