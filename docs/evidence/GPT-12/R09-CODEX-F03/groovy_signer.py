"""Produce fingerprint-scoped evidence for one archived POM without granting trust."""

import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

POM = "groovy-bom-4.0.29.pom"
POM_SHA = "c24277dec93f146bcda25f5ae4391d6527e384e2132efa32184c1e852b42bca9"
SIG_SHA = "18cefff302dd9d0db04daeda26cf6c418168611f82ae690506c7d3ad10848edf"
ARCHIVE = "99400e469daeef70154be2814ca6501a9cc58073e259c7acc63e44f85a9796bb"
PRIMARY = "34441E504A937F43EB0DAEF96A65176A0FB1CD0B"
SUBKEYS = ("297A57B020EF30EBB6DC93EFCA890A5FA09CFD80", "5697E2DF257752D9ED0CD127EA8543C570FAF804")
SUBKEY_EXPIRY = 1729498131
SOURCES = {
    "asf-project": "https://downloads.apache.org/groovy/KEYS",
    "asf-committer": "https://people.apache.org/keys/committer/paulk.asc",
}
DENIED = {"BADSIG", "ERRSIG", "EXPSIG", "EXPKEYSIG", "REVKEYSIG", "SIGEXPIRED",
          "KEYREVOKED", "NO_PUBKEY", "NO_DATA", "NODATA", "FAILURE", "ERROR"}
FPR = re.compile(r"[0-9A-F]{40}\Z")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked(data, sha, size):
    if len(data) != size or digest(data) != sha:
        raise ValueError("Pinned input bytes differ")
    return data


def checked_archive(path, sha, size):
    checked(path.read_bytes(), sha, size)
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if len(names) != len(set(names)) or z.testzip():
            raise ValueError("Archive CRC or path uniqueness mismatch")
    return zipfile.ZipFile(path)


def key_records(text):
    keys, uids = {}, []
    pending = None
    for line in text.splitlines():
        f = line.split(":")
        if f[0] in {"pub", "sub"}:
            if pending or len(f) <= 11:
                raise ValueError("Incomplete key record")
            pending = {"type": f[0], "validity": f[1], "created": int(f[5]),
                       "expires": int(f[6]) if f[6] else None, "capabilities": f[11]}
        elif f[0] == "fpr":
            if pending is None or len(f) <= 9 or not FPR.fullmatch(f[9]) or f[9] in keys:
                raise ValueError("Unbound or repeated key fingerprint")
            keys[f[9]], pending = pending, None
        elif f[0] == "uid" and len(f) > 9:
            uids.append({"status": f[1], "label": f[9]})
    if pending is not None:
        raise ValueError("Missing key fingerprint record")
    return keys, uids


def statuses(text):
    return [l.split()[1:] for l in text.splitlines() if l.startswith("[GNUPG:] ") and len(l.split()) > 1]


def diagnose(keys, uids, text, exit_code, now, expect_control=False):
    rec = statuses(text)
    codes = [r[0] for r in rec]
    valid = [r for r in rec if r[0] == "VALIDSIG"]
    warning_times = [int(r[1]) if len(r) == 2 and r[1].isdigit() else None
                     for r in rec if r[0] == "KEYEXPIRED"]
    p = keys.get(PRIMARY, {})
    passed = (exit_code == 0 and not DENIED.intersection(codes) and codes.count("GOODSIG") == 1
              and len(valid) == 1 and len(valid[0]) == 11)
    if not passed:
        raise ValueError("Signer status fails diagnostic")
    v = valid[0]
    if not (v[1] == v[10] == PRIMARY and v[8] == "10" and v[3].isdigit() and v[4].isdigit()):
        raise ValueError("Signer or signature fields differ")
    signed_at, sig_expires = int(v[3]), int(v[4])
    if not (p.get("type") == "pub" and p.get("validity") in {"-", "q", "n", "m", "f", "u"}
            and "s" in p.get("capabilities", "") and "D" not in p["capabilities"]
            and p["created"] <= signed_at <= now and (p["expires"] is None or now < p["expires"])
            and (sig_expires == 0 or now < sig_expires)
            and any(u["status"] not in {"e", "r", "i", "d"}
                    and "<paulk@apache.org>" in u["label"] for u in uids)):
        raise ValueError("Primary signing scope, validity, or ASF UID is not established")
    if expect_control:
        if set(keys) != {PRIMARY} or warning_times:
            raise ValueError("Diagnostic public-key copy must contain only the primary key and no expiry warning")
    elif (set(keys) != {PRIMARY, *SUBKEYS}
          or any(keys[s]["type"] != "sub" or keys[s]["validity"] != "e"
                 or keys[s]["expires"] != SUBKEY_EXPIRY for s in SUBKEYS)
          or sorted(warning_times) != [SUBKEY_EXPIRY, SUBKEY_EXPIRY]
          or SUBKEY_EXPIRY >= now):
        raise ValueError("Expiry warnings do not reconcile to the exact two unused subkeys")
    return {"signed_at_epoch": signed_at, "signature_expiry_epoch": sig_expires, "hash_algorithm_id": v[8],
            "signing_fingerprint": v[1], "primary_fingerprint": v[10],
            "keyexpired_epochs": warning_times, "status_codes": codes,
            "primary_revocation_observation": "NO_REVOCATION_STATUS_ON_PUBLISHED_KEY_SNAPSHOT",
            "trust_approved": False}


class RejectRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def get_key(url, path):
    client = urllib.request.build_opener(RejectRedirect())
    req = urllib.request.Request(url, headers={"Accept-Encoding": "identity", "User-Agent": "AURA-evidence/1"})
    with client.open(req, timeout=25) as response:
        if response.geturl() != url or response.status != 200:
            raise ValueError("Authoritative key response differs")
        data = response.read(2_000_001)
    if not 0 < len(data) <= 2_000_000:
        raise ValueError("Invalid authoritative key size")
    path.write_bytes(data)
    return {"source": url, "http_status": 200, "bytes": len(data), "sha256": digest(data)}


def perform(args, log, *, check=False):
    result = subprocess.run(args, capture_output=True, timeout=40, check=False)
    log.write_bytes(result.stdout + b"\n--- stderr ---\n" + result.stderr)
    print("R09_COMMAND " + json.dumps({"argv": args, "exit": result.returncode, "log": log.name}), flush=True)
    if check and result.returncode:
        raise ValueError("Command rejected: " + log.name)
    return result


def gpg_home(path):
    path.mkdir(mode=0o700)
    return ["gpg", "--no-options", "--homedir", str(path), "--batch", "--no-auto-key-retrieve"]


def verify(gpg, sig, pom, log):
    return perform(gpg + ["--status-fd", "1", "--verify", str(sig), str(pom)], log)


def listing(gpg, folder, label):
    args = gpg + ["--with-colons", "--list-options", "show-unusable-subkeys",
                  "--fingerprint", "--fingerprint", "--list-keys", PRIMARY]
    return key_records(perform(args, folder / (label + "-key-list.log"),
                               check=True).stdout.decode("utf-8"))


def main():
    out = Path(os.environ["EVIDENCE"])
    out.mkdir()
    with checked_archive(Path(os.environ["R08_TRACE_ARCHIVE"]), ARCHIVE, 884837) as z:
        pom = out / POM
        sig = out / (POM + ".asc")
        pom.write_bytes(checked(z.read("bom-direct/" + pom.name), POM_SHA, 27277))
        sig.write_bytes(checked(z.read("bom-direct/" + sig.name), SIG_SHA, 848))
    now = int(time.time())
    summary = {"observed_epoch": now, "pom_sha256": POM_SHA, "signature_sha256": SIG_SHA,
               "policy_changed": False, "trust_approved": False, "gradle_executed": False,
               "frozen_prior_hashes_changed": 0, "sources": {}}
    perform(["gpg", "--version"], out / "gpg-version.log", check=True)
    for label, url in SOURCES.items():
        folder = out / label
        folder.mkdir()
        rec = {"status": "BLOCKED"}
        summary["sources"][label] = rec
        try:
            published = folder / "key-source.asc"
            rec["receipt"] = get_key(url, published)
            with tempfile.TemporaryDirectory(prefix="r09-key-") as temp:
                root = Path(temp)
                gpg = gpg_home(root / "full")
                perform(gpg + ["--import", str(published)], folder / "import.log", check=True)
                keys, uids = listing(gpg, folder, "complete")
                rec.update(keys=keys, uids=uids)
                full = verify(gpg, sig, pom, folder / "published-key-verify.log")
                rec["published_key_diagnostic"] = diagnose(keys, uids, full.stdout.decode(), full.returncode, now)
                rec["status"] = "PUBLISHED_SCOPE_DIAGNOSTIC_CONSISTENT"
                if label != "asf-project":
                    continue
                # This diagnostic copy is never published as a verification key.
                reduced = root / "diagnostic-primary-only.gpg"
                expression = " || ".join("fpr = " + fpr for fpr in SUBKEYS)
                perform(gpg + ["--export-filter", "drop-subkey=" + expression,
                               "--output", str(reduced), "--export", PRIMARY],
                        folder / "diagnostic-export.log", check=True)
                control = gpg_home(root / "diagnostic-only")
                perform(control + ["--import", str(reduced)],
                        folder / "diagnostic-import.log", check=True)
                k, u = listing(control, folder, "diagnostic")
                verify_control = verify(control, sig, pom, folder / "diagnostic-only-verify.log")
                rec["diagnostic_without_unused_subkeys"] = diagnose(
                    k, u, verify_control.stdout.decode(), verify_control.returncode, now, expect_control=True)
                tampered = root / "inert-byte-change.pom"
                tampered.write_bytes(pom.read_bytes() + b"\n")
                reject = verify(gpg, sig, tampered, folder / "negative-byte-verify.log")
                rejected_codes = [r[0] for r in statuses(reject.stdout.decode())]
                if reject.returncode == 0 or "BADSIG" not in rejected_codes or "VALIDSIG" in rejected_codes:
                    raise ValueError("Modified POM byte control was not rejected")
                rec["modified_byte_negative"] = {"exit": reject.returncode, "codes": rejected_codes}
        except (OSError, ValueError, subprocess.SubprocessError) as err:
            rec["error"] = str(err)
    ready = (all(r["status"] == "PUBLISHED_SCOPE_DIAGNOSTIC_CONSISTENT" and "error" not in r
                 for r in summary["sources"].values())
             and "diagnostic_without_unused_subkeys" in summary["sources"]["asf-project"]
             and "modified_byte_negative" in summary["sources"]["asf-project"])
    summary["evidence_status"] = "READY_FOR_FINGERPRINT_REVIEW" if ready else "PARTIAL_OR_BLOCKED"
    (out / "groovy-signer-receipt.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print("GPT12_R09_GROOVY " + json.dumps(summary, sort_keys=True), flush=True)
    if not ready:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
