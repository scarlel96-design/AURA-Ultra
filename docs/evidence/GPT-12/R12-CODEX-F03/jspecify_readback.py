"""Follow up only the NO_PUBKEY result with an alternate exact fingerprint lookup."""

import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from audit_inputs import archive, checked_record, dump, key_from_url, load, verify_signature


def main(inputs, out):
    url = "https://keyserver.ubuntu.com/pks/lookup?op=get&search=0x41CD49B4EF5876F9E9F691DABAC30622339994C4"
    raw, key = key_from_url(url)
    info = {"key": key, "files": {}, "decision": "PENDING_LEAD",
            "publisher_link": "https://github.com/jspecify/jspecify/releases",
            "publisher_scope": "SHORT_ID_HISTORICAL_RELEASE_ONLY"}
    if raw:
        (out / "jspecify-alternate-source.asc").write_bytes(raw)
        with archive(inputs / "codex.zip") as bundle, TemporaryDirectory(prefix="r12-jspecify-") as directory:
            home = Path(directory)
            proc = subprocess.run(["gpg", "--no-options", "--batch", "--homedir", directory, "--import"],
                                  input=raw, capture_output=True, timeout=20)
            info["key"]["import_exit"] = proc.returncode
            row, = [x for x in load(bundle.read("metadata-ledger.json")) if x["coordinate"] == "org.jspecify:jspecify:1.0.1"]
            prefix = "official-bytes/org.jspecify/jspecify/1.0.1/"
            for k in ("pom", "module"):
                p, s = row[k], row[k + "_signature"]
                body, detached = bundle.read(prefix + p["path"]), bundle.read(prefix + s["path"])
                checked_record(body, p)
                checked_record(detached, s)
                result, status = verify_signature(home, "jspecify", body, detached)
                (out / (k + "-jspecify-alternate.gpg.log")).write_text(status, encoding="utf-8")
                info["files"][k] = result
    dump(out / "jspecify-readback.json", info)
    import json
    print("GPT12_R12_JSPECIFY " + json.dumps(info, sort_keys=True), flush=True)


if __name__ == "__main__":
    main(Path(os.environ["R12_INPUT"]), Path(os.environ["R12_OUTPUT"]))
