"""TRACK 2 PHASE 9: evidence proves only its scope, only while fresh, and a consequential chain is complete and ordered."""
import time
import unittest

import harness  # noqa: F401
from umbrella.core import evidence as V

NOW = time.time()


def ev(**over):
    e = {"evidenceId": "EV-1", "source": "WHITEBOXX", "type": "HASH", "sha256": "ab" * 32, "generatedAt": NOW - 10,
         "subject": "review-package-a.zip", "scope": ["package.hash"], "validFor": None, "chain": [], "verifier": "WHITEBOXX 469293d",
         "location": "evidence/x.json", "historical": False}
    e.update(over)
    return e


def chain(kinds):
    out, prev = [], None
    for i, k in enumerate(kinds):
        out.append({"kind": k, "id": "L%d" % i, "refs": prev})
        prev = "L%d" % i
    return out


FULL = ["SOURCE", "CLAIM", "EVIDENCE", "VERIFICATION", "REASONING", "HUMAN_DECISION", "EXECUTION", "RESULT"]


class Evidence(unittest.TestCase):
    def test_ev01_a_hash_proves_the_hash_not_the_behaviour(self):
        self.assertEqual(V.use_as(ev(), "package.hash", NOW), [])
        why = V.use_as(ev(), "package.behaviour", NOW)                            # §018/§052
        self.assertTrue(why and why[0].startswith("SCOPE_EXCEEDED"), why)

    def test_ev02_history_is_never_presented_as_current(self):
        self.assertEqual(V.freshness(ev(), NOW + 10 ** 8), "TIMELESS")             # an immutable hash stays true
        cert = ev(type="CERTIFICATION", scope=["gate.pass"], validFor=3600, generatedAt=NOW - 7200)
        self.assertEqual(V.freshness(cert, NOW), "EXPIRED")
        why = V.use_as(cert, "gate.pass", NOW)
        self.assertTrue(why and why[0].startswith("NOT_CURRENT: EV-1 is EXPIRED"), why)
        self.assertEqual(V.use_as(cert, "gate.pass", NOW, need_current=False), [])   # usable AS history, labelled so
        self.assertEqual(V.freshness(ev(historical=True), NOW), "HISTORICAL")
        self.assertEqual(V.freshness(ev(generatedAt=None), NOW), "UNKNOWN")

    def test_ev03_a_consequential_chain_is_complete_ordered_and_linked(self):
        self.assertEqual(V.validate_chain(chain(FULL)), [])
        self.assertEqual(V.validate_chain(chain([k for k in FULL if k != "REASONING"])), [])      # reasoning optional
        self.assertIn("MISSING_LINK: HUMAN_DECISION", V.validate_chain(chain([k for k in FULL if k != "HUMAN_DECISION"])))
        swapped = FULL[:5] + ["EXECUTION", "HUMAN_DECISION", "RESULT"]
        self.assertTrue(any(w.startswith("OUT_OF_ORDER") for w in V.validate_chain(chain(swapped))))
        advice = [k if k != "HUMAN_DECISION" else "RECOMMENDATION" for k in FULL]
        why = V.validate_chain(chain(advice))
        self.assertIn("MISSING_LINK: HUMAN_DECISION", why)
        self.assertTrue(any(w.startswith("NOT_A_CHAIN_LINK") for w in why))
        broken = chain(FULL)
        broken[6]["refs"] = "L0"
        self.assertTrue(any(w.startswith("BROKEN_REFERENCE: L6") for w in V.validate_chain(broken)))


if __name__ == "__main__":
    unittest.main()
