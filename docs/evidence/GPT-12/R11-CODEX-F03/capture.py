"""Collect only the exact recorded Maven routes and their detached signatures."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET


BASES = ("https://dl.google.com/dl/android/maven2/", "https://repo.maven.apache.org/maven2/")
MARKER = b"do_not_remove: published-with-gradle-metadata"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def routes(document):
    seen = set()
    for x in document["identities"]:
        coordinate = x["coordinate"]
        group, name, version = coordinate.split(":")
        for value in (group, name, version):
            if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", value) or ".." in value:
                raise ValueError("Invalid coordinate")
        relative = "/".join([group.replace(".", "/"), name, version, f"{name}-{version}.pom"])
        url = x["route"]
        if url not in {base + relative for base in BASES} or x["artifact"] != relative.split("/")[-1]:
            raise ValueError("Unexpected request route")
        if coordinate in seen:
            raise ValueError("Duplicate coordinate")
        seen.add(coordinate)
        yield x
    if len(seen) != 30:
        raise ValueError("Expected 30 exact coordinates")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(url, dest, limit):
    record = {"url": url}
    try:
        with build_opener(NoRedirect()).open(Request(url, headers={
            "Accept-Encoding": "identity", "User-Agent": "AURA-F03-evidence/1",
        }), timeout=12) as response:
            record["http_status"] = response.status
            if response.status != 200 or response.headers.get("Content-Encoding", "identity").lower() != "identity":
                raise ValueError("Unexpected content encoding or status")
            body = response.read(limit + 1)
            if len(body) > limit:
                raise ValueError("Size limit")
            length = response.headers.get("Content-Length")
            if length is not None and int(length) != len(body):
                raise ValueError("Size mismatch")
            dest.write_bytes(body)
            record.update(bytes=len(body), sha256=digest(body), path=dest.name)
    except HTTPError as error:
        record["http_status"] = error.code
        if 300 <= error.code < 400:
            record["redirect_host"] = urlsplit(error.headers.get("Location", "")).hostname
    except (OSError, ValueError) as error:
        record["error"] = type(error).__name__
    return record


def children(root, xpath):
    return [{c.tag.split("}")[-1]: (c.text or "").strip() for c in item} for item in root.findall(xpath)]


def text_at(root, xpath):
    return (root.findtext(xpath) or "").strip()


def pom_facts(raw):
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("Unexpected XML declarations")
    root = ET.fromstring(raw, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    return {"redirect_marker_in_xml_comment": any(
                node.tag is ET.Comment and MARKER in (node.text or "").encode() for node in root.iter()),
            "licenses_declared": children(root, "./{*}licenses/{*}license"),
            "parent": children(root, "./{*}parent"),
            "bom_imports": [r for r in children(root, "./{*}dependencyManagement/{*}dependencies/{*}dependency")
                            if r.get("scope") == "import" and r.get("type") == "pom"],
            "organization_declared": children(root, "./{*}organization"),
            "project_url_declared": text_at(root, "./{*}url"),
            "scm_declared": children(root, "./{*}scm"),
            "developers_declared": children(root, "./{*}developers/{*}developer")}


def signer(path):
    # Inspect the detached signature packet. A claimed issuer is not proof of trust.
    result = subprocess.run(["gpg", "--no-options", "--batch", "--no-keyring", "--homedir",
                             str(path.parent), "--list-packets", str(path)],
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
    fp = sorted(set(re.findall(r"issuer fpr v[456] ([0-9A-F]{40,64})", result.stdout)))
    ids = sorted(set(re.findall(r"(?:keyid|issuer key ID) ([0-9A-F]{16})", result.stdout)))
    return {"packet_exit": result.returncode, "issuer_fingerprints_claimed": fp, "key_ids_claimed": ids,
            "publisher_trust": "NOT_ESTABLISHED"}


def collect(out, xml, document):
    from approved_poms import index
    listed = index(xml)
    if len(listed) != 359 or digest(xml) != "2a4961934ebb93fa9060fb11f438f5a62681a0c08b393f3e728aaa3c7f8bde06":
        raise ValueError("Candidate 359 XML differs")
    targets = list(routes(document))
    out.mkdir()

    def one(row):
        coordinate = row["coordinate"]
        folder = out / coordinate.replace(":", "/")
        folder.mkdir(parents=True)
        stem = row["artifact"][:-4]
        pom, mod = stem + ".pom", stem + ".module"
        base = row["route"][:-4]
        records = {}
        for key, (suffix, limit) in {"pom": (".pom", 1048576), "module": (".module", 2097152),
                                     "pom_signature": (".pom.asc", 65536),
                                     "module_signature": (".module.asc", 65536)}.items():
            dest = folder / (stem + suffix)
            records[key] = fetch(base + suffix, dest, limit)
            if key.endswith("signature") and dest.exists():
                records[key].update(signer(dest))
        pom_row, mod_row = records["pom"], records["module"]
        expected = listed.get((coordinate, mod))
        if not expected or (coordinate, pom) in listed:
            raise ValueError("Expected frozen module pin and unlisted POM")
        if (folder / pom).exists():
            try:
                pom_row.update(pom_facts((folder / pom).read_bytes()))
            except (ValueError, ET.ParseError) as error:
                pom_row["parse_error"] = type(error).__name__
        mod_row["frozen_sha256"] = expected
        mod_row["matches_frozen"] = mod_row.get("sha256") == expected
        if (folder / mod).exists():
            try:
                component = json.loads((folder / mod).read_bytes())["component"]
                mod_row["component_matches"] = ":".join(component[k] for k in ("group", "module", "version")) == coordinate
            except (KeyError, TypeError, ValueError) as error:
                mod_row["parse_error"] = type(error).__name__
        return {"coordinate": coordinate, "r10_requests": row["requests"], **records,
                "pom_trust": "UNREVIEWED", "selected_metadata_in_project": "NOT_ESTABLISHED"}

    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(one, targets))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("routes", type=Path)
    parser.add_argument("xml", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    rows = collect(args.out / "official-bytes", args.xml.read_bytes(), json.loads(args.routes.read_bytes()))
    save(args.out / "metadata-ledger.json", rows)
    summary = {key: sum("sha256" in r[key] for r in rows)
               for key in ("pom", "module", "pom_signature", "module_signature")}
    summary.update(marker=sum(r["pom"].get("redirect_marker_in_xml_comment", False) for r in rows),
                   matched_modules=sum(r["module"]["matches_frozen"] for r in rows))
    print("GPT12_R11_ACQUISITION " + json.dumps(summary, sort_keys=True), flush=True)
