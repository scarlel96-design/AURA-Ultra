"""Complete availability-only pinned bodies and qualify unchanged exact misses."""

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
from urllib.error import HTTPError
from urllib.request import Request, build_opener
import zipfile

from projection import DirectOnly, REPOSITORIES, load, request, route, save, sha


CORPUS = "284c3d0cb585953b7ac0ec0bdad94a7c73ec74915ae313a9cc8c8106bbe57d00"
FAILED_PROBE = "43231935faeadca75d0e14cef1dd54fd160fa5bf48a9d16f4aea155ee8e70e00"


def zip_match(path, expected):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError("Frozen archive differs: " + path.name)
    z = zipfile.ZipFile(path)
    if len(z.namelist()) != len(set(z.namelist())) or z.testzip():
        raise ValueError("Frozen archive integrity differs")
    return z


def verified_tag(output, bundle):
    tag = load(Path(__file__).with_name("opentest4j-tag.json").read_bytes())
    if tag["tag_sha"] != "86fce43ba7149c7763d38e9118941b6c9f055ba7" or not tag["github_signature_state"]:
        raise ValueError("Unexpected upstream tag")
    with zip_match(bundle / "r08-signatures.zip", "b7e96dc71e41c4960501f7433b0c3f4515713a667cfb4d4bf234faecc7a9df22") as z:
        keys = z.read("junit-tag/published-keys.asc")
    if sha(keys) != "fcb938a928b643fb76985f9ce3634d9dad170dfe6c1b276e920844822538d5f7":
        raise ValueError("Upstream key bytes differ")
    with tempfile.TemporaryDirectory(prefix="r13-upstream-tag-") as tmp:
        home = Path(tmp)
        body, sig = home / "payload", home / "signature"
        body.write_bytes(tag["payload"].encode())
        sig.write_bytes(tag["signature"].encode())
        gpg = ["gpg", "--no-options", "--batch", "--no-auto-key-retrieve", "--homedir", tmp]
        subprocess.run([*gpg, "--import"], input=keys, check=True, capture_output=True, timeout=15)
        proc = subprocess.run([*gpg, "--status-fd", "1", "--verify", str(sig), str(body)], text=True,
                              capture_output=True, timeout=15)
        (output / "opentest4j-tag.gpg.log").write_text(proc.stdout, encoding="utf8")
    statuses = [l.split() for l in proc.stdout.splitlines() if l.startswith("[GNUPG:]")]
    valid = [l for l in statuses if l[1] == "VALIDSIG"]
    denied = {"BADSIG", "REVKEYSIG", "EXPSIG", "EXPKEYSIG", "ERRSIG"}
    fp = "FF6E2C001948C5F2F38B0CC385911F425EC61B51"
    return {"tag": tag["tag_sha"], "commit": tag["target_hash"], "exit": proc.returncode,
            "expected_project_key": fp, "status": [s[1] for s in statuses],
            "tag_valid_exact_key": bool(proc.returncode == 0 and len(valid) == 1 and not any(l[1] in denied for l in statuses)
                                        and valid[0][2] == valid[0][-1] == fp)}


