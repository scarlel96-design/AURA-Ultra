"""Collect fixed metadata URLs; never approve trust or alter the candidate."""
import concurrent.futures as cf
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parent
ZIP_SHA = "0167bddb175989d41ef83ec99dd4221c29d76644108fa3525fa463c0cb2e7709"
XML_SHA = "2a4961934ebb93fa9060fb11f438f5a62681a0c08b393f3e728aaa3c7f8bde06"
NS = {"g": "https://schema.gradle.org/dependency-verification", "p": "http://maven.apache.org/POM/4.0.0"}
BASES = ("https://dl.google.com/dl/android/maven2/", "https://repo.maven.apache.org/maven2/")
ATOM = re.compile(r"[A-Za-z0-9_+.-]+\Z")
LIMIT = 2_000_000

def sha(data):
    return hashlib.sha256(data).hexdigest()

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None

def identity(row):
    g, a, v = row["coordinate"].split(":")
    if not all(ATOM.fullmatch(x) and x not in (".", "..") for x in [*g.split("."), a, v]):
        raise ValueError("Invalid coordinate")
    filename = a + "-" + v + ".pom"
    suffix = g.replace(".", "/") + "/" + a + "/" + v + "/" + filename
    if row["artifact"] != filename or row["url"] not in [b + suffix for b in BASES]:
        raise ValueError("Unexpected URL")
    return filename

def read_xml(path):
    raw = path.read_bytes()
    if sha(raw) != ZIP_SHA:
        raise ValueError("R10 archive pin mismatch")
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if len(names) != 31 or len(set(names)) != len(names) or z.testzip():
            raise ValueError("R10 ZIP CRC or inventory mismatch")
        name, = [n for n in names if n.endswith("/verification-metadata.R10-CANDIDATE.xml") or n == "verification-metadata.R10-CANDIDATE.xml"]
        xml = z.read(name)
    if sha(xml) != XML_SHA:
        raise ValueError("R10 XML pin mismatch")
    root = ET.fromstring(xml)
    if root.findtext("g:configuration/g:verify-metadata", namespaces=NS) != "true" or root.findtext("g:configuration/g:verify-signatures", namespaces=NS) != "false":
        raise ValueError("Unexpected original policy")
    pins = {}
    for c in root.findall("g:components/g:component", NS):
        coord = ":".join(c.attrib[k] for k in ("group", "name", "version"))
        for a in c.findall("g:artifact", NS):
            key = coord, a.attrib["name"]
            digest, = a.findall("g:sha256", NS)
            if key in pins:
                raise ValueError("Repeated artifact")
            pins[key] = digest.attrib["value"]
    if len(pins) != 359:
        raise ValueError("Pin count mismatch")
    return pins

def acquire(url, target):
    opener = urllib.request.build_opener(NoRedirect(), urllib.request.ProxyHandler({}))
    try:
        request = urllib.request.Request(url, headers={"Accept-Encoding": "identity", "User-Agent": "AURA-audit-evidence/1"})
        with opener.open(request, timeout=12) as response:
            if response.geturl() != url or response.status != 200:
                return {"url": url, "status": "UNEXPECTED_RESPONSE"}
            data = response.read(LIMIT + 1)
        if not 0 < len(data) <= LIMIT:
            return {"url": url, "status": "SIZE_REJECTED"}
        target.write_bytes(data)
        return {"url": url, "status": "RETRIEVED", "bytes": len(data), "sha256": sha(data), "file": target.name}
    except urllib.error.HTTPError as err:
        return {"url": url, "status": "HTTP_ERROR", "code": err.code}
    except (OSError, ValueError) as err:
        return {"url": url, "status": "FETCH_FAILED", "error_type": type(err).__name__}

def pom_info(raw):
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("DTD or entity rejected")
    root = ET.fromstring(raw)
    def field(node, key):
        return node.findtext("p:" + key, namespaces=NS) if node is not None else None
    parent = root.find("p:parent", NS)
    imports = []
    for dep in root.findall("p:dependencyManagement/p:dependencies/p:dependency", NS):
        if field(dep, "scope") == "import":
            imports.append({k: field(dep, k) for k in ("groupId", "artifactId", "version", "type")})
    return {
        "marker_present": b"do_not_remove: published-with-gradle-metadata" in raw,
        "declared": {k: field(root, k) for k in ("groupId", "artifactId", "version")},
        "parent": {k: field(parent, k) for k in ("groupId", "artifactId", "version")} if parent is not None else None,
        "imports": imports,
        "licenses": [{"name": field(x, "name"), "url": field(x, "url")} for x in root.findall("p:licenses/p:license", NS)],
        "scope": "DECLARATION_ONLY"
    }

def collect(row, pins, output):
    name = identity(row)
    coord = row["coordinate"]
    module = name[:-4] + ".module"
    if (coord, name) in pins or (coord, module) not in pins:
        raise ValueError("Unexpected candidate mapping")
    directory = output / coord.replace(":", "__")
    directory.mkdir()
    pom = acquire(row["url"], directory / name)
    mod = acquire(row["url"][:-4] + ".module", directory / module)
    sig = acquire(row["url"] + ".asc", directory / (name + ".asc"))
    if pom["status"] == "RETRIEVED":
        pom["trace_length_match"] = pom["bytes"] in row["trace_bytes"]
        try:
            pom["metadata"] = pom_info((directory / name).read_bytes())
        except (ET.ParseError, ValueError) as err:
            pom["parse_error"] = type(err).__name__
    mod["expected_sha256"] = pins[coord, module]
    mod["pin_match"] = mod.get("sha256") == mod["expected_sha256"]
    if sig["status"] == "RETRIEVED":
        result = subprocess.run(["gpg", "--no-options", "--homedir", str(output / "packet-home"), "--batch", "--no-auto-key-retrieve", "--list-packets", str(directory / (name + ".asc"))], capture_output=True, timeout=15)
        (directory / "signature-packets.txt").write_bytes(result.stdout + b"\n" + result.stderr)
        sig["packet_exit"] = result.returncode
    return {"coordinate": coord, "pom": pom, "module": mod, "signature": sig,
            "trust": "UNREVIEWED", "historical_cache_match": "NOT_ESTABLISHED",
            "selected_metadata_source": "NOT_ESTABLISHED"}

def main():
    rows = json.loads((ROOT / "routes.json").read_text(encoding="utf-8"))
    if len(rows) != 30 or len({r["coordinate"] for r in rows}) != 30:
        raise ValueError("Unexpected route count")
    for row in rows:
        identity(row)
    pins = read_xml(Path(os.environ["R10_ARCHIVE"]))
    output = Path(os.environ["EVIDENCE"])
    output.mkdir(exist_ok=False)
    (output / "packet-home").mkdir(mode=0o700)
    with cf.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda row: collect(row, pins, output), rows))
    summary = {
        "scope": "DIRECT_REPOSITORY_BYTES_ONLY", "rows": results,
        "counts": {"pom": sum(r["pom"]["status"] == "RETRIEVED" for r in results),
                   "marker": sum(r["pom"].get("metadata", {}).get("marker_present", False) for r in results),
                   "module_match": sum(r["module"]["pin_match"] for r in results),
                   "signature": sum(r["signature"]["status"] == "RETRIEVED" for r in results)},
        "trust_approved": False, "gradle_run": False
    }
    (output / "intake.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("GPT_R11_INTAKE " + json.dumps(summary["counts"], sort_keys=True), flush=True)
    if summary["counts"]["pom"] != 30 or summary["counts"]["module_match"] != 30:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
