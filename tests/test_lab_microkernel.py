"""UMBRELLA 2 LAB -- FEDERATION MICROKERNEL. Properties: authority is non-transitive; delegation is bounded by depth,
purpose and lifetime and dies with its parent; time is first-class in every verdict; a READ_ONLY mission is physically
incapable of a write; side effects are declared and checked; illegal lifecycle transitions are rejected; evidence is
content-addressed and tamper-evident; an authorization cache can never outlive a revocation because there is none."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab.microkernel.calculus import Authority, Grant  # noqa: E402
from umbrella.lab.microkernel.kernel import IllegalTransition, Microkernel  # noqa: E402

T0 = 1_000_000.0


def peer_ok(action, resource, purpose):
    return {"result": "%s %s for %s" % (action, resource, purpose), "sideEffects": "NONE"}


def peer_writes(action, resource, purpose):
    return {"result": "wrote", "sideEffects": "PRODUCT_STATE"}


class Calculus(unittest.TestCase):
    def setUp(self):
        self.a = Authority()
        self.ab = self.a.issue(Grant("A", "read", "r1", ["audit"], until=T0 + 100, delegable_depth=1))
        self.bc = self.a.issue(Grant("B", "read", "r1", ["audit"], until=T0 + 100, delegable_depth=1))

    def test_k01_authority_is_non_transitive(self):
        """A->B and B->C never yield A->C: only direct grants are evaluated."""
        self.assertTrue(self.a.permits("A", "read", "r1", "audit", T0)["permitted"])
        self.assertTrue(self.a.permits("B", "read", "r1", "audit", T0)["permitted"])
        v = self.a.permits("C", "read", "r1", "audit", T0)
        self.assertFalse(v["permitted"])
        self.assertIn("NO_DIRECT_GRANT", v["why"][0])

    def test_k02_delegation_is_explicit_bounded_and_dies_with_its_parent(self):
        d = self.a.delegate(self.ab.id, "C", now=T0)
        self.assertTrue(self.a.permits("C", "read", "r1", "audit", T0)["permitted"])
        with self.assertRaises(PermissionError):
            self.a.delegate(d.id, "D", now=T0)                                # depth exhausted
        with self.assertRaises(PermissionError):
            self.a.delegate(self.ab.id, "E", purposes=["audit", "export"], now=T0)   # purpose widened
        with self.assertRaises(PermissionError):
            self.a.delegate(self.ab.id, "E", until=T0 + 1000, now=T0)        # lifetime extended
        self.assertEqual(self.a.revoke(self.ab.id), 2)                         # parent + derivative
        self.assertFalse(self.a.permits("C", "read", "r1", "audit", T0)["permitted"])
        self.assertFalse(self.a.permits("A", "read", "r1", "audit", T0)["permitted"])

    def test_k03_purpose_conditions_and_time_are_enforced(self):
        self.assertFalse(self.a.permits("A", "read", "r1", "export", T0)["permitted"])           # purpose limitation
        g = self.a.issue(Grant("A", "read", "r2", ["audit"], conditions={"mode": "TEST"}))
        self.assertFalse(self.a.permits("A", "read", "r2", "audit", T0, {"mode": "LIVE"})["permitted"])
        self.assertTrue(self.a.permits("A", "read", "r2", "audit", T0, {"mode": "TEST"})["permitted"])
        v = self.a.permits("A", "read", "r1", "audit", T0 + 100)
        self.assertFalse(v["permitted"], "an expired grant still permits")
        self.assertTrue(any(str(w).endswith(": EXPIRED") for w in v["why"]), v["why"])
        later = self.a.issue(Grant("A", "read", "r9", ["audit"], not_before=T0 + 50))
        v = self.a.permits("A", "read", "r9", "audit", T0)
        self.assertFalse(v["permitted"], "a grant permits before it is valid")                               # found by the automatic mutant generator
        self.assertTrue(any(str(w).endswith(": NOT_YET_VALID") for w in v["why"]), v["why"])
        self.assertTrue(self.a.permits("A", "read", "r9", "audit", T0 + 60)["permitted"])
        m = self.a.issue(Grant("A", "read", "r3", ["audit"], mission="M1"))
        self.assertEqual(self.a.permits("A", "read", "r3", "audit", T0, missions={"M1": "RUNNING"})["temporal"], "VALID_DURING_MISSION")
        self.assertFalse(self.a.permits("A", "read", "r3", "audit", T0, missions={"M1": "SUCCEEDED"})["permitted"])
        d = self.a.issue(Grant("A", "write", "r1", ["repair"], decision="FR-1"))
        self.assertEqual(self.a.permits("A", "write", "r1", "repair", T0, decisions={"FR-1": "CURRENT"})["temporal"], "VALID_UNTIL_DECISION")
        self.assertFalse(self.a.permits("A", "write", "r1", "repair", T0, decisions={"FR-1": "SUPERSEDED"})["permitted"])
        new = self.a.supersede(self.ab.id, Grant("A", "read", "r1", ["audit"], until=T0 + 50))
        self.assertEqual(self.a.permits("A", "read", "r1", "audit", T0)["grant"], new.id)
        self.assertNotEqual(self.a.permits("A", "read", "r1", "audit", T0)["grant"], self.ab.id)

    def test_k04_no_cache_means_no_stale_authorization(self):
        """The same call after a revocation gets a fresh verdict; nothing remembered the old one."""
        self.assertTrue(self.a.permits("A", "read", "r1", "audit", T0)["permitted"])
        self.a.revoke(self.ab.id)
        self.assertFalse(self.a.permits("A", "read", "r1", "audit", T0)["permitted"])


class Kernel(unittest.TestCase):
    def setUp(self):
        self.k = Microkernel()
        self.k.register_identity("A", "pkA")
        self.k.register_identity("P", "pkP", handler=peer_ok)
        self.k.register_identity("W", "pkW", handler=peer_writes)
        self.k.authority.issue(Grant("A", "read", "status", ["audit"], until=T0 + 100))
        self.k.authority.issue(Grant("A", "write", "status", ["repair"], side_effects="PRODUCT_STATE"))

    def run_step(self, mtype, step, ctx=None):
        mid = "M-" + mtype
        self.k.prepare(mid, mtype, "A", [step]); self.k.transition(mid, "AUTHORIZED"); self.k.transition(mid, "RUNNING")
        return self.k.route(mid, step, now=T0, context=ctx or {})

    def test_k05_read_only_mission_is_physically_incapable_of_a_write(self):
        r = self.run_step("READ_ONLY", {"who": "A", "action": "write", "resource": "status", "purpose": "repair", "peer": "W"})
        self.assertEqual(r["state"], "REFUSED")
        self.assertIn("MISSION_TYPE_FORBIDS_ACTION", r["why"])
        self.assertNotIn("verdict", r)                                         # authority was never even consulted

    def test_k06_the_round_trip_records_content_addressed_evidence(self):
        r = self.run_step("READ_ONLY", {"who": "A", "action": "read", "resource": "status", "purpose": "audit", "peer": "P"})
        self.assertEqual((r["state"], r["verdict"]["temporal"]), ("RESULT", "VALID_NOW"))
        self.assertTrue(self.k.evidence_ok(r["evidence"]))
        self.k.evidence[r["evidence"]] = b"tampered"
        self.assertFalse(self.k.evidence_ok(r["evidence"]))

    def test_k07_side_effects_are_declared_and_checked(self):
        r = self.run_step("STATE_CHANGING", {"who": "A", "action": "read", "resource": "status", "purpose": "audit", "peer": "W"})
        self.assertEqual(r["state"], "FAILED")
        self.assertIn("SIDE_EFFECT_VIOLATION", r["why"])                        # declared NONE, the peer wrote

    def test_k08_unknown_identity_and_unauthorized_purpose_are_refused_and_logged(self):
        r = self.run_step("READ_ONLY", {"who": "X", "action": "read", "resource": "status", "purpose": "audit", "peer": "P"})
        self.assertEqual(r["why"], "UNKNOWN_IDENTITY")
        r = self.run_step("ADVISORY", {"who": "A", "action": "read", "resource": "status", "purpose": "export", "peer": "P"})
        self.assertIn("AUTHORITY_DENIED", r["why"])
        self.assertEqual(len(self.k.log), 2)

    def test_k09_illegal_lifecycle_transitions_are_rejected(self):
        self.k.prepare("M9", "READ_ONLY", "A", [])
        with self.assertRaises(IllegalTransition):
            self.k.transition("M9", "RUNNING")                                 # PREPARED -> RUNNING skips AUTHORIZED
        self.k.transition("M9", "AUTHORIZED"); self.k.transition("M9", "RUNNING"); self.k.transition("M9", "SUCCEEDED")
        with self.assertRaises(IllegalTransition):
            self.k.transition("M9", "RUNNING")                                 # terminal states are terminal
        self.assertEqual(self.k.missions["M9"]["history"], ["PREPARED", "AUTHORIZED", "RUNNING", "SUCCEEDED"])
        step = {"who": "A", "action": "read", "resource": "status", "purpose": "audit", "peer": "P"}
        self.assertIn("MISSION_NOT_RUNNING", self.k.route("M9", step, now=T0)["why"])   # no routing outside RUNNING

    def test_k10_a_timeout_is_outcome_unknown_not_failure_not_success(self):
        def hangs(action, resource, purpose):
            raise TimeoutError()
        self.k.register_identity("H", "pkH", handler=hangs)
        r = self.run_step("READ_ONLY", {"who": "A", "action": "read", "resource": "status", "purpose": "audit", "peer": "H"})
        self.assertEqual(r["state"], "OUTCOME_UNKNOWN")


if __name__ == "__main__":
    unittest.main()
