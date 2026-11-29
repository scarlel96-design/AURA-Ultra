import hashlib
import json
import os
from pathlib import Path
import tempfile
import subprocess
import time
import urllib.request
import urllib.parse
import urllib.error

root = Path(os.environ["EVIDENCE"])
primary = "EA96F38569C044AAEF7FCF732887F479B0B9771A"
signer = "F3FF33E96F18AA62DD580F9651FBF517CE6D6B80"
base = "https://github.com/gradle/gradle-distributions/releases/download/v9.9.3/"
status = {"source_commit": os.environ["GITHUB_SHA"], "executed": False, "trust_approved": False, "inputs": []}
def save():
    (root / "result.json").write_text(json.dumps(status, indent=2) + "\n")
def fetch(url, dest, limit, size=None, digest=None, release=False):
    class RestrictedRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            p = urllib.parse.urlsplit(newurl)
            if not release or p.scheme != "https" or p.hostname != "release-assets.githubusercontent.com" or p.username or p.password or p.port not in (None, 443):
                raise ValueError("unexpected redirect host")
            if req.full_url != url:
                raise ValueError("unexpected further redirect")
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    opener = urllib.request.build_opener(RestrictedRedirect())
    start = time.monotonic()
    h = hashlib.sha256()
    n = 0
    with opener.open(urllib.request.Request(url, headers={"Accept-Encoding":"identity","User-Agent":"AURA-evidence/1"}), timeout=25) as response, dest.open("xb") as output:
        final = urllib.parse.urlsplit(response.geturl())
        if response.status != 200 or response.headers.get("Content-Encoding","identity").lower() != "identity":
            raise ValueError("unexpected response")
        length = response.headers.get("Content-Length")
        if length is not None and (int(length) > limit or (size is not None and int(length) != size)):
            raise ValueError("content length mismatch")
        while True:
            if time.monotonic() - start > 150:
                raise TimeoutError("download deadline")
            data = response.read(1024 * 1024)
            if not data:
                break
            n += len(data)
            if n > limit:
                raise ValueError("size cap")
            h.update(data)
            output.write(data)
    observed = h.hexdigest()
    record = {"file": dest.name, "source": url, "final_host": final.hostname, "bytes": n, "sha256": observed}
    status["inputs"].append(record)
    save()
    print(json.dumps(record), flush=True)
    if not n or (size is not None and n != size) or (digest is not None and observed != digest):
        raise ValueError("exact byte mismatch")
def valid_signature(output):
    fields = [line.split() for line in output.splitlines() if line.startswith("[GNUPG:] ")]
    denied = {"BADSIG","ERRSIG","EXPSIG","EXPKEYSIG","REVKEYSIG","KEYEXPIRED","SIGEXPIRED","NO_PUBKEY","NODATA","FAILURE","KEYREVOKED"}
    if any(len(row)>1 and row[1] in denied for row in fields):
        return False
    valid = [row for row in fields if len(row)>1 and row[1]=="VALIDSIG"]
    return len(valid)==1 and len(valid[0])==12 and valid[0][2]==signer and valid[0][9] in {"8","9","10"} and valid[0][11]==primary
good = f"[GNUPG:] VALIDSIG {signer} 2026-11-27 1795737600 0 4 0 1 8 00 {primary}"
assert valid_signature(good)
assert not valid_signature(good.replace(signer, "0"*40))
assert not valid_signature(good.replace(" 1 8 00 ", " 1 2 00 "))
assert not valid_signature(good+"\n[GNUPG:] REVKEYSIG test")
print("STATUS_PARSER 4 PASS")
try:
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        home = scratch / "gnupg"
        home.mkdir(mode=0o700)
        distribution = scratch / "gradle-9.9.3-bin.zip"
        signature = root / "gradle-9.9.3-bin.zip.asc"
        key = root / "publisher.asc"
        fetch(base + distribution.name, distribution, 134970743, 134970743, "4f2135b741f272acc88c168a52202a0a63fceee0cd61ee753da79694cd2b1e4b", True)
        fetch(base + signature.name, signature, 801, 801, "396eaae55562fd919dfce4663015502080c0832eeb954156b5b52fe15cd717ee", True)
        fetch("https://keys.openpgp.org/vks/v1/by-fingerprint/" + primary, key, 65536)
        gpg = ["gpg","--homedir",str(home),"--batch","--no-auto-key-retrieve"]
        subprocess.run(gpg + ["--import",str(key)], check=True, timeout=20)
        listing = subprocess.check_output(gpg + ["--with-colons","--fingerprint","--fingerprint","--list-keys"], text=True, timeout=20)
        fingerprints = [line.split(":")[9] for line in listing.splitlines() if line.startswith("fpr:")]
        if fingerprints != [primary, signer]:
            raise ValueError("publisher fingerprints differ")
        status["fingerprints"] = fingerprints
        verify = subprocess.run(gpg + ["--status-fd","1","--verify",str(signature),str(distribution)], text=True, capture_output=True, timeout=45)
        (root/"signature-status.log").write_text(verify.stdout)
        print(verify.stdout)
        if verify.returncode != 0 or not valid_signature(verify.stdout):
            raise ValueError("signature gate rejected")
        negative = scratch / "negative.zip"
        negative.write_bytes(b"inert mismatch")
        red = subprocess.run(gpg + ["--status-fd","1","--verify",str(signature),str(negative)], text=True, capture_output=True, timeout=20)
        if red.returncode == 0 or valid_signature(red.stdout):
            raise ValueError("negative signature accepted")
        (root/"negative-status.log").write_text(red.stdout)
        status["negative_signature"] = "REJECTED"
        status["distribution_signature"] = "VALID_PINNED_SIGNER"
        target = Path(os.environ["SIGNED_INPUT"])
        target.mkdir(mode=0o700, exist_ok=False)
        distribution.rename(target / distribution.name)
        fetch(base + "gradle-9.9.3-wrapper.jar.asc", root / "gradle-9.9.3-wrapper.jar.asc", 801, 801, "fdb09c2ef5143675793b7772043996acaa5716acd8023448ced0fa6f63c94773", True)
        print("DISTRIBUTION_GATE VALID_PINNED_SIGNER; no execution")
except Exception as error:
    status["failure"] = type(error).__name__
    # Avoid logging signed redirect queries or credentials.
    print("DISTRIBUTION_GATE BLOCKED", type(error).__name__)
    raise SystemExit(1)
finally:
    save()
