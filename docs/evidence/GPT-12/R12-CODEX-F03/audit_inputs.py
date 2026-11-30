"""Reconcile exact archived metadata and build outputs without running Gradle."""

from collections import Counter
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import os
import subprocess
import tempfile
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener
import xml.etree.ElementTree as ET
import zipfile


ARCHIVES = {
    "candidate.zip": ("704297e765687bb041b0954f76a586be0130ad10ca2debfb290f69e0fe2410c8", 143),
    "codex.zip": ("b49ea22c0e47130d1683fe659590683f4271a509e4ac7c958973c1bec0717cce", 305),
    "gpt-intake.zip": ("806f8c314857edcbb23c0935c479b13f4386900bd06506bc4fdf36be43e96697", 118),
    "r08-signatures.zip": ("b7e96dc71e41c4960501f7433b0c3f4515713a667cfb4d4bf234faecc7a9df22", 19),
    "root-link.zip": ("2eac53d14255f88b67b76be95619073213b1b138134485d4798c1e2fe638446b", 5),
}
XML_PIN = "2a4961934ebb93fa9060fb11f438f5a62681a0c08b393f3e728aaa3c7f8bde06"
LEAD = "d4f4622de2c2c76d38bc5a9ee5dc64e6f1d89370"
KEY_URLS = {
    "google": "https://dl.google.com/linux/linux_signing_key.pub",
    "kotlin": "https://keys.openpgp.org/vks/v1/by-fingerprint/6F538074CCEBF35F28AF9B066A0975F8B1127B83",
    "guava": "https://keys.openpgp.org/vks/v1/by-fingerprint/BDB5FA4FE719D787FB3D3197F6D4A1D411E9D1AE",
    "jspecify": "https://keys.openpgp.org/vks/v1/by-fingerprint/41CD49B4EF5876F9E9F691DABAC30622339994C4",
    "coroutines": "https://keyserver.ubuntu.com/pks/lookup?op=get&search=0x3D5839A2262CBBFB",
}
PINNED_R08 = {
    "junit": ("junit-tag/published-keys.asc", "fcb938a928b643fb76985f9ce3634d9dad170dfe6c1b276e920844822538d5f7"),
}
SIGNER = {
    "google": "0E225917414670F4442C250DFD533C07C264648F",
    "kotlin": "6F538074CCEBF35F28AF9B066A0975F8B1127B83",
    "guava": "BDB5FA4FE719D787FB3D3197F6D4A1D411E9D1AE",
    "jspecify": "41CD49B4EF5876F9E9F691DABAC30622339994C4",
    "coroutines": "3D5839A2262CBBFB",
    "junit": "FF6E2C001948C5F2F38B0CC385911F425EC61B51",
}
PUBLISHER_EVIDENCE = {
    "google": ("https://www.google.com/linuxrepositories/", "GOOGLE_OFFICIAL_LINUX_KEY; MAVEN_SCOPE_REVIEW_REQUIRED"),
    "kotlin": ("https://kotlinlang.org/docs/security.html", "PUBLISHED_FINGERPRINT_DIFFERS; ANDROIDX_CONSUMER_CORROBORATION_ONLY"),
    "guava": ("https://android.googlesource.com/platform/frameworks/support/+/e40b1c92b7caf8f4a090cc5ce3a29c273beb4bb4/gradle/verification-metadata.xml", "PINNED_ANDROIDX_CONSUMER_CORROBORATION"),
    "jspecify": ("https://github.com/jspecify/jspecify/releases", "PROJECT_PUBLICATION_OF_SHORT_ID; FULL_RELEASE_KEY_SCOPE_UNCONFIRMED"),
    "coroutines": ("https://github.com/Kotlin/kotlinx.coroutines", "PROJECT_SOURCE_ONLY; KEYSERVER_IS_DISCOVERY"),
    "junit": ("https://raw.githubusercontent.com/junit-team/junit-framework/9e8abddfcf3f0eb960658fca6f5b27b4d148ebe6/KEYS", "JUNIT_RELEASE_KEY; OPENTEST4J_SCOPE_UNCONFIRMED"),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def unique(pairs):
    d = {}
    for key, value in pairs:
        if key in d:
            raise ValueError("Duplicate JSON key: " + key)
        d[key] = value
    return d


def load(raw):
    return json.loads(raw, object_pairs_hook=unique)


def safe_member(name):
    p = PurePosixPath(name)
    return (not p.is_absolute() and not {"..", "."} & set(name.split("/")) and "\\" not in name
            and ":" not in name and not any(ord(x) < 32 for x in name))


def archive(path):
    pin, count = ARCHIVES[path.name]
    body = path.read_bytes()
    if sha(body) != pin:
        raise ValueError("Original archive differs: " + path.name)
    z = zipfile.ZipFile(io.BytesIO(body))
    names = z.namelist()
    if len(names) != count or len(set(names)) != count or not all(map(safe_member, names)) or z.testzip():
        z.close()
        raise ValueError("Invalid archive members: " + path.name)
    return z


def xml_pins(raw):
    if sha(raw) != XML_PIN:
        raise ValueError("Verification XML differs")
    n = {"v": "https://schema.gradle.org/dependency-verification"}
    tree = ET.fromstring(raw)
    if tree.findtext("v:configuration/v:verify-metadata", namespaces=n) != "true":
        raise ValueError("Metadata verification differs")
    pins = {}
    for c in tree.findall("v:components/v:component", n):
        key = ":".join(c.attrib[k] for k in ("group", "name", "version"))
        for f in c.findall("v:artifact", n):
            node, = f.findall("v:sha256", n)
            ident = key, f.attrib["name"]
            if ident in pins:
                raise ValueError("Duplicate pin")
            pins[ident] = node.attrib["value"]
    if len(pins) != 359:
        raise ValueError("Expected exact 359 identities")
    return pins


def label_match(raw, label):
    digest = hashlib.sha1(raw).hexdigest()  # Cache path shape, not the trust digest.
    return label in {digest, digest.lstrip("0") or "0"}


def checked_record(body, expected):
    if expected["sha256"] != sha(body) or expected["bytes"] != len(body):
        raise ValueError("File bytes differ from receipt")
    return {"bytes": len(body), "sha256": sha(body)}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def key_from_url(url):
    request = Request(url, headers={"User-Agent": "AURA-R12-signature-review/1", "Accept-Encoding": "identity"})
    try:
        with build_opener(NoRedirect()).open(request, timeout=12) as response:
            data = response.read(262145)
            if len(data) > 262144 or b"-----BEGIN PGP PUBLIC KEY BLOCK-----" not in data:
                return None, {"url": url, "http_status": response.status, "result": "NO_VALID_ARMOR"}
            return data, {"url": url, "http_status": response.status, "sha256": sha(data), "bytes": len(data)}
    except HTTPError as error:
        return None, {"url": url, "http_status": error.code}
    except (OSError, ValueError) as error:
        return None, {"url": url, "error": type(error).__name__}


def family(coordinate):
    for prefix, group in [("com.android.", "google"), ("com.google.guava:", "guava"),
                          ("org.jetbrains.kotlin:", "kotlin"), ("org.jetbrains.kotlinx:", "coroutines"),
                          ("org.jspecify:", "jspecify"), ("org.opentest4j:", "junit")]:
        if coordinate.startswith(prefix):
            return group
    raise ValueError("Unexpected pending signer family")


def verify_signature(home, group, raw, detached):
    gpg = ["gpg", "--no-options", "--batch", "--no-auto-key-retrieve", "--homedir", str(home)]
    body, sig = home / "file", home / "signature"
    body.write_bytes(raw)
    sig.write_bytes(detached)
    proc = subprocess.run([*gpg, "--status-fd", "1", "--verify", str(sig), str(body)],
                          text=True, capture_output=True, timeout=20)
    status = [x.split() for x in proc.stdout.splitlines() if x.startswith("[GNUPG:] ")]
    codes = [x[1] for x in status]
    valid = [x for x in status if x[1] == "VALIDSIG"]
    signer = valid[0][2] if len(valid) == 1 else None
    primary = valid[0][-1] if len(valid) == 1 else None
    alg = valid[0][9] if len(valid) == 1 else None
    denied = {"KEYREVOKED", "REVKEYSIG", "EXPKEYSIG", "EXPSIG", "SIGEXPIRED", "BADSIG", "ERRSIG"}
    token = SIGNER[group]
    matched = (proc.returncode == 0 and signer is not None and signer.endswith(token)
               and alg in {"8", "9", "10"} and not set(codes) & denied)
    if group == "google":
        matched = matched and primary == "EB4C1BFD4F042F6DDDCCEC917721F63BD38B4796"
    return {"exit": proc.returncode, "codes": codes, "signer": signer, "primary": primary,
            "digest_algorithm": alg, "matched_crypto": matched,
            "revocation": "STATUS_AS_OF_RETRIEVED_KEY_ONLY",
            "key_expiry_diagnostic": "KEYEXPIRED" in codes}, proc.stdout


def gpg_setup(output, bundle, home, group):
    if group in PINNED_R08:
        member, pin = PINNED_R08[group]
        data = bundle.read(member)
        if sha(data) != pin:
            raise ValueError("Publisher key archive mismatch")
        info = {"archive_member": member, "sha256": pin, "bytes": len(data)}
    else:
        data, info = key_from_url(KEY_URLS[group])
    if data:
        key = output / (group + ".asc")
        key.write_bytes(data)
        proc = subprocess.run(["gpg", "--no-options", "--batch", "--homedir", str(home), "--import", str(key)],
                             capture_output=True, timeout=20)
        info["import_exit"] = proc.returncode
        if proc.returncode != 0:
            info["status"] = "KEY_IMPORTED_FAILED"
    return info


def artifact_inventory(candidate, rec):
    locks = {}
    for name in candidate.namelist():
        if name.startswith("pre-gate/locks/"):
            path = name.removeprefix("pre-gate/locks/")
            body = candidate.read(name)
            locks[path] = {"bytes": len(body), "sha256": sha(body)}
            if b"org.jetbrains.kotlinx:kotlinx-coroutines-core:1.8.0=" in body:
                raise ValueError("Unexpected 1.8.0 root in archived lock")
    apks = {}
    for path, spec in rec["apks"].items():
        body = candidate.read("pre-gate/apks/" + path)
        apks[path] = checked_record(body, spec)
        with zipfile.ZipFile(io.BytesIO(body)) as apk:
            names = apk.namelist()
            if len(set(names)) != len(names) or not all(map(safe_member, names)) or apk.testzip():
                raise ValueError("APK archive content invalid")
    if len(locks) != 4 or len(apks) != 8:
        raise ValueError("Unexpected lock or APK count")
    return {"locks": locks, "apks": apks}


def main(inputs, output):
    approval = load(Path(__file__).with_name("scoped-approval.json").read_bytes())
    if approval["authority"] != LEAD or len(approval["approved"]) != 8:
        raise ValueError("Missing lead acceptance")
    accepted = {(r["coordinate"], r["file"]): r for r in approval["approved"]}
    raw_out = output / "publisher"
    raw_out.mkdir()
    with archive(inputs / "candidate.zip") as candidate, archive(inputs / "codex.zip") as codex, \
         archive(inputs / "gpt-intake.zip") as intake, archive(inputs / "r08-signatures.zip") as keys, \
         archive(inputs / "root-link.zip") as root_link, tempfile.TemporaryDirectory(prefix="r12-gpg-") as temp:
        rec = load(candidate.read("pre-gate/capture-receipt.json"))
        pins = xml_pins(candidate.read("pre-gate/verification-metadata.xml"))
        cache = {x["coordinate"]: x for x in rec["metadata_cache"]}
        source = {x["coordinate"]: x for x in load(intake.read("intake.json"))["rows"]}
        base = load(codex.read("metadata-ledger.json"))
        if len(base) != 30 or len(cache) != 30 or len(source) != 30 or len(accepted) != 8:
            raise ValueError("Archive identities differ")
        entries, key_record, seen, cache_paths = [], {}, set(), set()
        for row in base:
            coordinate = row["coordinate"]
            item = {"coordinate": coordinate, "metadata_role": "OBSERVED_PAIRED_READ; FINAL_SOURCE_UNPROVEN",
                    "license": row["pom"].get("licenses_declared", []), "parent": row["pom"].get("parent", []),
                    "bom_imports": row["pom"].get("bom_imports", []), "files": {}}
            prefix = "official-bytes/" + coordinate.replace(":", "/") + "/"
            for kind in ("pom", "module"):
                desc, sig = row[kind], row[kind + "_signature"]
                name = desc["path"]
                raw = codex.read(prefix + name)
                claim = source[coordinate][kind]
                if claim["url"] != desc["url"] or raw != intake.read(coordinate.replace(":", "__") + "/" + name):
                    raise ValueError("Official downloads differ")
                checked_record(raw, desc)
                checked_record(raw, claim)
                copy, = cache[coordinate][kind]["copies"]
                label = copy["cache_sha1_directory"]
                path = "pre-gate/cache/" + coordinate.replace(":", "__") + "/" + label + "/" + name
                used = candidate.read(path)
                cache_paths.add(path)
                if not label_match(used, label) or raw != used:
                    raise ValueError("Historical cache byte mismatch")
                checked_record(used, copy)
                pin = pins.get((coordinate, name))
                if pin != (sha(raw) if kind == "module" else None):
                    raise ValueError("359 verification membership differs")
                details = {"url": desc["url"], "file": name, **checked_record(raw, desc),
                           "frozen_pin": pin, "historical_cache_exacts": 1,
                           "signature": sig, "decision": "PENDING_LEAD"}
                if (coordinate, name) in accepted:
                    exact = accepted[coordinate, name]
                    detachable = codex.read(prefix + sig["path"])
                    if exact["sha256"] != sha(raw) or exact["signature_sha256"] != sha(detachable):
                        raise ValueError("Scoped previously accepted bytes differ")
                    seen.add((coordinate, name))
                    details["decision"] = "SCOPED_R11_ACCEPTANCE"
                elif "path" in sig:
                    group = family(coordinate)
                    home = Path(temp) / group
                    if group not in key_record:
                        home.mkdir(mode=0o700)
                        key_record[group] = gpg_setup(raw_out, keys, home, group)
                    detached = codex.read(prefix + sig["path"])
                    checked_record(detached, sig)
                    proof, stdout = verify_signature(home, group, raw, detached)
                    log_name = coordinate.replace(":", "__") + "." + kind + ".gpg.log"
                    (raw_out / log_name).write_text(stdout, encoding="utf-8")
                    details["verification"] = {**proof, "log": log_name}
                    details["publisher_evidence"] = list(PUBLISHER_EVIDENCE[group])
                else:
                    details["publisher_evidence"] = ["https://developer.android.com/tools/jetifier",
                                                      "EXACT_SIGNATURE_URL_404; NO_UNSIGNED_EXCEPTION"]
                item["files"][kind] = details
            entries.append(item)
        if seen != set(accepted) or len(cache_paths) != 60 or cache_paths != {
                n for n in candidate.namelist() if n.startswith("pre-gate/cache/")}:
            raise ValueError("Unexpected cache copy or acceptance count")
        root_member, = [n for n in root_link.namelist() if n.endswith("/kotlinx-coroutines-core-1.8.0.module")]
        root_data = root_link.read(root_member)
        root_sha = "144eecd5365de3e30d7b46226c058051e39955b5c189e31fa4c7cffb99d620ba"
        if sha(root_data) != root_sha or any(k[0] == "org.jetbrains.kotlinx:kotlinx-coroutines-core:1.8.0" for k in pins):
            raise ValueError("Unexpected archived root state")
        outputs = artifact_inventory(candidate, rec)
        dump(output / "candidate-artifacts.json", outputs)
        dump(output / "publisher-keys.json", key_record)
        dump(output / "trust-ledger.json", {"approval": LEAD, "xml_sha256": XML_PIN,
            "root_1_8": {"sha256": root_sha, "observed": False,
                         "status": "LINK_TARGET_NOT_OBSERVED_IN_TWO_PINNED_RUNS; NEW USE BLOCKS"},
            "entries": entries, "unresolved": {"release_NOTICE": "OPEN", "release_SBOM": "OPEN",
                                                "full_359_provenance": "OPEN"}})
        for item in entries:
            print("GPT12_R12_TRUST " + json.dumps(item, sort_keys=True), flush=True)
        print("GPT12_R12_ARCHIVES " + json.dumps({**outputs, "keys": key_record,
            "crypto_matches_pending": dict(Counter(kind for row in entries for kind, r in row["files"].items()
                if r.get("verification", {}).get("matched_crypto"))), "comparisons": 60, "new_approvals": 0},
            sort_keys=True), flush=True)


if __name__ == "__main__":
    main(Path(os.environ["R12_INPUT"]), Path(os.environ["R12_OUTPUT"]))
