"""Acquire the one remaining pinned body through its corroborated publisher route."""

import hashlib
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

from projection import DirectOnly, save


NAME = "kotlin-compiler-embeddable-2.4.0.jar"
MAVEN = "https://repo.maven.apache.org/maven2/org/jetbrains/kotlin/kotlin-compiler-embeddable/2.4.0/" + NAME
GITHUB = "https://github.com/JetBrains/kotlin/releases/download/v2.4.0/" + NAME
EXPECTED = "c2b25e8c1c93ec416ba4327f5e31eaec0f0c8847241b9353e294b8db9dce564f"
SIZE = 60351320


def open_direct(url):
    return build_opener(DirectOnly()).open(Request(url, headers={
        "Accept-Encoding": "identity", "User-Agent": "AURA-F03-exact-body/1"}), timeout=25)


def redirect_only(url):
    try:
        with open_direct(url):
            raise ValueError("Expected corroborated publisher redirect")
    except HTTPError as err:
        if err.code not in {301, 302, 303, 307, 308}:
            raise ValueError(f"Unexpected response HTTP {err.code}") from None
        return err.code, err.headers.get("Location", "")


def main(out):
    receipt = {"original_url": MAVEN, "official_asset": GITHUB, "expected_sha256": EXPECTED,
               "expected_bytes": SIZE, "historical_gradle_read": False, "status": "PENDING"}
    try:
        code, destination = redirect_only(MAVEN)
        receipt["maven_status"] = code
        if destination != GITHUB:
            raise ValueError("Original route did not redirect to the exact published asset")
        code, asset = redirect_only(GITHUB)
        p = urlsplit(asset)
        receipt.update(github_status=code, asset_host=p.hostname)
        if p.scheme != "https" or p.netloc != "release-assets.githubusercontent.com" or p.fragment:
            raise ValueError("Unexpected release asset delivery host")
        try:
            with open_direct(asset) as response:
                if response.status != 200 or response.headers.get("Content-Encoding", "identity") != "identity":
                    raise ValueError("Unexpected release asset response")
                raw = response.read(SIZE + 1)
        except (HTTPError, OSError):
            raise ValueError("Corroborated asset delivery failed") from None
        if len(raw) != SIZE or hashlib.sha256(raw).hexdigest() != EXPECTED:
            raise ValueError("Exact asset bytes differ")
        dest = out / "quarantine/central/org/jetbrains/kotlin/kotlin-compiler-embeddable/2.4.0" / NAME
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
        receipt["status"] = "EXACT_AVAILABILITY_ONLY"
    finally:
        save(out / "compiler-exact.json", receipt)
        print("GPT12_R13_COMPILER " + json.dumps(receipt, sort_keys=True), flush=True)


if __name__ == "__main__":
    main(Path(os.environ["R13_OUTPUT"]))
