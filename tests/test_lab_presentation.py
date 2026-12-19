"""UMBRELLA 2 LAB -- WHAT GOES OUT NEXT. A statement is released only when wording, evidence, freshness, authority and
numbers all pass; every failing check is named; Captain may relay a verification only with attribution."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab.assurance import graph as G  # noqa: E402
from umbrella.lab.presentation import gate  # noqa: E402

T0 = 1_000_000.0
GRAPH = G.build(ROOT)
CLAIM = next(t for t, c in GRAPH["claims"].items() if c["dimensions"]["evidencePresent"] and not c["stale"])
NOEV = next(t for t, c in GRAPH["claims"].items() if not c["dimensions"]["evidencePresent"])


def stmt(**kw):
    base = {"text": "Captain reports the peer answered.", "claimId": CLAIM, "truthStatus": "OBSERVATION", "evidence": ["sha256:x"], "stamp": {"eventTime": T0 - 10, "observationTime": T0 - 5, "verifiedUntil": T0 + 100}}
    base.update(kw); return base


class Presentation(unittest.TestCase):
    def test_wg01_a_well_formed_statement_is_released(self):
        self.assertEqual(gate.check(stmt(), GRAPH, T0)["verdict"], "RELEASE")

    def test_wg02_every_failing_check_is_named(self):
        cases = [("wording", stmt(truthStatus="INFERENCE", text="This is verified and works."), "WORDING"),
                 ("no evidence", stmt(claimId=NOEV), "EVIDENCE"), ("unknown claim", stmt(claimId="nope"), "EVIDENCE"),
                 ("stale", stmt(stamp={"eventTime": T0 - 1000, "observationTime": T0 - 900, "verifiedUntil": T0 - 10}), "FRESHNESS"),
                 ("authority", stmt(truthStatus="DECISION", text="It is decided."), "AUTHORITY"),
                 ("relay without attribution", stmt(truthStatus="VERIFICATION", text="The artefact identity was verified."), "AUTHORITY"),
                 ("confidence number", stmt(text="We are 98% sure."), "WORDING: invented"), ("certified", stmt(text="The system is certified."), "WORDING: 'certified'"),
                 ("bad ontology", stmt(truthStatus="TRUTH"), "TRUTH_STATE")]
        for name, s, code in cases:
            with self.subTest(name):
                r = gate.check(s, GRAPH, T0)
                self.assertEqual(r["verdict"], "HOLD")
                self.assertTrue(any(h.startswith(code) for h in r["hold"]), r["hold"])
        r = gate.check(stmt(truthStatus="VERIFICATION", text="WHITEBOXX verified the artefact identity.", attributedTo="WHITEBOXX"), GRAPH, T0)
        self.assertEqual(r["verdict"], "RELEASE")                                                                  # relayed with attribution
        self.assertEqual(gate.check(stmt(truthStatus="DECISION", text="Approved."), GRAPH, T0, presenter="HUMAN")["verdict"], "RELEASE")


if __name__ == "__main__":
    unittest.main()
