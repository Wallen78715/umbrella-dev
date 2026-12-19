"""SIGNED EVIDENCE: a record verifies only if signed by a registered key over its exact content; unsigned, unknown-key,
altered and re-signed-by-a-stranger records are refused; the assurance graph counts only authenticated records; the tag
guard refuses a forged green clean-room record."""
import copy
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "scripts"))
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from umbrella.lab.attest import signing as SG  # noqa: E402
import tag_candidate as TG  # noqa: E402


def key():
    k = Ed25519PrivateKey.generate()
    return k, k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


class Signing(unittest.TestCase):
    def setUp(self):
        self.k, self.pub = key(); self.signers = {SG.key_id(self.pub): {"publicKey": self.pub, "status": "ACTIVE"}}
        self.rec = SG.sign({"record": "x", "counts": {"KILLED": 3}}, (self.k, self.pub))

    def test_sg01_only_a_registered_key_over_the_exact_content_verifies(self):
        self.assertEqual(SG.verify(self.rec, self.signers), (True, SG.key_id(self.pub)))
        self.assertEqual(SG.verify({"record": "x"}, self.signers), (False, "UNSIGNED"))
        altered = copy.deepcopy(self.rec); altered["counts"]["KILLED"] = 4
        self.assertTrue(SG.verify(altered, self.signers)[1].startswith("BAD_SIGNATURE"))
        s, spub = key()
        self.assertTrue(SG.verify(SG.sign({"record": "x"}, (s, spub)), self.signers)[1].startswith("UNKNOWN_SIGNER"))
        self.assertEqual(SG.sign({"record": "x"}, (None, None))["signature"]["state"], "UNSIGNED")

    def test_sg02_the_committed_evidence_is_authenticated(self):
        from umbrella.lab.assurance import graph as G
        self.assertEqual(G.build(ROOT)["unauthenticated"], [])

    def test_sg03_the_tag_guard_refuses_a_forged_green_clean_room_record(self):
        green = {"identity": {"matches": True}, "gate": {"suiteWithoutArtefacts": {"exit": 0}, "labFaults": {"exit": 0}}, "portability": {"x": {"exit": 0}}}
        self.assertIn("CLEAN_ROOM_RECORD_UNAUTHENTICATED", TG.decide(green, "h", [], [], False, True, room_authentic=False))
        self.assertEqual(TG.decide(green, "h", [], [], False, True, room_authentic=True), [])

    def test_sg04_an_altered_inherited_record_is_refused(self):
        """The inherited Track 2 record is authenticated by its hash at the candidate tag: a copy with one verdict changed is refused."""
        import json, shutil, tempfile
        from umbrella.lab.assurance import graph as G
        d = tempfile.mkdtemp(prefix="sg04-"); self.addCleanup(shutil.rmtree, d, True)
        with open(os.path.join(ROOT, "evidence", "mutation-results.json")) as f:
            rec = json.load(f)
        rec["mutants"][0]["verdict"] = "KILLED" if rec["mutants"][0].get("verdict") != "KILLED" else "SURVIVED"
        p = os.path.join(d, "mutation-results.json")
        with open(p, "w") as f:
            json.dump(rec, f)
        self.assertIn({"record": "mutation-results.json", "why": "INHERITED_RECORD_DOES_NOT_MATCH_THE_TAG"}, G.build(ROOT, fault_records=[p])["unauthenticated"])
        self.assertEqual(G.build(ROOT, fault_records=[os.path.join(ROOT, "evidence", "mutation-results.json")])["unauthenticated"], [])


if __name__ == "__main__":
    unittest.main()
