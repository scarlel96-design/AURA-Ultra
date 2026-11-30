"""Identify v4 fingerprints in the published release-account public keys."""

import base64
import hashlib
import json
from pathlib import Path
import sys


def packets(raw):
    i = 0
    while i < len(raw):
        head = raw[i]
        i += 1
        if not head & 0x80:
            raise ValueError("Invalid packet marker")
        if head & 0x40:
            tag, first = head & 0x3f, raw[i]
            i += 1
            if first < 192:
                size = first
            elif first < 224:
                size = ((first - 192) << 8) + raw[i] + 192
                i += 1
            elif first == 255:
                size = int.from_bytes(raw[i:i + 4], "big")
                i += 4
            else:
                raise ValueError("Unexpected partial length")
        else:
            tag = (head >> 2) & 0x0f
            mode = head & 3
            if mode == 3:
                raise ValueError("Unexpected indeterminate length")
            size = int.from_bytes(raw[i:i + (1 << mode)], "big")
            i += 1 << mode
        data = raw[i:i + size]
        if len(data) != size:
            raise ValueError("Truncated packet")
        i += size
        yield tag, data


def inspect(path):
    text = path.read_text(encoding="ascii").splitlines()
    if text[0] != "-----BEGIN PGP PUBLIC KEY BLOCK-----" or text[-1] != "-----END PGP PUBLIC KEY BLOCK-----":
        raise ValueError("Incorrect public armor")
    rows = [s for s in text[1:-1] if s and ":" not in s]
    if not rows or not rows[-1].startswith("="):
        raise ValueError("Missing armor CRC")
    raw = base64.b64decode("".join(rows[:-1]), validate=True)
    expected = int.from_bytes(base64.b64decode(rows[-1][1:], validate=True), "big")
    crc = 0xb704ce
    for b in raw:
        crc ^= b << 16
        for _ in range(8):
            crc = (crc << 1) ^ (0x1864cfb if crc & 0x800000 else 0)
    if crc != expected:
        raise ValueError("Armored key CRC differs")
    keys = []
    for tag, data in packets(raw):
        if tag in {6, 14}:
            if not data or data[0] != 4 or len(data) > 65535:
                raise ValueError("Unexpected OpenPGP key version")
            fp = hashlib.sha1(b"\x99" + len(data).to_bytes(2, "big") + data).hexdigest().upper()
            keys.append({"type": "primary" if tag == 6 else "subkey", "fingerprint": fp})
    return {"source": "https://github.com/cpovirk.gpg", "source_representation": "rendered armor reconstructed with LF",
            "armor_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "keys": keys,
            "scope": "FINGERPRINT_PARSE_ONLY; DETACHED SIGNATURE STATUS REUSED FROM R12"}


if __name__ == "__main__":
    print(json.dumps(inspect(Path(sys.argv[1])), sort_keys=True))
