"""Verify archived POM signatures using project-controlled public key sources."""

import hashlib
import json
import os
import tempfile
from pathlib import Path

from hosted_readback import checked_archive, parse_gpg
from publisher_evidence import command, fetch, signature_claim

JUNIT_FPR = "FF6E2C001948C5F2F38B0CC385911F425EC61B51"
GROOVY_FPR = "34441E504A937F43EB0DAEF96A65176A0FB1CD0B"
JUNIT_KEY_BLOB = "0433e72f3343b7863050f10b729b77c9b828ef63"
JUNIT_KEY_SHA256 = "fcb938a928b643fb76985f9ce3634d9dad170dfe6c1b276e920844822538d5f7"
TARGETS = [
    ("junit-tag", "junit-bom-5.13.3.pom", JUNIT_FPR,
     "https://raw.githubusercontent.com/junit-team/junit-framework/9e8abddfcf3f0eb960658fca6f5b27b4d148ebe6/KEYS"),
    ("groovy-current-project", "groovy-bom-4.0.29.pom", GROOVY_FPR,
     "https://downloads.apache.org/groovy/KEYS"),
    ("groovy-asf-committer", "groovy-bom-4.0.29.pom", GROOVY_FPR,
     "https://people.apache.org/keys/committer/paulk.asc"),
]


def key_blob(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


def main():
    dest = Path(os.environ["EVIDENCE"]).resolve()
    dest.mkdir()
    receipt = []
    with checked_archive(Path(os.environ["R08_ARTIFACT"])) as z:
        original = json.loads(z.read("bom-direct/publisher-evidence.json"))
        for label, filename, pin, url in TARGETS:
            root = dest / label
            root.mkdir()
            key = root / "published-keys.asc"
            key_receipt = fetch(url, key)
            row = {"case": label, "key_receipt": key_receipt, "pinned_fingerprint": pin,
                   "status": "UNREVIEWED_NO_KEY_SOURCE"}
            receipt.append(row)
            if key_receipt["result"] != "RETRIEVED":
                continue
            if label == "junit-tag" and (key_blob(key.read_bytes()) != JUNIT_KEY_BLOB
                                         or key_receipt["sha256"] != JUNIT_KEY_SHA256):
                raise ValueError("Pinned JUnit Git key blob does not match")
            pom = root / filename
            sig = root / (filename + ".asc")
            pins, = [r for r in original["items"] if r["intake"]["file"] == filename]
            for path, prior in ((pom, pins["intake"]), (sig, pins["signature"])):
                raw = z.read("bom-direct/" + path.name)
                if hashlib.sha256(raw).hexdigest() != prior["sha256"]:
                    raise ValueError("Archived proof bytes differ")
                path.write_bytes(raw)
            with tempfile.TemporaryDirectory(prefix="r08-publisher-gpg-") as home:
                gpg = ["gpg", "--homedir", home, "--batch", "--no-auto-key-retrieve"]
                imported = command(gpg + ["--import", str(key)], root, "import")
                row["key_import_exit"] = imported.returncode
                listing = command(gpg + ["--with-colons", "--fingerprint", "--list-keys", pin],
                                  root, "fingerprint")
                actual = [l.split(":")[9] for l in listing.stdout.splitlines() if l.startswith("fpr:")]
                row["fingerprint_present"] = pin in actual
                if imported.returncode or listing.returncode or pin not in actual:
                    row["status"] = "UNREVIEWED_KEY_NOT_ESTABLISHED"
                    continue
                verify = command(gpg + ["--status-fd", "1", "--verify", str(sig), str(pom)],
                                 root, "verify")
                row["verification_exit"] = verify.returncode
                row["signature_facts"] = parse_gpg(verify.stdout.encode("utf-8"))
                claim = signature_claim(verify.stdout) if verify.returncode == 0 else None
                # Project-controlled key sources establish a candidate, not a trust grant.
                matched = claim and claim["primary_fingerprint"] == pin
                row["status"] = ("VALID_PINNED_PROJECT_KEY" if matched
                                 else "UNREVIEWED_SIGNATURE_STATUS_OR_FINGERPRINT")
    result = {"checks": receipt, "trust_approved": False, "gradle_run": False}
    (dest / "signature-receipt.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("GPT12_R08_SIGNATURE_READBACK " + json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
