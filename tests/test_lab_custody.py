"""KEY CUSTODY: rotation keeps what a retired key signed before retirement and refuses what it signs after; revocation
refuses everything a compromised key ever signed, and re-attestation by an active key restores what was re-verified;
the registry itself is a root-signed hash chain -- altered, foreign-signed, reordered and (with a pinned head)
truncated registries are refused; a registry whose root is not the pinned root is refused."""
import copy
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from umbrella.lab.attest import custody as CU, signing as SG  # noqa: E402


def keypair():
    k = Ed25519PrivateKey.generate()
    return k, k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


class Custody(unittest.TestCase):
    def setUp(self):
        self.root, self.op1, self.op2, self.op3 = keypair(), keypair(), keypair(), keypair()
        self.reg = CU.new_registry(self.root[1])
        CU.append(self.reg, "ADD", SG.key_id(self.op1[1]), self.root, public_key=self.op1[1], at="2026-01-01T00:00:00Z", reason="first evidence key")

    def signers(self, reg=None, pin=None):
        return CU.state(reg or self.reg, pin)[0]

    def test_cu01_rotation_keeps_the_past_and_refuses_the_retired_keys_future(self):
        before = SG.sign({"record": "r1", "signedAt": "2026-02-01T00:00:00Z"}, self.op1)
        CU.append(self.reg, "ADD", SG.key_id(self.op2[1]), self.root, public_key=self.op2[1], at="2026-03-01T00:00:00Z", reason="rotation")
        CU.append(self.reg, "RETIRE", SG.key_id(self.op1[1]), self.root, at="2026-03-01T00:00:00Z", reason="rotation")
        s = self.signers()
        self.assertEqual(SG.verify(before, s)[0], True)                                       # signed before retirement: stands
        after = SG.sign({"record": "r2", "signedAt": "2026-04-01T00:00:00Z"}, self.op1)
        self.assertTrue(SG.verify(after, s)[1].startswith("RETIRED_KEY"))
        undated = SG.sign({"record": "r0"}, self.op1); undated.pop("signedAt")
        self.assertFalse(SG.verify(undated, s)[0])                                             # an undated signature by a retired key fails closed
        self.assertEqual(SG.verify(SG.sign({"record": "r3", "signedAt": "2026-04-01T00:00:00Z"}, self.op2), s)[0], True)
        self.assertTrue(SG.verify(SG.sign({"record": "r4", "signedAt": "2025-12-01T00:00:00Z"}, self.op2), s)[1].startswith("SIGNED_BEFORE_THE_KEY_WAS_ADDED"))

    def test_cu02_revocation_refuses_everything_and_re_attestation_restores_what_was_re_verified(self):
        CU.append(self.reg, "ADD", SG.key_id(self.op2[1]), self.root, public_key=self.op2[1], at="2026-03-01T00:00:00Z")
        old = SG.sign({"record": "evidence", "signedAt": "2026-03-02T00:00:00Z"}, self.op2)
        self.assertTrue(SG.verify(old, self.signers())[0])
        CU.append(self.reg, "REVOKE", SG.key_id(self.op2[1]), self.root, at="2026-05-01T00:00:00Z", reason="key compromised")
        self.assertTrue(SG.verify(old, self.signers())[1].startswith("REVOKED_KEY"))            # even what it signed BEFORE revocation
        CU.append(self.reg, "ADD", SG.key_id(self.op3[1]), self.root, public_key=self.op3[1], at="2026-05-01T00:00:00Z")
        again = CU.reattest(old, self.signers(), self.op3)
        self.assertEqual(SG.verify(again, self.signers())[0], True)
        self.assertEqual(again["reattestation"]["previousSignature"]["keyId"], SG.key_id(self.op2[1]))   # history kept, not trusted

    def test_cu03_the_registry_itself_cannot_be_forged(self):
        CU.append(self.reg, "ADD", SG.key_id(self.op2[1]), self.root, public_key=self.op2[1], at="2026-03-01T00:00:00Z")
        CU.append(self.reg, "REVOKE", SG.key_id(self.op2[1]), self.root, at="2026-05-01T00:00:00Z")
        pin = {"rootKeyId": SG.key_id(self.root[1]), "head": {k: v for k, v in CU.state(self.reg)[1].items() if k != "rootKeyId"}}
        altered = copy.deepcopy(self.reg); altered["events"][2]["op"] = "RETIRE"
        foreign = copy.deepcopy(self.reg); foreign["events"].append(SG.sign({"seq": 4, "prev": CU._h(foreign["events"][-1]), "op": "ADD", "keyId": SG.key_id(self.op3[1]), "publicKey": self.op3[1], "at": "2026-06-01T00:00:00Z", "reason": "", "signedAt": "2026-06-01T00:00:00Z"}, self.op1))
        reordered = copy.deepcopy(self.reg); reordered["events"][1], reordered["events"][2] = reordered["events"][2], reordered["events"][1]
        truncated = copy.deepcopy(self.reg); truncated["events"].pop()                          # the REVOKE removed: op2 would live again
        cases = [("an altered event", altered, None, "EVENT_3_NOT_SIGNED_BY_THE_ROOT"), ("an event signed by an evidence key", foreign, None, "EVENT_4_NOT_SIGNED_BY_THE_ROOT"),
                 ("a reordered chain", reordered, None, "CUSTODY_CHAIN_BROKEN"), ("the newest event removed, head pinned", truncated, pin, "CUSTODY_HEAD_NOT_THE_PINNED_HEAD"),
                 ("another root", CU.new_registry(self.op1[1]), pin, "ROOT_NOT_THE_PINNED_KEY")]
        for name, reg, p, code in cases:
            with self.subTest(name):
                with self.assertRaisesRegex(CU.CustodyError, code):
                    CU.state(reg, p)
        self.assertEqual(self.signers(truncated)[SG.key_id(self.op2[1])]["status"], "ACTIVE")     # WITHOUT a pinned head, truncation is invisible (stated limit)

    def test_cu04_the_real_registry_is_a_custody_chain_under_its_pinned_root(self):
        with open(os.path.join(ROOT, "evidence", "EVIDENCE-SIGNERS.json")) as f:
            reg = json.load(f)
        self.assertEqual(reg.get("version"), 2)
        signers, head = CU.state(reg, {"rootKeyId": reg["root"]["keyId"]})
        self.assertEqual(signers["EVK-339e842555d2e427"]["status"], "ACTIVE")
        from umbrella.lab.assurance import graph as G
        self.assertEqual(G.build(ROOT)["unauthenticated"], [])

    def test_cu05_root_rotation_keeps_the_genesis_anchor(self):
        r1 = keypair()
        CU.rotate_root(self.reg, self.root, r1, at="2026-06-01T00:00:00Z", reason="scheduled rotation")
        CU.append(self.reg, "ADD", SG.key_id(self.op2[1]), r1, public_key=self.op2[1], at="2026-06-02T00:00:00Z")   # signed by the NEW root
        signers, head = CU.state(self.reg, {"rootKeyId": SG.key_id(self.root[1])})                  # pinned to the GENESIS root
        self.assertEqual((head["rootKeyId"], head["currentRootKeyId"]), (SG.key_id(self.root[1]), SG.key_id(r1[1])))
        self.assertEqual(signers[SG.key_id(self.op2[1])]["status"], "ACTIVE")

    def test_cu06_after_rotation_the_old_root_signs_nothing_and_never_returns(self):
        r1 = keypair()
        CU.rotate_root(self.reg, self.root, r1, at="2026-06-01T00:00:00Z")
        late = copy.deepcopy(self.reg)
        CU.append(late, "ADD", SG.key_id(self.op2[1]), self.root, public_key=self.op2[1], at="2026-06-02T00:00:00Z")   # the OLD root
        with self.assertRaisesRegex(CU.CustodyError, "EVENT_3_NOT_SIGNED_BY_THE_ROOT"):
            CU.state(late)
        back = copy.deepcopy(self.reg)
        CU.rotate_root(back, r1, self.root, at="2026-07-01T00:00:00Z")                                  # handing custody back
        with self.assertRaisesRegex(CU.CustodyError, "FORMER_ROOT_RETURNS"):
            CU.state(back)

    def test_cu07_a_rotation_without_proof_of_possession_is_refused(self):
        r1, stranger = keypair(), keypair()
        CU.rotate_root(self.reg, self.root, (stranger[0], r1[1]), at="2026-06-01T00:00:00Z")       # the proof is made by a key that is not the new root
        with self.assertRaisesRegex(CU.CustodyError, "ROOT_ROTATION_WITHOUT_PROOF_OF_POSSESSION"):
            CU.state(self.reg)

    def test_cu08_a_seen_head_refuses_forks_and_truncation_but_allows_growth(self):
        r1 = keypair()
        CU.rotate_root(self.reg, self.root, r1, at="2026-06-01T00:00:00Z")
        seen = {k: v for k, v in CU.state(self.reg)[1].items() if k in ("count", "head")}
        grown = copy.deepcopy(self.reg)
        CU.append(grown, "ADD", SG.key_id(self.op2[1]), r1, public_key=self.op2[1], at="2026-06-02T00:00:00Z")
        try:
            self.assertEqual(CU.state(grown, {"head": seen})[1]["count"], 3)                       # growth extends the seen head
        except CU.CustodyError as e:
            self.fail("legitimate growth of the chain was refused: %s" % e)
        fork = CU.new_registry(self.root[1])                                                        # the OLD root rewrites history without the rotation
        CU.append(fork, "ADD", SG.key_id(self.op1[1]), self.root, public_key=self.op1[1], at="2026-01-01T00:00:00Z", reason="first evidence key")
        CU.append(fork, "ADD", SG.key_id(self.op3[1]), self.root, public_key=self.op3[1], at="2026-06-01T00:00:00Z", reason="attacker's key")
        self.assertIn(SG.key_id(self.op3[1]), CU.state(fork)[0])                                    # WITHOUT a seen head a fork is invisible (stated)
        with self.assertRaisesRegex(CU.CustodyError, "CUSTODY_HEAD_NOT_THE_PINNED_HEAD"):
            CU.state(fork, {"head": seen})


if __name__ == "__main__":
    unittest.main()
