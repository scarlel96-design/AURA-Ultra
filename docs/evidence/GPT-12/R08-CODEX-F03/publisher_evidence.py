"""Acquire only the two missing BOM POMs. Never add verification metadata."""

import hashlib
import json
import os
import subprocess
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

CENTRAL = "https://repo.maven.apache.org/maven2/"
TARGETS = (("org.apache.groovy", "groovy-bom", "4.0.29"), ("org.junit", "junit-bom", "5.13.3"))
ASF_KEYS = "https://archive.apache.org/dist/groovy/KEYS"
NS = {"m": "http://maven.apache.org/POM/4.0.0"}
DENIED = {"BADSIG", "ERRSIG", "EXPSIG", "EXPKEYSIG", "REVKEYSIG", "KEYEXPIRED",
          "SIGEXPIRED", "NO_PUBKEY", "NODATA", "FAILURE", "KEYREVOKED"}


class RejectRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def fetch(url, dest, limit=2_000_000):
    client = urllib.request.build_opener(RejectRedirect())
    row = {"url": url, "http_status": None}
    try:
        request = urllib.request.Request(url, headers={"Accept-Encoding": "identity",
                                                       "User-Agent": "AURA-evidence/1"})
        with client.open(request, timeout=20) as response:
            row["http_status"] = response.status
            if response.geturl() != url or response.status != 200:
                raise ValueError("Unexpected repository response")
            payload = response.read(limit + 1)
            if not 0 < len(payload) <= limit:
                raise ValueError("Unexpected payload length")
        dest.write_bytes(payload)
        row.update(result="RETRIEVED", bytes=len(payload), file=dest.name,
                   sha256=hashlib.sha256(payload).hexdigest())
    except (OSError, ValueError) as exc:
        if isinstance(exc, urllib.error.HTTPError):
            row["http_status"] = exc.code
        row.update(result="UNAVAILABLE", error=str(exc))
    return row


def pom_declarations(path):
    project = ET.fromstring(path.read_bytes())
    licenses = [{"name": e.findtext("m:name", namespaces=NS), "url": e.findtext("m:url", namespaces=NS)}
                for e in project.findall("m:licenses/m:license", NS)]
    identity = [project.findtext("m:" + field, namespaces=NS) for field in ("groupId", "artifactId", "version")]
    return {"declared_identity": identity, "licenses": licenses,
            "license_scope": "POM_DECLARATIONS_ONLY"}


def command(argv, root, label):
    result = subprocess.run(argv, capture_output=True, text=True, timeout=30)
    (root / (label + ".log")).write_text(result.stdout + result.stderr, encoding="utf-8")
    return result


def signature_claim(output):
    records = [line.split() for line in output.splitlines() if line.startswith("[GNUPG:] ")]
    if any(len(r) > 1 and r[1] in DENIED for r in records):
        return None
    valid = [r for r in records if len(r) == 12 and r[1] == "VALIDSIG"]
    if len(valid) == 1 and valid[0][9] in {"8", "9", "10"}:
        return {"signing_fingerprint": valid[0][2], "primary_fingerprint": valid[0][11],
                "digest_algorithm_id": valid[0][9]}
    return None


def main():
    root = Path(os.environ["EVIDENCE"]) / "bom-direct"
    root.mkdir(parents=True)
    keys = fetch(ASF_KEYS, root / "apache-groovy-KEYS.txt")
    rows = []
    with tempfile.TemporaryDirectory(prefix="aura-r08-keys-") as home:
        gpg = ["gpg", "--homedir", home, "--batch", "--no-auto-key-retrieve"]
        asf_import = command(gpg + ["--import", str(root / keys["file"])], root, "asf-import").returncode if keys["result"] == "RETRIEVED" else None
        for group, name, version in TARGETS:
            filename = f"{name}-{version}.pom"
            url = CENTRAL + group.replace(".", "/") + f"/{name}/{version}/{filename}"
            pom = root / filename
            sig = root / (filename + ".asc")
            row = {"coordinate": ":".join((group, name, version)),
                   "intake": fetch(url, pom), "signature": fetch(url + ".asc", sig),
                   "gradle_route": "COMPARE_TO_TRACE", "trust": "UNREVIEWED",
                   "publisher_signature": "NOT_VALIDATED"}
            if pom.is_file():
                try:
                    row["declarations"] = pom_declarations(pom)
                    row["declared_identity_exact"] = row["declarations"]["declared_identity"] == [group, name, version]
                except ET.ParseError:
                    row["declared_identity_exact"] = False
            if sig.is_file():
                packet = command(gpg + ["--list-packets", str(sig)], root, name + "-signature-packet")
                row["packet_inspection_exit"] = packet.returncode
            if group == "org.apache.groovy" and row.get("declared_identity_exact") and sig.is_file() and asf_import == 0:
                result = command(gpg + ["--status-fd", "1", "--verify", str(sig), str(pom)],
                                 root, name + "-asf-key-verification")
                row["signature_check_exit"] = result.returncode
                claim = signature_claim(result.stdout) if result.returncode == 0 else None
                if claim:
                    row.update(publisher_signature="VALID_AGAINST_ASF_PUBLISHED_KEYS",
                               signer=claim)
            rows.append(row)
    evidence = {"asf_keys": keys, "asf_key_import_exit": asf_import, "items": rows,
                "gradle_byte_equality": "NOT_ESTABLISHED_BY_DIRECT_DOWNLOAD",
                "trust_approved": False, "notice_sbom": "NOT_VALIDATED"}
    (root / "publisher-evidence.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print("GPT12_R08_PUBLISHER " + json.dumps(evidence, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
