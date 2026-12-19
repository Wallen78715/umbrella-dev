"""UMBRELLA 2 LAB -- MISSION COMPILER. Intent compiles to a validated graph or is refused before execution with the
exact finding; a READ_ONLY graph never contains a write route; grants come only from the compiled policy; execution runs
only a compiled, unchanged graph under the unchanged policy, through the microkernel, recorded causally."""
import copy
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab.microkernel.kernel import Microkernel  # noqa: E402
from umbrella.lab.missions import compiler as MC  # noqa: E402
from umbrella.lab.policy import compiler as PC  # noqa: E402
from umbrella.lab.temporal.engine import CausalGraph, FlightRecorder  # noqa: E402

T0 = 1_000_000.0
POLICY = {"version": "P9", "rules": [{"id": "captain-reads", "principal": "CAPTAIN", "may": ["read"], "mayNot": [], "resources": [], "purposes": ["audit"]},
                                     {"id": "captain-writes-log", "principal": "CAPTAIN", "may": ["write"], "resources": ["log"], "purposes": ["audit"]},
                                     {"id": "captain-never-wipes", "principal": "CAPTAIN", "may": [], "mayNot": ["write"], "resources": ["wipe"]}]}
REGISTRY = {"status": {"peer": "P", "action": "read", "reversibility": "READ_ONLY", "version": "1", "verifiedUntil": T0 + 100},
            "summary": {"peer": "P", "action": "read", "reversibility": "READ_ONLY", "version": "1", "dependsOn": ["status"], "verifiedUntil": T0 + 100},
            "log": {"peer": "P", "action": "write", "reversibility": "COMPENSATABLE", "compensation": "delete the entry", "sideEffects": "PRODUCT_STATE", "version": "1"},
            "wipe": {"peer": "P", "action": "write", "reversibility": "IRREVERSIBLE", "sideEffects": "PRODUCT_STATE", "version": "1"},
            "child": {"peer": "P", "action": "read", "reversibility": "READ_ONLY", "dataClass": "CHILD", "version": "1"},
            "old": {"peer": "P", "action": "read", "reversibility": "READ_ONLY", "version": "0.9"},
            "gone": {"peer": "P", "action": "read", "reversibility": "READ_ONLY", "available": False, "version": "1"}}


def peer(action, resource, purpose):
    return {"result": "%s %s" % (action, resource), "sideEffects": "PRODUCT_STATE" if action == "write" else "NONE"}


