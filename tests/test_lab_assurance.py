"""UMBRELLA 2 LAB -- ASSURANCE GRAPH. Assurance is dimensions, never a score; a claim whose evidence disappears leaves
every human-facing surface; evidence about old code makes a claim stale; a re-check with current content supersedes."""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab.assurance import graph as G  # noqa: E402


class Assurance(unittest.TestCase):
    def setUp(self):
        self.g = G.build(ROOT)

    def test_as01_dimensions_never_a_score_and_weak_means_a_named_dimension(self):
        for c in self.g["claims"].values():
            self.assertTrue(set(c["weak"]) <= set(c["dimensions"]))
            self.assertNotIn("score", c)
        self.assertFalse(any("score" in k.lower() for c in self.g["claims"].values() for k in list(c) + list(c["dimensions"])))   # no score KEY anywhere
        self.assertTrue(all(c["dimensions"]["plantedFaults"] >= c["dimensions"]["killed"] for c in self.g["claims"].values()))

    def test_as02_no_zombie_claims_on_human_facing_surfaces(self):
        hf = G.human_facing(self.g)
        self.assertTrue(hf)
        self.assertTrue(all(self.g["claims"][t]["dimensions"]["evidencePresent"] and not self.g["claims"][t]["stale"] for t in hf))
        gone = G.build(ROOT, fault_records=[])                                      # every evidence record disappears
        self.assertEqual(G.human_facing(gone), {})                                    # and every claim disappears with it

    def test_as03_evidence_about_old_code_is_stale_and_a_current_recheck_supersedes(self):
        d = tempfile.mkdtemp(prefix="asg-"); self.addCleanup(shutil.rmtree, d, True)
        old = os.path.join(d, "old.json"); new = os.path.join(d, "new.json")
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives import serialization
        from umbrella.lab.attest import signing as SG
        k = Ed25519PrivateKey.generate(); pub = k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
        signers = dict(SG.registry(ROOT)); signers[SG.key_id(pub)] = {"publicKey": pub, "status": "ACTIVE"}   # this test's own key
        with open(os.path.join(ROOT, "umbrella", "paths.py")) as f:
            current = hashlib.sha256(f.read().encode()).hexdigest()
        owner = "test_integrity.Stability.test_it04_no_machine_bound_path_in_the_code"
        with open(old, "w") as f:
            json.dump(SG.sign({"at": "2026-09-26T00:00:00Z", "mutants": [{"name": "PT01", "file": "umbrella/paths.py", "owner": owner, "verdict": "KILLED", "fileSha256": "0" * 64}]}, (k, pub)), f)
        self.assertIn(owner, G.build(ROOT, fault_records=[old], signers=signers)["staleClaims"])
        with open(new, "w") as f:
            json.dump(SG.sign({"at": "2026-09-28T00:00:00Z", "mutants": [{"name": "PT01", "file": "umbrella/paths.py", "owner": owner, "verdict": "KILLED", "fileSha256": current}]}, (k, pub)), f)
        self.assertNotIn(owner, G.build(ROOT, fault_records=[old, new], signers=signers)["staleClaims"])

    def test_as05_the_real_line_has_no_stale_claims(self):
        """A REPOSITORY-STATE check, kept apart from the code checks: planted-fault controls must not depend on whether the
        evidence has been refreshed yet (the fault run is what refreshes it)."""
        self.assertEqual(self.g["staleClaims"], [])

    def test_as04_the_weakest_query_names_dimensions(self):
        w = G.weakest(self.g, 3)
        self.assertEqual(len(w), 3)
        self.assertTrue(all(x["weak"] for x in w))


if __name__ == "__main__":
    unittest.main()
