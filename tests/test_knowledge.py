"""PORTFOLIO KNOWLEDGE battery: readiness only from evidence, a queue that never starts itself, questions answered
only from registry evidence, relationships only with evidence, opportunities only as advice."""
import unittest

import harness  # noqa: F401  -- puts the repository on sys.path, as for every battery
from umbrella.portfolio import registry as R, knowledge as K


def product(pid="P", **kw):
    m = R.new_manifest(pid, pid, "PRODUCT", maturity="PARTIAL")
    m.update(kw)
    return m


def observed(pid="S", blockers=()):
    m = R.new_manifest(pid, pid, "BRAIN", maturity="FUNCTIONAL")
    R.observe(m, "source", {"commit": "x"}, "intake")
    R.observe(m, "maturity", "FUNCTIONAL", "intake")
    R.observe(m, "recovery", "bundle", "sha256")
    m["blockers"] = list(blockers)
    return m


class Knowledge(unittest.TestCase):
    def test_k01_readiness_only_from_evidence(self):
        r = K.readiness(product(blockers=["ARTIFACT_MISSING: none here"]))
        self.assertEqual((r["recoverability"], r["tests"], r["external"]), ("BLOCKED", "UNKNOWN", "BLOCKED"))
        m = observed()
        self.assertEqual(K.readiness(m)["tests"], "UNKNOWN")                          # no reproduction recorded
        ok = {"S": {"runs": [{"returncode": 0}], "clean_after": True}}
        bad = {"S": {"runs": [{"returncode": 0}, {"returncode": 1}], "clean_after": True}}
        self.assertEqual(K.readiness(m, ok)["tests"], "READY")
        self.assertEqual(K.readiness(m, bad)["tests"], "NOT_READY")
        self.assertEqual(K.readiness(m, ok)["independent_assurance"], "NOT_READY")     # builder testing never is
        self.assertEqual(K.readiness(observed(blockers=["CAPABILITY_GAP: no voice"]))["technology"], "PARTIAL")
        self.assertEqual(K.readiness(observed(blockers=["CAPABILITY_GAP: no voice"]))["external"], "READY")

    def test_k02_the_queue_never_starts_itself_and_routes_by_blocker_class(self):
        import tempfile
        reg = R.Registry(tempfile.mkdtemp())
        reg.save(product("MISSING", blockers=["ARTIFACT_MISSING: none here"]))
        reg.save(observed("GAPPY", blockers=["CAPABILITY_GAP: g", "DOCUMENTATION: d", "UNKNOWN: u"]))
        reg.save(R.new_manifest("AI_LION_01", "L", "AGENT", maturity="ROLE_CANON_REQUIRED", maturity_class="UNKNOWN"))
        q = K.work_queue(reg, [{"project": "X", "item": "decide", "because": "open"}])
        self.assertEqual([i["project"] for i in q["external_blocker"]], ["MISSING"])
        self.assertEqual([i["item"][:4] for i in q["build"]], ["CAPA"])
        self.assertEqual([i["item"][:4] for i in q["repair"]], ["DOCU"])
        self.assertEqual(sorted(i["project"] for i in q["founder_decision"]), ["AI_LION_01", "GAPPY", "X"])
        self.assertTrue(all(i["status"] == "QUEUED" for g in q.values() for i in g))

    def test_k03_questions_are_answered_only_from_evidence(self):
        import tempfile
        reg = R.Registry(tempfile.mkdtemp())
        self.assertEqual(K.ask(reg, "what should I build next?")["answer"], "UNKNOWN")
        self.assertEqual(K.ask(reg, "what_is_connected")["answer"], "UNKNOWN")          # no matrix, no answer
        matrix = {"A": {"B": {"state": "CONNECTED", "evidence": "test t1"}, "C": {"state": "CONNECTED", "evidence": None},
                        "D": {"state": "CONTRACT_READY", "evidence": None}}}
        self.assertEqual(K.ask(reg, "what_is_connected", matrix)["answer"], ["A -> B"])

    def test_k04_relationships_and_opportunities_carry_their_evidence(self):
        import tempfile
        reg = R.Registry(tempfile.mkdtemp())
        m = observed("S")
        m["relationships"] = [{"type": "BRIDGES_TO", "target": "T", "evidence": "a test"},
                              {"type": "SHARES_UNIVERSE", "target": "U", "evidence": None}]
        reg.save(m)
        self.assertEqual([(r["type"], r["to"]) for r in K.relationships(reg)], [("BRIDGES_TO", "T")])
        for o in K.serendipity():
            self.assertEqual(o["state"], "ADVISORY")
            self.assertTrue(o["evidence"] and o["risk"] and o["cheapestPrototype"])


    def test_k05_approvals_are_derived_from_jobs_and_superseded_jobs_drop_out(self):
        import tempfile
        reg = R.Registry(tempfile.mkdtemp())
        jobs = [{"jobId": "J1", "project": "U", "gate": "distribute", "workClass": "document", "objective": "old kit",
                 "status": "SUPERSEDED"},
                {"jobId": "J2", "project": "U", "gate": "publish", "workClass": "repair", "objective": "page",
                 "status": "AWAITING_APPROVAL"},
                {"jobId": "J3", "project": "U", "gate": None, "workClass": "repair", "objective": "done",
                 "status": "CANDIDATE_READY"}]
        items = [i["item"] for i in K.work_queue(reg, [], jobs)["founder_decision"]]
        self.assertEqual(items, ["approve J2 (publish): page"])


    def test_k06_recovery_is_observed_never_assumed(self):
        import tempfile
        reg = R.Registry(tempfile.mkdtemp())
        reg.save(observed("HERE"))
        reg.save(product("AWAITED", blockers=["ARTIFACT_MISSING: not supplied"]))
        m = K.recovery_map(reg, {}, {"AWAITED": {"tag": "awaited-candidate-4"}}, {})
        self.assertEqual((m["HERE"]["artifactAvailable"], m["HERE"]["recovery"]), ("YES", "RECOVERABLE"))
        self.assertEqual((m["AWAITED"]["artifactAvailable"], m["AWAITED"]["recovery"]), ("NO", "NOT_RECOVERABLE_HERE"))
        self.assertEqual(m["AWAITED"]["canonicalCandidate"], "EXPECTED awaited-candidate-4 (not verified)")
        claimed = product("CLAIMED")
        claimed["recovery"] = {"value": "bundle somewhere", "class": "USER_STATED", "evidence": None}
        reg.save(claimed)
        self.assertEqual(K.recovery_map(reg)["CLAIMED"]["recovery"], "UNKNOWN")   # a stated recovery is not one


    def test_k07_experiment_maturity_needs_its_evidence(self):
        import os, sys
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
        import portfolio_experiments as X
        self.assertEqual(X.check(X.EXPERIMENTS), [])
        bad = [dict(X.EXPERIMENTS[0], maturity="X5_HOSTILE_TESTED"),
               dict(X.EXPERIMENTS[0], id="X-99", maturity="X7_PRODUCT_CAPABILITY", hostileEvidence=["x"]),
               dict(X.EXPERIMENTS[0], id="X-98", evidence=["evidence/does-not-exist.json"])]
        v = X.check(bad)
        self.assertEqual(len(v), 3, v)                                    # no hostile evidence, no Founder, no file


if __name__ == "__main__":
    unittest.main()