class Missions(unittest.TestCase):
    def setUp(self):
        self.g = PC.compile_policy(POLICY)
        self.k = Microkernel(); self.k.register_identity("CAPTAIN", "pk"); self.k.register_identity("P", "pk", handler=peer)
        caps = [{"name": n, "action": c["action"], "purpose": "audit", "sideEffects": c.get("sideEffects", "NONE")} for n, c in REGISTRY.items()]
        for gr in MC.grants_from_policy(self.g, "CAPTAIN", caps, T0):
            self.k.authority.issue(gr)

    def intent(self, needs, mtype="READ_ONLY", **kw):
        return dict({"purpose": "audit", "type": mtype, "requester": "CAPTAIN", "needs": needs}, **kw)

    def test_m01_intent_compiles_executes_and_is_recorded_causally(self):
        graph = MC.compile_mission(self.intent(["summary", "status"]), REGISTRY, self.g, T0)
        self.assertTrue(graph["executable"] and graph["findings"] == [])
        causal, rec = CausalGraph(), FlightRecorder()
        out = MC.execute(graph, self.k, self.g, T0, causal, rec)
        self.assertEqual((out["state"], [r["step"] for r in out["results"]]), ("SUCCEEDED", ["s1", "s0"]))     # status before summary
        self.assertEqual(len([n for n in causal.nodes.values() if n["kind"] == "EVIDENCE"]), 2)
        self.assertTrue(rec.verify() and len(rec.records) == 2)
        self.assertIn("COMMAND", [causal.nodes[c]["kind"] for c in causal.why(next(n for n, v in causal.nodes.items() if v["kind"] == "EVIDENCE"))])

    def test_m02_unsafe_graphs_are_refused_before_execution_with_the_finding(self):
        cases = [("missing capability", ["nope"], "READ_ONLY", {}, "MISSING_CAPABILITY"),
                 ("illegal authority", ["log"], "STATE_CHANGING", {"purpose": "marketing"}, "ILLEGAL_AUTHORITY"),
                 ("irreversible without compensation", ["wipe"], "STATE_CHANGING", {}, "IRREVERSIBLE_WITHOUT_COMPENSATION"),
                 ("unavailable peer", ["gone"], "READ_ONLY", {}, "UNAVAILABLE_PEER"),
                 ("privacy violation", ["child"], "READ_ONLY", {}, "PRIVACY_VIOLATION"),
                 ("unsupported version", ["old"], "READ_ONLY", {"supported": {"old": {"1"}}}, "UNSUPPORTED_VERSION"),
                 ("type violation", ["log"], "READ_ONLY", {}, "TYPE_VIOLATION")]
        for name, needs, mtype, extra, code in cases:
            with self.subTest(name):
                intent = self.intent(needs, mtype, purpose=extra.get("purpose", "audit"))
                graph = MC.compile_mission(intent, REGISTRY, self.g, T0, supported_versions=extra.get("supported"))
                self.assertFalse(graph["executable"])
                self.assertIn(code, [f["code"] for f in graph["findings"]])
                self.assertEqual(MC.execute(graph, self.k, self.g, T0)["state"], "REFUSED")
        stale = MC.compile_mission(self.intent(["status"]), REGISTRY, self.g, T0 + 100)
        self.assertIn("STALE_DEPENDENCY", [f["code"] for f in stale["findings"]])
        reg = copy.deepcopy(REGISTRY); reg["status"]["dependsOn"] = ["summary"]
        self.assertIn("CYCLE", [f["code"] for f in MC.compile_mission(self.intent(["status", "summary"]), reg, self.g, T0)["findings"]])

    def test_m03_a_read_only_graph_never_contains_a_write_route(self):
        graph = MC.compile_mission(self.intent(["status", "log"]), REGISTRY, self.g, T0)
        self.assertEqual([s["capability"] for s in graph["steps"]], ["status"])                   # the write was never placed
        self.assertTrue(any(f["code"] == "TYPE_VIOLATION" for f in graph["findings"]))

    def test_m04_grants_come_only_from_the_policy(self):
        caps = [{"name": "log", "action": "write", "purpose": "audit"}, {"name": "status", "action": "write", "purpose": "audit"}, {"name": "status", "action": "read", "purpose": "audit"}]
        gs = MC.grants_from_policy(self.g, "CAPTAIN", caps, T0)
        self.assertEqual(sorted((g.action, g.resource) for g in gs), [("read", "status"), ("write", "log")])        # no rule permits writing status: no grant
        self.assertTrue(all(g.conditions["policyDigest"] == self.g.digest for g in gs))

    def test_m05_only_the_compiled_unchanged_graph_runs_under_the_unchanged_policy(self):
        graph = MC.compile_mission(self.intent(["status"]), REGISTRY, self.g, T0)
        tampered = copy.deepcopy(graph); tampered["steps"][0]["action"] = "write"
        r = MC.execute(tampered, self.k, self.g, T0)
        self.assertEqual(r["state"], "REFUSED", "a tampered graph was executed")
        self.assertTrue(r.get("why", "").startswith("GRAPH_DIGEST_MISMATCH"))
        refused = MC.compile_mission(self.intent(["wipe"], "STATE_CHANGING"), REGISTRY, self.g, T0)
        forced = copy.deepcopy(refused); forced["executable"] = True; forced["state"] = "COMPILED"; forced["findings"] = []
        self.assertTrue(MC.execute(forced, self.k, self.g, T0)["why"].startswith("GRAPH_DIGEST_MISMATCH"))            # a forced flag changes the digest
        other = PC.compile_policy(dict(POLICY, version="P10"))
        self.assertEqual(MC.execute(graph, self.k, other, T0)["why"], "POLICY_CHANGED_SINCE_COMPILATION")

    def test_m06_execution_stops_at_the_first_non_result(self):
        def crash_status(action, resource, purpose):
            if resource == "status":
                raise RuntimeError("peer down")
            return peer(action, resource, purpose)
        self.k.register_identity("P", "pk", handler=crash_status)
        graph = MC.compile_mission(self.intent(["summary", "status"]), REGISTRY, self.g, T0)
        out = MC.execute(graph, self.k, self.g, T0)
        self.assertEqual((out["state"], out.get("abortedAt"), out.get("path"), len(out["results"])), ("FAILED", "s1", "abort", 1))   # summary never ran

    def test_m07_a_degraded_read_only_mission_keeps_honest_answers_and_never_claims_success(self):
        def flaky(action, resource, purpose):
            if resource == "status":
                raise RuntimeError("peer down")
            return peer(action, resource, purpose)
        self.k.register_identity("P", "pk", handler=flaky)
        reg = copy.deepcopy(REGISTRY); reg["extra"] = {"peer": "P", "action": "read", "reversibility": "READ_ONLY", "version": "1"}
        for gr in MC.grants_from_policy(self.g, "CAPTAIN", [{"name": "extra", "action": "read", "purpose": "audit"}], T0):
            self.k.authority.issue(gr)
        graph = MC.compile_mission(self.intent(["summary", "status", "extra"], degraded=True), reg, self.g, T0)
        out = MC.execute(graph, self.k, self.g, T0)
        states = {r["step"]: r["state"] for r in out["results"]}
        self.assertEqual((out["state"], out["path"]), ("PARTIALLY_SUCCEEDED", "degraded"))
        self.assertEqual((states["s1"], states["s0"], states["s2"]), ("FAILED", "SKIPPED", "RESULT"))    # summary depends on status: skipped; extra: answered
        writes = MC.compile_mission(self.intent(["log"], "STATE_CHANGING", degraded=True), reg, self.g, T0)
        self.k.register_identity("P", "pk", handler=lambda a, r, p: (_ for _ in ()).throw(RuntimeError("down")))
        self.assertEqual(MC.execute(writes, self.k, self.g, T0)["path"], "abort")                          # a state-changing mission never degrades


if __name__ == "__main__":
    unittest.main()
