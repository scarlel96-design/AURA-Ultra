import copy
import unittest

import groovy_signer as g

NOW = 1796000000
KEYS = {
    g.PRIMARY: {"type": "pub", "validity": "-", "created": 1400000000, "expires": None, "capabilities": "scSC"},
    **{fp: {"type": "sub", "validity": "e", "created": 1400000000, "expires": g.SUBKEY_EXPIRY,
           "capabilities": "e"} for fp in g.SUBKEYS},
}
UID = [{"status": "-", "label": "Paul King <paulk@apache.org>"}]


def report(sign=g.PRIMARY, primary=g.PRIMARY, warnings=(g.SUBKEY_EXPIRY,) * 2, extra="", algo="10", expires="0"):
    return ("\n".join(f"[GNUPG:] KEYEXPIRED {epoch}" for epoch in warnings) + "\n"
            + "[GNUPG:] GOODSIG A65176A0FB1CD0B Paul King\n"
            + f"[GNUPG:] VALIDSIG {sign} 2025-10-15 1760530000 {expires} 4 0 1 {algo} 00 {primary}\n" + extra)


class SignerTest(unittest.TestCase):
    def test_exact_primary_and_two_unused_subkey_warnings(self):
        x = g.diagnose(KEYS, UID, report(), 0, NOW)
        self.assertFalse(x["trust_approved"])
        self.assertEqual(x["keyexpired_epochs"], [g.SUBKEY_EXPIRY] * 2)

    def test_other_signer_or_wrong_primary_rejected(self):
        for text in (report(sign=g.SUBKEYS[0]), report(primary=g.SUBKEYS[0])):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "fields differ"):
                g.diagnose(KEYS, UID, text, 0, NOW)

    def test_actual_signer_revocation_expiry_and_bad_status_rejected(self):
        for status in ("EXPKEYSIG", "REVKEYSIG", "KEYREVOKED", "BADSIG", "EXPSIG", "NO_PUBKEY"):
            with self.subTest(status=status), self.assertRaisesRegex(ValueError, "status fails"):
                g.diagnose(KEYS, UID, report(extra="[GNUPG:] " + status), 0, NOW)

    def test_invalid_primary_or_capability_rejected(self):
        for set_field in ({"validity": "r"}, {"validity": "e"}, {"expires": NOW},
                          {"created": NOW}, {"capabilities": "eS"}, {"capabilities": "scD"}):
            w = copy.deepcopy(KEYS)
            w[g.PRIMARY].update(set_field)
            with self.subTest(set_field=set_field), self.assertRaisesRegex(ValueError, "not established"):
                g.diagnose(w, UID, report(), 0, NOW)

    def test_signature_digest_or_expiry_or_exit_mismatch_rejected(self):
        for text, code in ((report(algo="2"), 0), (report(expires=str(NOW)), 0), (report(), 1)):
            with self.subTest(text=text, code=code), self.assertRaises(ValueError):
                g.diagnose(KEYS, UID, text, code, NOW)

    def test_wrong_warnings_or_subkey_in_control_rejected(self):
        with self.assertRaisesRegex(ValueError, "do not reconcile"):
            g.diagnose(KEYS, UID, report(warnings=(g.SUBKEY_EXPIRY,)), 0, NOW)
        with self.assertRaisesRegex(ValueError, "only the primary"):
            g.diagnose(KEYS, UID, report(warnings=()), 0, NOW, expect_control=True)
        x = g.diagnose({g.PRIMARY: KEYS[g.PRIMARY]}, UID, report(warnings=()), 0, NOW, expect_control=True)
        self.assertEqual(x["keyexpired_epochs"], [])

    def test_wrong_uid_or_duplicate_validsig_rejected(self):
        with self.assertRaisesRegex(ValueError, "not established"):
            g.diagnose(KEYS, [], report(), 0, NOW)
        with self.assertRaisesRegex(ValueError, "status fails"):
            g.diagnose(KEYS, UID, report() + report(), 0, NOW)

    def test_colon_listing_preserves_primary_subkey_and_missing_fingerprint(self):
        def rec(kind, validity, expires, capability):
            fields = [kind, validity, "", "", "", "1400000000", expires, "", "", "", "", capability]
            return ":".join(fields)
        pub = rec("pub", "-", "", "scSC")
        sub = rec("sub", "e", str(g.SUBKEY_EXPIRY), "e")
        data = f"{pub}\nfpr:::::::::{g.PRIMARY}:\n{sub}\nfpr:::::::::{g.SUBKEYS[0]}:"
        rows, _ = g.key_records(data)
        self.assertIsNone(rows[g.PRIMARY]["expires"])
        self.assertEqual(rows[g.SUBKEYS[0]]["validity"], "e")
        with self.assertRaisesRegex(ValueError, "Missing key fingerprint"):
            g.key_records(pub)


if __name__ == "__main__":
    unittest.main()