def main(bundle, out):
    with zip_match(bundle / "probe1.zip", FAILED_PROBE) as z:
        s = z.read("neutral-gradle.log")
        (out / "first-neutral-gradle.log").write_bytes(s)
        a = z.read("neutral-attempt.json")
        (out / "first-neutral-attempt.json").write_bytes(a)
        print("GPT12_R13_FIRST_FAILURE " + json.dumps({"tail": s.decode().splitlines()[-60:],
              "events": load(a)["events"]}, sort_keys=True), flush=True)
    with zip_match(bundle / "initial-corpus.zip", CORPUS) as z:
        rows = load(z.read("projection.json"))
        misses = load(z.read("negative-observations-not-admitted.json"))
        good = set()
        parents = defaultdict(set)
        indexes = set()
        for row in rows:
            key = row["coordinate"] + "/" + row["file"]
            if key in indexes:
                raise ValueError("Duplicate corpus identity")
            indexes.add(key)
            for src in row["sources"]:
                if src.get("content_status") == "EXACT":
                    body = z.read(src["path"])
                    if sha(body) != row["sha256"]:
                        raise ValueError("Original corpus member drift")
                    parents[row["coordinate"]].add(src["url"].split("/")[2])
            if row["sources"] and all(x.get("content_status") == "EXACT" for x in row["sources"]):
                good.add(key)
        if len(good) != 363 or len(rows) != 389:
            raise ValueError("Unexpected corpus scope")

    def do_available(row):
        co, name, digest = row["coordinate"], row["file"], row["sha256"]
        realms = parents[co]
        record = {"coordinate": co, "file": name, "sha256": digest,
                  "historical_request": False, "status": "AVAILABILITY_UNVERIFIED"}
        if len(realms) != 1:
            return {**record, "reason": "NO_UNAMBIGUOUS_SAME_COORDINATE_ROUTE"}
        g, a, v = co.split(":")
        base, = [base for base in REPOSITORIES.values() if base.split("/")[2] in realms]
        url = base + g.replace(".", "/") + "/" + a + "/" + v + "/" + name
        path = route(url)
        if not path:
            raise ValueError("Invalid pinned availability path")
        body, ev = request(url, 160000000)
        if body and sha(body) == digest:
            dst = out / ("quarantine" + path)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(body)
            return {**record, **ev, "status": "EXACT_AVAILABILITY_ONLY", "artifact_path": "quarantine" + path}
        ev["received_sha256"] = ev.pop("sha256", None)
        return {**ev, **record}

    def do_negative(entry):
        url, kind = entry["url"], entry["operation_kind"]
        method = "HEAD" if ("Metadata" in kind or "ResourceMetaData" in kind) else "GET" if "ReadOperationDetails" in kind else None
        record = {**entry, "method": method, "classification": "REVIEW_REQUIRED"}
        if not (method and route(url)):
            return record
        try:
            with build_opener(DirectOnly()).open(Request(url, method=method, headers={
                    "User-Agent": "AURA-F03-negative-evidence/1", "Accept-Encoding": "identity"}), timeout=10) as resp:
                record["current_http"] = resp.status
        except HTTPError as err:
            record["current_http"] = err.code
        except OSError as err:
            record["error"] = type(err).__name__
        old_missing = any(x["missing"] is True or x["status"] in {404, 410} for x in entry["observations"])
        if old_missing and record.get("current_http") in {404, 410}:
            record["classification"] = "EXACT_MISS_CANDIDATE_NOT_ADMITTED"
        return record

    with ThreadPoolExecutor(max_workers=8) as pool:
        additional = list(pool.map(do_available, [r for r in rows if r["coordinate"] + "/" + r["file"] not in good]))
        negatives = list(pool.map(do_negative, misses))
    tag = verified_tag(out, bundle)
    save(out / "availability-26.json", additional)
    save(out / "reviewed-negative-candidates.json", negatives)
    save(out / "opentest4j-tag-verification.json", tag)
    extra = sum(row["status"] == "EXACT_AVAILABILITY_ONLY" for row in additional)
    result = {"actual_original_routes": len(good), "availability_only_exact": extra, "exact_union": len(good) + extra,
              "missing": [r for r in additional if r["status"] != "EXACT_AVAILABILITY_ONLY"],
              "negative_status_counts": {str(code): sum(r.get("current_http") == code for r in negatives)
                   for code in (None, 200, 301, 302, 404, 410)},
              "exact_miss_candidates": sum(r["classification"] == "EXACT_MISS_CANDIDATE_NOT_ADMITTED" for r in negatives),
              "opentest4j": tag, "product_admission": False}
    save(out / "corpus-reconciliation.json", result)
    print("GPT12_R13_SUPPLEMENT " + json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    main(Path(os.environ["R13_INPUT"]), Path(os.environ["R13_OUTPUT"]))
