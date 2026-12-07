"""Isolated checks of the proposed policy predicate, not a product runner."""
import hashlib
import json
import textwrap
import unittest

BASE = '''    gate.require(evidence == {k: value["ledger"][k] for k in ("account", "bucket", "rule", "epoch", "anchor_sha256")}
                 | {"policy_api": "VERIFIED_INDEFINITE", "registrar_policy_mutation": "DENIED",
                    "anchor_readback": "VERIFIED"}, "authenticated ledger prerequisites incomplete")'''
CANDIDATE = '''    policy_identity = {k: value["ledger"][k] for k in ("account", "bucket", "rule", "epoch", "anchor_sha256")}
    common_policy = policy_identity | {"policy_api": "VERIFIED_INDEFINITE", "anchor_readback": "VERIFIED"}
    direct_denial = evidence == common_policy | {"registrar_policy_mutation": "DENIED"}
    # This alternative is an exact reviewed scope-evidence exception, not an observed PUT denial.
    reviewed_scope = (pin == "6d0c890fd032deb8f1c798a13ce936acaf0ae1ce47ca3cd2fd33cee46a255e27"
                      and value["policy_evidence_sha256"] == "7d32008fdccaa340150ccdb26c98edfe04f3fbcad76690b2c8f485fb3d4055fb"
                      and evidence == common_policy | {"registrar_policy_mutation": "NOT_RUN"})
    gate.require(direct_denial or reviewed_scope, "authenticated ledger prerequisites incomplete")'''
READY_PIN = "6d0c890fd032deb8f1c798a13ce936acaf0ae1ce47ca3cd2fd33cee46a255e27"
POLICY_PIN = "7d32008fdccaa340150ccdb26c98edfe04f3fbcad76690b2c8f485fb3d4055fb"

class Gate:
    @staticmethod
    def require(ok, msg):
        if not ok:
            raise ValueError(msg)


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class PredicateTests(unittest.TestCase):
    def setUp(self):
        self.ledger = {"account": "1"*32, "bucket": "synthetic-bucket", "rule": "synthetic-rule", "epoch": "2"*32, "anchor_sha256": "3"*64}
        self.policy = self.ledger | {"policy_api": "VERIFIED_INDEFINITE", "anchor_readback": "VERIFIED", "registrar_policy_mutation": "NOT_RUN"}
        self.value = {"ledger": self.ledger.copy(), "policy_evidence_sha256": sha(canonical(self.policy)), "code_pins": {"launcher": "4"*64}}
        self.ready = sha(canonical(self.value))
        # Rebind only the two production constants to synthetic fixture digests.
        self.code = CANDIDATE.replace(READY_PIN, self.ready).replace(POLICY_PIN, self.value["policy_evidence_sha256"])

    def check(self, code=None, value=None, policy=None, pin=None):
        value = self.value if value is None else value
        policy = self.policy if policy is None else policy
        pin = sha(canonical(value)) if pin is None else pin
        # Match the two original digest checks preceding this predicate.
        Gate.require(sha(canonical(value)) == pin, "reviewed readiness differs")
        Gate.require(sha(canonical(policy)) == value["policy_evidence_sha256"], "policy evidence differs")
        exec(compile(textwrap.dedent(self.code if code is None else code), "predicate", "exec"), {"gate": Gate, "pin": pin, "value": value, "evidence": policy})

    def changed(self, **fields):
        policy = self.policy | fields
        return self.value | {"policy_evidence_sha256": sha(canonical(policy))}, policy

    def test_original_rejects_not_run(self):
        with self.assertRaisesRegex(ValueError, "prerequisites"):
            self.check(BASE)

    def test_exact_reviewed_fixture(self):
        self.check()

    def test_original_live_denial_still_accepted(self):
        v, p = self.changed(registrar_policy_mutation="DENIED")
        self.check(BASE, v, p)
        self.check(value=v, policy=p)

    def test_unreviewed_not_run(self):
        v = self.value | {"code_pins": {"launcher": "5"*64}}
        with self.assertRaisesRegex(ValueError, "prerequisites"):
            self.check(value=v)

    def test_policy_bytes_tampered(self):
        with self.assertRaisesRegex(ValueError, "policy evidence differs"):
            self.check(policy=self.policy | {"anchor_readback": "UNKNOWN"})

    def test_ready_bytes_tampered(self):
        with self.assertRaisesRegex(ValueError, "reviewed readiness differs"):
            self.check(value=self.value | {"code_pins": {}}, pin=self.ready)

    def test_rehashed_policy_not_approved(self):
        v, p = self.changed(policy_api="UNVERIFIED")
        with self.assertRaisesRegex(ValueError, "prerequisites"):
            self.check(value=v, policy=p)

    def test_epoch_change_rejected(self):
        v, p = self.changed(epoch="6"*32)
        v = v | {"ledger": self.ledger | {"epoch": "6"*32}}
        with self.assertRaisesRegex(ValueError, "prerequisites"):
            self.check(value=v, policy=p)

    def test_extra_policy_field_rejected(self):
        v, p = self.changed(unexpected=True)
        with self.assertRaisesRegex(ValueError, "prerequisites"):
            self.check(value=v, policy=p)

    def test_unknown_mutation_state_rejected(self):
        v, p = self.changed(registrar_policy_mutation="UNKNOWN")
        with self.assertRaisesRegex(ValueError, "prerequisites"):
            self.check(value=v, policy=p)

    def test_original_denial_wrong_identity_rejected(self):
        v, p = self.changed(registrar_policy_mutation="DENIED", epoch="6"*32)
        with self.assertRaisesRegex(ValueError, "prerequisites"):
            self.check(value=v, policy=p)


if __name__ == "__main__":
    unittest.main(verbosity=2)
