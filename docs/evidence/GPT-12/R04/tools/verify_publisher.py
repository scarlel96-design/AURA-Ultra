"""Verify exact new Kotlin artifact bytes and publisher signatures without execution."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import urllib.request
import urllib.parse

PRIMARY = "2FBA29D08D2E25EE84C132C30729A0AFF8999A87"
MAVEN_HOSTS = ("repo.maven.apache.org", "repo1.maven.org")
RELEASE_HOST = "release-assets.githubusercontent.com"
INPUTS = [
    ("fus-statistics-gradle-plugin", "2.4.21", "gradle96", "44a07b9203eb2c75ceb2d33327f89b991f2d35095a96a0f1c224a012c5465367"),
    ("kotlin-gradle-plugin-api", "2.4.21", "gradle96", "43b8c73f3e4f123b1a5e4bc8e62bd9b258dfa84129e6564bebb03c5fada84d23"),
    ("kotlin-gradle-plugin", "2.4.21", "gradle96", "d0a11912936c8801f1773a47e8fc51835a6ab568d73e4e1d188281955a7f575b"),
]
RELEASES = [
    ("2.4.0", 60351320, "c2b25e8c1c93ec416ba4327f5e31eaec0f0c8847241b9353e294b8db9dce564f"),
    ("2.4.21", 58593291, "ef19419c765e7ac8404465fa026ca8fc4dbb8a822de0fc79aa53c8dce29f1d02"),
]
DENIED = {"BADSIG", "ERRSIG", "EXPSIG", "EXPKEYSIG", "REVKEYSIG", "KEYEXPIRED", "SIGEXPIRED", "NO_PUBKEY", "NODATA", "FAILURE", "KEYREVOKED"}


def valid_status(output, allowed):
    rows = [line.split() for line in output.splitlines() if line.startswith("[GNUPG:] ")]
    if any(len(row) > 1 and row[1] in DENIED for row in rows):
        return False
    valid = [row for row in rows if len(row) > 1 and row[1] == "VALIDSIG"]
    if len(valid) != 1 or len(valid[0]) != 12:
        return False
    row = valid[0]
    return row[2] in allowed and row[11] == PRIMARY and row[9] in {"8", "9", "10"}


def redirect_ok(original, current, target, release):
    url = urllib.parse.urlsplit(target)
    return (release and current == original and url.scheme == "https"
            and url.hostname == RELEASE_HOST and not url.username and not url.password
            and url.port in (None, 443))


def retrieve(url, path, cap, expected=None, size=None, release=False):
    class Redirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if not redirect_ok(url, req.full_url, newurl, release):
                raise ValueError("Redirect refused: " + str(urllib.parse.urlsplit(newurl).hostname))
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    opener = urllib.request.build_opener(Redirect())
    digest = hashlib.sha256()
    count = 0
    start = time.monotonic()
    with opener.open(urllib.request.Request(url, headers={"Accept-Encoding": "identity", "User-Agent": "AURA-audit/1"}), timeout=25) as response, path.open("xb") as stream:
        if response.status != 200 or response.headers.get("Content-Encoding", "identity").lower() != "identity":
            raise ValueError("Unexpected response")
        length = response.headers.get("Content-Length")
        if length is not None and (int(length) > cap or (size is not None and int(length) != size)):
            raise ValueError("Length limit")
        while True:
            if time.monotonic() - start > 150:
                raise TimeoutError("Download deadline")
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            count += len(chunk)
            if count > cap:
                raise ValueError("Size limit")
            digest.update(chunk)
            stream.write(chunk)
        host = urllib.parse.urlsplit(response.geturl()).hostname
    actual = digest.hexdigest()
    return {"source": url, "finalHost": host, "bytes": count, "sha256": actual,
            "status": "MATCH" if count and (size is None or count == size) and (expected is None or actual == expected) else "MISMATCH"}


def maven(name, version, classifier, expected, temp, out, gpg, allowed):
    filename = name + "-" + version + "-" + classifier + ".jar"
    tail = "/maven2/org/jetbrains/kotlin/" + name + "/" + version + "/" + filename
    result = {"coordinate": "org.jetbrains.kotlin:" + name + ":" + version, "artifact": filename,
              "expectedSha256": expected, "attempts": [], "signature": "NOT RUN", "trust": "UNREVIEWED"}
    for host in MAVEN_HOSTS:
        url = "https://" + host + tail
        jar = temp / filename
        sig = temp / (filename + ".asc")
        jar.unlink(missing_ok=True)
        sig.unlink(missing_ok=True)
        try:
            receipt = retrieve(url, jar, 128 * 1024 * 1024, expected)
        except (OSError, ValueError) as err:
            result["attempts"].append({"host":host,"error":type(err).__name__,"detail":str(err)[:160] if isinstance(err, ValueError) else None})
            continue
        result["bytesEvidence"] = receipt
        if receipt["status"] != "MATCH":
            break
        try:
            signed = retrieve(url + ".asc", sig, 65536)
            result["signatureEvidence"] = signed
            if signed["status"] != "MATCH":
                raise ValueError("Empty signature")
            (out / sig.name).write_bytes(sig.read_bytes())
            p = subprocess.run(gpg + ["--status-fd", "1", "--verify", str(sig), str(jar)], capture_output=True, text=True, timeout=45)
            (out / (filename + ".gpg.log")).write_text(p.stdout)
            result["signature"] = "VALID_PINNED_PUBLISHER" if p.returncode == 0 and valid_status(p.stdout, allowed) else "REJECTED"
            if result["signature"] == "VALID_PINNED_PUBLISHER":
                bad = temp / "negative.bin"
                bad.write_bytes(b"inert mismatch")
                red = subprocess.run(gpg + ["--status-fd","1","--verify",str(sig),str(bad)],capture_output=True,text=True,timeout=20)
                result["negative"] = "REJECTED" if red.returncode != 0 and not valid_status(red.stdout, allowed) else "FAILED"
                (out / (filename + ".negative.log")).write_text(red.stdout)
        except (OSError, ValueError, subprocess.SubprocessError) as err:
            result["signature"] = "UNAVAILABLE"
            result["signatureError"] = type(err).__name__
        break
    return result


def main():
    out = Path(os.environ["EVIDENCE"])
    out.mkdir(parents=True, exist_ok=True)
    results = {"sourceCommit": os.environ["GITHUB_SHA"], "executedArtifacts": False,
               "trust": "UNREVIEWED", "maven": [], "releases": []}
    with tempfile.TemporaryDirectory() as folder:
        temp = Path(folder)
        home = temp / "gnupg"
        home.mkdir(mode=0o700)
        gpg = ["gpg","--homedir",str(home),"--batch","--no-auto-key-retrieve"]
        allowed = set()
        try:
            key = temp / "publisher.asc"
            results["keyEvidence"] = retrieve("https://keys.openpgp.org/vks/v1/by-fingerprint/" + PRIMARY, key, 65536)
            subprocess.run(gpg + ["--import",str(key)],check=True,timeout=20)
            listing = subprocess.check_output(gpg + ["--with-colons","--fingerprint","--fingerprint","--list-keys"],text=True,timeout=20)
            fprs = [line.split(":")[9] for line in listing.splitlines() if line.startswith("fpr:")]
            if not fprs or fprs[0] != PRIMARY or sum(line.startswith("pub:") for line in listing.splitlines()) != 1:
                raise ValueError("Publisher key mismatch")
            allowed = set(fprs)
            results["fingerprints"] = fprs
            (out/"publisher.asc").write_bytes(key.read_bytes())
        except (OSError, ValueError, subprocess.SubprocessError) as err:
            results["keyError"] = type(err).__name__
        for args in INPUTS:
            row = maven(*args,temp,out,gpg,allowed)
            results["maven"].append(row)
            print("R04_MAVEN",json.dumps(row,sort_keys=True),flush=True)
        for version,size,digest in RELEASES:
            name = "kotlin-compiler-embeddable-" + version + ".jar"
            url = "https://github.com/JetBrains/kotlin/releases/download/v" + version + "/" + name
            row = {"artifact":name,"expectedSha256":digest,"expectedBytes":size,"trust":"UNREVIEWED","signature":"NOT RUN"}
            try:
                row["bytesEvidence"] = retrieve(url,temp/name,size,digest,size,release=True)
            except (OSError,ValueError) as err:
                row["error"]=type(err).__name__
            results["releases"].append(row)
            print("R04_RELEASE",json.dumps(row,sort_keys=True),flush=True)
    (out/"result.json").write_text(json.dumps(results,indent=2,sort_keys=True)+"\n")
    ok = (len(results["maven"]) == 3 and len(results["releases"]) == 2
          and all(r.get("bytesEvidence",{}).get("status")=="MATCH" and r["signature"]=="VALID_PINNED_PUBLISHER" and r.get("negative")=="REJECTED" for r in results["maven"])
          and all(r.get("bytesEvidence",{}).get("status")=="MATCH" for r in results["releases"]))
    print("R04_PROVENANCE", "PASS" if ok else "BLOCKED", "no trust approval or execution")
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
