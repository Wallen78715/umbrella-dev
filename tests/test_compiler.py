"""TRACK 2 PHASE 13a: a mission compiles to a validated plan before it runs; a dry run touches nothing."""
import unittest

import harness  # noqa: F401
from umbrella.core import authority as A, compiler as CP, kernel as K, mission as M, peers as P
from test_mission import envelope_for

G = [{"principal": "UMBRELLA", "action": "ask", "target": t, "capability": "act", "purpose": "mission"} for t in ("EXT_A", "EXT_B")]


def defn(steps, purpose="mission", mid="D1"):
    return {"id": mid, "purpose": purpose, "steps": steps}


class Compiler(unittest.TestCase):
    def setUp(self):
        self.k = K.Kernel(A.Authority(G))
        self.a, self.b = P.ExternalService("EXT_A", "act"), P.ExternalService("EXT_B", "act")
        self.k.register(self.a); self.k.register(self.b)

    def test_cp01_every_defect_of_a_plan_is_named_before_anything_runs(self):
        bad = defn([{"id": "a", "target": "EXT_A", "capability": "act", "consequential": True},                 # no degraded path
                    {"id": "b", "target": "EXT_B", "capability": "act", "dependsOn": ["c"]},
                    {"id": "c", "target": "EXT_B", "capability": "act", "dependsOn": ["b"]},                        # a cycle
                    {"id": "d", "target": "NOBODY", "capability": "act"},                                           # no capability
                    {"id": "e", "target": "EXT_A", "capability": "act", "dependsOn": ["zz"]}], purpose="marketing")  # no grant
        c = CP.compile_mission(bad, self.k)
        kinds = sorted({p.split(":")[0] for p in c["problems"]})
        self.assertEqual(kinds, ["CYCLE", "NO_AUTHORITY", "NO_DEGRADED_PATH", "NO_SUCH_CAPABILITY", "UNKNOWN_DEPENDENCY"])
        m, _ = CP.run_compiled(bad, self.k, envelope_for, M.Mission)
        self.assertIsNone(m)
        self.assertEqual((self.a.calls, self.b.calls), (0, 0))                         # an invalid plan never runs

    def test_cp02_a_dry_run_shows_everything_and_touches_nothing(self):
        good = defn([{"id": "check", "target": "EXT_A", "capability": "act"},
                     {"id": "pay", "target": "EXT_B", "capability": "act", "dependsOn": ["check"], "consequential": True,
                      "approval": True, "onUnavailable": "WAIT_FOR_HUMAN"}])
        trace_before = len(self.k.trace)
        d = CP.dry_run(good, self.k)
        self.assertEqual((d["label"], d["executed"], d["valid"]), ("SIMULATION / DRY RUN", False, True))
        self.assertEqual([p["route"] for p in d["plan"]], ["UMBRELLA -> EXT_A/act", "UMBRELLA -> EXT_B/act"])
        self.assertEqual(d["blockers"], ["APPROVAL_REQUIRED: pay"])
        self.assertEqual((self.a.calls, self.b.calls, len(self.k.trace)), (0, 0, trace_before))   # §085: no action
        m, c = CP.run_compiled(defn([{"id": "check", "target": "EXT_A", "capability": "act"}], mid="D2"), self.k, envelope_for, M.Mission)
        self.assertEqual((c["valid"], m.state), (True, "COMPLETED"))


if __name__ == "__main__":
    unittest.main()
