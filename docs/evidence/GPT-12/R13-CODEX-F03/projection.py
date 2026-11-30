"""Build a quarantined exact-input corpus. Never promote it or run Gradle."""

import base64
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener
import zipfile


ARCHIVES = {
    "candidate.zip": ("704297e765687bb041b0954f76a586be0130ad10ca2debfb290f69e0fe2410c8", 143),
    "codex.zip": ("b49ea22c0e47130d1683fe659590683f4271a509e4ac7c958973c1bec0717cce", 305),
    "r08.zip": ("99400e469daeef70154be2814ca6501a9cc58073e259c7acc63e44f85a9796bb", 44),
    "r05.zip": ("4a55b7091ef98250a0d5cfc1fecb415e10221d81f840bbc4a582ac3ba3eb9598", 63),
}
NEW_PIN = "1ad705548de7e8b7b2081ec0feefafadae9745c1061a921dffccf865176f626d"
PRIOR_PIN = "f7de1bf5a668364aefdf759971d6ae95a87b2b630fbe3946e2cf75ade3ca290b"
ROOT_18 = "org.jetbrains.kotlinx:kotlinx-coroutines-core:1.8.0"
REPOSITORIES = {"google": "https://dl.google.com/dl/android/maven2/",
                "central": "https://repo.maven.apache.org/maven2/"}
PART = r"[A-Za-z0-9_][A-Za-z0-9_.+~-]*"
PATH = re.compile(r"/(?:google|central)(?:/" + PART + r")+")
JETIFIER_INDEX = REPOSITORIES["google"] + "com/android/tools/build/jetifier/group-index.xml"
JETIFIER_SOURCE = "https://android.googlesource.com/platform/prebuilts/tools/+/refs/tags/studio-2026.1.1/common/m2/repository/"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def save(path, data):
    path.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n", encoding="utf8")


def load(raw):
    def check(pairs):
        result = {}
        for k, v in pairs:
            if k in result:
                raise ValueError("Duplicate JSON field")
            result[k] = v
        return result
    return json.loads(raw, object_pairs_hook=check)


def open_archive(path):
    expected, count = ARCHIVES[path.name]
    raw = path.read_bytes()
    if sha(raw) != expected:
        raise ValueError("Archive hash differs: " + path.name)
    z = zipfile.ZipFile(io.BytesIO(raw))
    if len(z.namelist()) != count or len(set(z.namelist())) != count or z.testzip():
        raise ValueError("Archive CRC or inventory differs: " + path.name)
    return z


def route(url):
    for kind, base in REPOSITORIES.items():
        if url.startswith(base):
            p = "/" + kind + "/" + url.removeprefix(base)
            if PATH.fullmatch(p) and ".." not in p:
                return p
    return None


def identity(path):
    bits = path.split("/")[2:]
    if len(bits) < 4:
        return None
    return ".".join(bits[:-3]) + ":" + bits[-3] + ":" + bits[-2], bits[-1]


def rows_of_trace(raw):
    starts, stops = {}, {}
    for line in raw.splitlines():
        event = load(line)
        key = event["id"]
        target = starts if "startTime" in event else stops if "endTime" in event else None
        if target is not None:
            if key in target:
                raise ValueError("Duplicate trace operation")
            target[key] = event
    if starts.keys() != stops.keys():
        raise ValueError("Incomplete trace")
    found, untouched = defaultdict(dict), {}
    misses = {}
    for op, st in starts.items():
        if st["startTime"] > stops[op]["endTime"]:
            raise ValueError("Reverse trace operation")
        detail = st.get("details") or {}
        url = detail.get("location")
        value = stops[op].get("result") or {}
        if not isinstance(url, str) or not isinstance(value, dict):
            continue
        path = route(url)
        length = value.get("bytesRead")
        klass = st.get("detailsClassName", "")
        if path and identity(path):
            if type(length) is int and length > 0:
                found[identity(path)].setdefault(url, set()).add(length)
            elif value or stops[op].get("failure"):
                code = value.get("statusCode") or value.get("status")
                if code in (404, 410) or value.get("missing") is True or "failure" in stops[op]:
                    misses.setdefault((url, klass), []).append({"id": op, "missing": value.get("missing"), "status": code})
        elif type(length) is int and length > 0:
            safe_host = url.split("/")[2].split("@")[-1].split("?")[0] if "/" in url else "<non-http>"
            untouched[safe_host] = untouched.get(safe_host, 0) + 1
    return found, [{"url": u, "operation_kind": k, "observations": r}
                   for (u, k), r in sorted(misses.items())], untouched, len(starts)


