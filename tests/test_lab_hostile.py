"""THE HOSTILE INSTRUMENT DRIVES EVERY GRADUATION CANDIDATE. The findings table is pinned: every campaign ends with no
finding, except the one ACKNOWLEDGED limitation (a forged KILLED record with a correct file hash is accepted: evidence
records are trusted by content, not authenticated). A new finding, or that limitation silently vanishing, fails."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab.assurance import graph as G  # noqa: E402
from umbrella.lab.composition import engine as _C  # noqa: E402,F401  (driven through the instrument)
from umbrella.lab.devices import bus as _B  # noqa: E402,F401
from umbrella.lab.federation import remote as _R  # noqa: E402,F401
from umbrella.lab.attest import custody as _CU  # noqa: E402,F401
from umbrella.lab.generators import hostile as H  # noqa: E402
from umbrella.lab.presentation import gate as _P  # noqa: E402,F401
from umbrella.lab.quarantine import engine as _Q  # noqa: E402,F401
from umbrella.lab.temporal import engine as _T  # noqa: E402,F401

ACKNOWLEDGED = {"custody": ["a retired key signs new evidence backdated before its retirement: ACCEPTED"]}   # retirement assumes the key is destroyed; a stolen key must be REVOKED


class Hostile(unittest.TestCase):
    def check(self, name, result):
        self.assertGreaterEqual(result["attacks"], 3)
        self.assertEqual(result["findings"], ACKNOWLEDGED.get(name, []), result["rows"])

    def test_hs01_compositions(self):
        self.check("compositions", H.compositions())

    def test_hs02_devices_and_saved_registries(self):
        self.check("devices", H.devices())

    def test_hs03_event_logs_and_causal_graphs(self):
        self.check("temporal", H.temporal())

    def test_hs04_adversarial_quarantine_artefacts(self):
        self.check("quarantine", H.quarantine())

    def test_hs05_presentation_overclaims(self):
        g = G.build(ROOT)
        cid = next(t for t, c in g["claims"].items() if c["dimensions"]["evidencePresent"] and not c["stale"])
        self.check("presentation", H.presentation(g, cid, 1_000_000.0))

    def test_hs06_forged_assurance_evidence(self):
        self.check("assurance", H.assurance(ROOT))

    def test_hs07_the_process_boundary(self):
        self.check("boundary", H.boundary())

    def test_hs08_key_custody(self):
        self.check("custody", H.custody())

    def test_hs09_the_proof_carrying_protocol_across_a_process_boundary(self):
        self.check("proof_boundary", H.proof_boundary())


if __name__ == "__main__":
    unittest.main()
