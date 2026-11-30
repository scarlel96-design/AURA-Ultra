"""Check the preserved fixture logs; do not rerun the fixture."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import zipfile

from capture import digest, save
from fixture import CASES


FILE_NAMES = {
    "module-tamper": {"target-1.module"},
    "module-absent-missing-pom-pin": {"target-1.pom"},
    "marker-removed-pom-tamper": {"target-1.pom"},
    "parent-missing-pin": {"parent-1.pom"},
    "bom-missing-pin": {"bom-1.pom"},
    "redirect-with-parent-bom": {"parent-1.pom", "bom-1.pom"},
}
KEYS = [
    ("junit-tag/published-keys.asc", "fcb938a928b643fb76985f9ce3634d9dad170dfe6c1b276e920844822538d5f7",
     "FF6E2C001948C5F2F38B0CC385911F425EC61B51", ("org.junit.platform:",)),
    ("groovy-current-project/published-keys.asc", "58c697eb441e32288b80b9ff4c175b07b6bd4879363e8b5499a75dbdf89662a8",
     "34441E504A937F43EB0DAEF96A65176A0FB1CD0B", ("org.apache.groovy:",)),
]


def archive(path, size, sha):
    if path.stat().st_size != size or digest(path.read_bytes()) != sha:
        raise ValueError("Archive size or digest differs")
    z = zipfile.ZipFile(path)
    names = z.namelist()
    if len(names) != len(set(names)) or z.testzip() or any(
            Path(name).is_absolute() or ".." in Path(name).parts or "\\" in name for name in names):
        z.close()
        raise ValueError("Archive paths or CRC rejected")
    return z


def verify_fixture(rows, bundle):
    if set(rows) != set(CASES):
        raise ValueError("Incomplete fixture")
    final = {}
    for name, row in rows.items():
        raw = bundle.read(f"redirect-fixture/{name}/gradle.log")
        if digest(raw) != row["log_sha256"] or "--dependency-verification=strict" not in row["argv"]:
            raise ValueError("Fixture log or mode differs")
        text = raw.decode()
        graph = [line for line in text.splitlines() if line.startswith("R11_COMPONENT ")]
        if graph != row["graph"]:
            raise ValueError("Fixture graph receipt differs")
        if name in FILE_NAMES:
            file_pattern = r"\b(?:target|parent|bom)-1\.(?:pom|module)\b"
            failures = {" ".join(line.split()) for line in text.splitlines()
                        if re.search(file_pattern, line) and re.search(
                            r"artifact|checksum|expected|missing|repository|audit\.r11:", line, re.I)}
            actual = {value for line in failures for value in re.findall(file_pattern, line)}
            matches = (bool(actual) and actual <= FILE_NAMES[name] if name == "redirect-with-parent-bom"
                       else actual == FILE_NAMES[name])
            ok = row["exit"] == 1 and "Dependency verification failed" in text and matches
        else:
            failures = set()
            wanted = ("audit.r11:module-child:1" if name in {"redirect", "retained-marker-pom-altered"} else
                      "audit.r11:managed:7" if name == "parent-bom-positive" else "audit.r11:pom-child:1")
            actual = {l.split()[1] for l in graph if l.split()[1].startswith("audit.r11:")}
            ok = row["exit"] == 0 and actual == {"audit.r11:target:1", wanted}
        final[name] = {**row, "original_summary_assertion": row["assertion"], "assertion": ok,
                       "strict_failure_lines": sorted(failures), "selected_or_rejected": sorted(actual)}
    return final


def project_signatures(rows, experiment, signatures, output):
    raw_out = output / "publisher-status"
    raw_out.mkdir()
    with TemporaryDirectory(prefix="r11-publisher-") as tmp:
        home = Path(tmp)
        gpg = ["gpg", "--no-options", "--batch", "--homedir", tmp, "--no-auto-key-retrieve"]
        keys = {}
        for filename, sha, fp, groups in KEYS:
            raw = signatures.read(filename)
            if digest(raw) != sha:
                raise ValueError("Archived publisher keys differ")
            key = home / (fp + ".asc")
            key.write_bytes(raw)
            subprocess.run(gpg + ["--import", str(key)], check=True, capture_output=True, timeout=20)
            for group in groups:
                keys[group] = fp
        for row in rows:
            coordinate = row["coordinate"]
            fp = next((v for k, v in keys.items() if coordinate.startswith(k)), None)
            if not fp:
                continue
            for k in ("pom", "module"):
                body, sig = row[k], row[k + "_signature"]
                if "sha256" not in body or "sha256" not in sig:
                    continue
                prefix = "official-bytes/" + coordinate.replace(":", "/") + "/"
                body_path, sig_path = home / body["path"], home / sig["path"]
                body_path.write_bytes(experiment.read(prefix + body["path"]))
                sig_path.write_bytes(experiment.read(prefix + sig["path"]))
                proc = subprocess.run(gpg + ["--status-fd", "1", "--verify", str(sig_path), str(body_path)],
                                      capture_output=True, text=True, timeout=20)
                status = proc.stdout.splitlines()
                output_name = coordinate.replace(":", "_") + "." + k + ".log"
                (raw_out / output_name).write_text(proc.stdout, encoding="utf-8")
                codes = {x.split()[1] for x in status if x.startswith("[GNUPG:] ")}
                valid = [x.split() for x in status if x.startswith("[GNUPG:] VALIDSIG ")]
                reject = {"BADSIG", "REVKEYSIG", "EXPSIG", "EXPKEYSIG", "KEYREVOKED", "SIGEXPIRED", "ERRSIG"}
                matched = (proc.returncode == 0 and not codes & reject and len(valid) == 1 and
                           len(valid[0]) == 12 and valid[0][2] == valid[0][-1] == fp and valid[0][9] in {"8", "9", "10"})
                sig["archive_project_key_check"] = {"expected_fingerprint": fp, "exit": proc.returncode,
                    "matching_validsig": matched, "keyexpired_diagnostic": "KEYEXPIRED" in codes,
                    "raw_status": output_name, "review": "UNAPPROVED_FOR_THIS_FILE"}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("fixture", type=Path)
    p.add_argument("signatures", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    a.out.mkdir(exist_ok=True)
    with archive(a.fixture, 867195, "b49ea22c0e47130d1683fe659590683f4271a509e4ac7c958973c1bec0717cce") as z, \
         archive(a.signatures, 50751, "b7e96dc71e41c4960501f7433b0c3f4515713a667cfb4d4bf234faecc7a9df22") as sigs:
        values = verify_fixture(json.loads(z.read("redirect-fixture.json")), z)
        rows = json.loads(z.read("metadata-ledger.json"))
        for row in rows:
            for k in ("pom", "module", "pom_signature", "module_signature"):
                evidence = row[k]
                if "sha256" in evidence:
                    raw = z.read("official-bytes/" + row["coordinate"].replace(":", "/") + "/" + evidence["path"])
                    if digest(raw) != evidence["sha256"] or len(raw) != evidence["bytes"]:
                        raise ValueError("Original metadata intake receipt differs: " + row["coordinate"])
        save(a.out / "redirect-fixture.json", values)
        save(a.out / "metadata-ledger.json", rows)
        print("GPT12_R11_ARCHIVE_FIXTURE " + json.dumps({k: {
                "exit": v["exit"], "original_summary_assertion": v["original_summary_assertion"],
                "assertion": v["assertion"], "selected_or_rejected": v["selected_or_rejected"],
                "failure_lines": v["strict_failure_lines"], "log_sha256": v["log_sha256"]
              } for k, v in values.items()}, sort_keys=True), flush=True)
        # Verification with republished project keys does not enroll them in Gradle.
        project_signatures(rows, z, sigs, a.out)
        save(a.out / "metadata-ledger.json", rows)
        for row in rows:
            print("GPT12_R11_ROW " + json.dumps(row, sort_keys=True), flush=True)
    if not all(v["assertion"] for v in values.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