class DirectOnly(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(url, max_bytes):
    details = {"url": url}
    try:
        req = Request(url, headers={"Accept-Encoding": "identity", "User-Agent": "AURA-F03-evidence/1"})
        with build_opener(DirectOnly()).open(req, timeout=16) as response:
            details["http_status"] = response.status
            if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                return None, {**details, "status": "Unexpected encoding"}
            raw = response.read(max_bytes + 1)
            if not raw or len(raw) > max_bytes:
                return None, {**details, "status": "Empty or oversized response"}
            return raw, {**details, "size": len(raw), "sha256": sha(raw)}
    except HTTPError as error:
        return None, {**details, "http_status": error.code}
    except (OSError, ValueError) as error:
        return None, {**details, "status": type(error).__name__}


def approval_rows(src, codex, candidates, pins):
    entries = {}
    for filename, expected, count in [("lead-approval.json", NEW_PIN, 36), ("prior-approval.json", PRIOR_PIN, 8)]:
        body = (src / filename).read_bytes()
        if sha(body) != expected:
            raise ValueError("Pin for lead manifest differs: " + filename)
        rows = load(body)["approved"]
        if len(rows) != count:
            raise ValueError("Wrong approval count")
        for row in rows:
            key = (row["coordinate"], row["file"])
            path = "official-bytes/" + key[0].replace(":", "/") + "/" + key[1]
            if (key in entries or key not in candidates or sha(codex.read(path)) != row["sha256"]
                    or sha(codex.read(path + ".asc")) != row["signature_sha256"]):
                raise ValueError("Approved exact original differs")
            meta = candidates[key][0]
            if row.get("bytes", meta["bytes"]) != meta["bytes"] or row.get("url", meta["url"]) != meta["url"]:
                raise ValueError("Approved route or length differs")
            if pins.get(key) != (row["sha256"] if key[1].endswith(".module") else None):
                raise ValueError("Approved frozen identity differs")
            entries[key] = (filename, expected)
    return entries


def main(bundle, out, r12):
    sys.path.insert(0, str(r12))
    from audit_inputs import xml_pins, label_match
    src = Path(__file__).resolve().parent
    with open_archive(bundle / "candidate.zip") as cand, open_archive(bundle / "codex.zip") as codex, \
         open_archive(bundle / "r08.zip") as old, open_archive(bundle / "r05.zip") as r05:
        xml = cand.read("pre-gate/verification-metadata.xml")
        pins = xml_pins(xml)
        original = load(cand.read("pre-gate/capture-receipt.json"))
        gaps = load(codex.read("metadata-ledger.json"))
        cached = {r["coordinate"]: r for r in original["metadata_cache"]}
        candidates = {}
        for row in gaps:
            co = row["coordinate"]
            for k in ("pom", "module"):
                meta = row[k]
                key = co, meta["path"]
                copy, = cached[co][k]["copies"]
                raw = codex.read("official-bytes/" + co.replace(":", "/") + "/" + key[1])
                label = copy["cache_sha1_directory"]
                from_cache = cand.read("pre-gate/cache/" + co.replace(":", "__") + "/" + label + "/" + key[1])
                if key in candidates or raw != from_cache or not label_match(from_cache, label) or sha(raw) != meta["sha256"]:
                    raise ValueError("Codex archived comparison failed")
                candidates[key] = meta, raw
        if len(candidates) != 60:
            raise ValueError("Metadata scope differs")
        approved = approval_rows(src, codex, candidates, pins)
        summary = load(cand.read("write-locks-trace-summary.json"))
        trace, = summary["traces"]
        raw = gzip.decompress(cand.read(trace["raw_artifact"]))
        if sha(raw) != "d88e4136baaa77cfbdde24eecf75db37810ceddd0bd67d240a7faaed93c481be":
            raise ValueError("Original trace differs")
        found, misses, other, operations = rows_of_trace(raw)
        wanted = pins | {key: r[0]["sha256"] for key, r in candidates.items() if key[1].endswith(".pom")}
        if len(wanted) != 389 or any(k[0] == ROOT_18 for k in wanted):
            raise ValueError("Wrong projection")
        if any(k[0] == ROOT_18 for k in found):
            raise ValueError("Previously unobserved root acquired")
        # Reuse exact known distribution bodies whenever an archive contains them.
        cached_by_sha = {}
        basenames = {k[1] for k in wanted}
        for name, z in [("R08", old), ("R05", r05)]:
            for n in z.namelist():
                if n.rsplit("/", 1)[-1] in basenames and z.getinfo(n).file_size <= 160000000:
                    data = z.read(n)
                    cached_by_sha[sha(data)] = (name + ":" + n, data)

        def acquire(entry):
            key, expected = entry
            seen = found.get(key, {})
            urls = sorted(seen)
            if key in candidates and candidates[key][0]["url"] not in urls:
                raise ValueError("Archived route not in original trace")
            record = {"coordinate": key[0], "file": key[1], "sha256": expected,
                      "candidate_pin": key in pins, "scope_acceptance": key in approved,
                      "routes": urls, "sources": []}
            for url in urls:
                previous = candidates.get(key)
                if previous and previous[0]["url"] == url:
                    data, note = previous[1], {"source": "CODEX_AND_GPT_ARCHIVE"}
                elif expected in cached_by_sha and len(urls) == 1:
                    note, data = cached_by_sha[expected]
                    note = {"source": note}
                else:
                    data, note = request(url, min(max(seen[url]), 160000000))
                    note["source"] = "ONE_DIRECT_REQUEST"
                note["url"] = url
                if data and sha(data) == expected and len(data) in seen[url]:
                    where = "quarantine" + route(url)
                    f = out / where
                    f.parent.mkdir(parents=True, exist_ok=True)
                    with f.open("xb") as output:
                        output.write(data)
                    note.update(path=where, content_status="EXACT", bytes=len(data))
                elif data:
                    note["content_status"] = "MISMATCH"
                else:
                    note["content_status"] = "UNAVAILABLE"
                record["sources"].append(note)
            return record

        with ThreadPoolExecutor(max_workers=6) as pool:
            ledger = list(pool.map(acquire, sorted(wanted.items())))
        exact = {i["coordinate"] + "/" + i["file"] for i in ledger
                 if i["sources"] and all(s["content_status"] == "EXACT" for s in i["sources"])}
        report = {"status": "QUARANTINED_EVIDENCE_ONLY", "exact_identities": len(exact),
                  "total_identities": len(wanted), "scoped_approved_files": len(approved),
                  "pinned_xml": len(pins), "original_trace_operations": operations,
                  "missing_or_differing": [{"id": i["coordinate"] + "/" + i["file"], "sources": i["sources"]}
                        for i in ledger if i["coordinate"] + "/" + i["file"] not in exact],
                  "other_positive_hosts": other, "negative_candidates": len(misses),
                  "negative_with_explicit_404_or_410": sum(any(x["status"] in (404, 410) for x in r["observations"]) for r in misses),
                  "admitted_product": False, "approval_required": 16}
        save(out / "projection.json", ledger)
        save(out / "negative-observations-not-admitted.json", misses)
        save(out / "projection-summary.json", report)
        (out / "verification-metadata.359.xml").write_bytes(xml)
        print("GPT12_R13_PROJECTION " + json.dumps(report, sort_keys=True), flush=True)
        # Jetifier: verify repository index and first-party source/prebuilt provenance separately.
        data, index = request(JETIFIER_INDEX, 262144)
        if data:
            (out / "google-jetifier-group.xml").write_bytes(data)
            import xml.etree.ElementTree as ET
            root = ET.fromstring(data)
            index["beta10_modules"] = [n.tag for n in root if "1.0.0-beta10" in n.attrib.get("versions", "").split(",")]
        jetifier = {"official_index": index, "aosp_comparisons": []}
        for row in ledger:
            if not row["coordinate"].startswith("com.android.tools.build.jetifier:"):
                continue
            key = row["coordinate"], row["file"]
            matching = next((s for s in row["sources"] if s.get("content_status") == "EXACT"), None)
            if matching is None or not row["file"].endswith((".pom", ".module", ".jar")):
                continue
            module_path = route(matching["url"]).removeprefix("/google/")
            direct, receipt = request(JETIFIER_SOURCE + module_path + "?format=TEXT", 15000000)
            if direct:
                try:
                    decoded = base64.b64decode(b"".join(direct.split()), validate=True)
                    receipt["decoded_matches_google"] = sha(decoded) == row["sha256"]
                    receipt["decoded_sha256"] = sha(decoded)
                    (out / ("aosp-" + row["file"])).write_bytes(decoded)
                except ValueError as error:
                    receipt["error"] = type(error).__name__
            jetifier["aosp_comparisons"].append({"identity": list(key), "expected": row["sha256"], **receipt})
        save(out / "jetifier-provenance.json", jetifier)
        print("GPT12_R13_JETIFIER " + json.dumps(jetifier, sort_keys=True), flush=True)


if __name__ == "__main__":
    main(Path(os.environ["R13_INPUT"]), Path(os.environ["R13_OUTPUT"]), Path(os.environ["R12_SOURCE"]))
