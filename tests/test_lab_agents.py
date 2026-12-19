"""UMBRELLA 2 LAB -- AGENT FABRIC. Every envelope limit is enforced before the kernel is consulted; an agent cannot grant
itself anything; the kill switch stops immediately with evidence intact and a legal mission state; a spent autonomy
budget escalates to a human; agent-to-agent requests obey both envelopes; nothing persists across missions."""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab.agents.fabric import Envelope, Fabric  # noqa: E402
from umbrella.lab.durable.kernel import DurableMicrokernel  # noqa: E402
from umbrella.lab.microkernel.calculus import Grant  # noqa: E402

T0 = 1_000_000.0
REGISTRY = {"status": {"peer": "P", "action": "read"}, "log": {"peer": "P", "action": "write"}, "child": {"peer": "P", "action": "read", "dataClass": "CHILD"}, "wipe": {"peer": "P", "action": "execute"}}


def peer(action, resource, purpose):
    return {"result": "%s %s" % (action, resource), "sideEffects": "PRODUCT_STATE" if action != "read" else "NONE"}


class Agents(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="agents-"); self.addCleanup(shutil.rmtree, self.d, True)
        self.k = DurableMicrokernel(os.path.join(self.d, "kernel.log"))
        self.k.register_identity("BOT", "pk"); self.k.register_identity("BOT2", "pk"); self.k.register_identity("P", "pk", handler=peer)
        for who in ("BOT", "BOT2"):
            self.k.issue(Grant(who, "read", "status", ["task"])); self.k.issue(Grant(who, "write", "log", ["task"], side_effects="PRODUCT_STATE"))
            self.k.issue(Grant(who, "read", "child", ["task"])); self.k.issue(Grant(who, "execute", "wipe", ["task"], side_effects="PRODUCT_STATE"))
        self.f = Fabric(self.k, REGISTRY)

    def env(self, **kw):
        base = dict(agent_id="BOT", mission_type="STATE_CHANGING", capabilities=["status", "log"], max_steps=3, deadline=T0 + 100, ceiling="write", autonomy=1)
        base.update(kw); return Envelope(**base)

    def test_ag01_every_limit_is_enforced_before_the_kernel(self):
        self.f.start(self.env(), "M1", now=T0)
        self.assertEqual(self.f.ask("M1", "status", "task", now=T0)["state"], "RESULT")
        self.assertTrue(self.f.ask("M1", "child", "task", now=T0)["why"].startswith("OUTSIDE_ENVELOPE"))            # not among its capabilities
        self.f.start(self.env(capabilities=["status", "child", "wipe"]), "M2", now=T0)
        self.assertTrue(self.f.ask("M2", "child", "task", now=T0)["why"].startswith("DATA_LIMIT"))                  # CHILD data outside the envelope
        self.assertTrue(self.f.ask("M2", "wipe", "task", now=T0)["why"].startswith("AUTHORITY_CEILING"))           # execute above a write ceiling
        self.assertTrue(self.f.ask("M2", "status", "task", now=T0 + 101)["why"].startswith("TIME_LIMIT"))
        self.f.start(self.env(max_steps=1), "M3", now=T0)
        self.f.ask("M3", "status", "task", now=T0)
        self.assertTrue(self.f.ask("M3", "status", "task", now=T0)["why"].startswith("RESOURCE_LIMIT"))
        self.assertEqual(len(self.k.log), 2)                                                                       # refused steps never reached the kernel

    def test_ag02_an_agent_cannot_grant_itself_anything_and_nothing_persists(self):
        self.assertFalse(hasattr(self.f, "kernel") or hasattr(self.f, "authority"))
        self.f.start(self.env(), "M1", now=T0)
        run = self.f.runs["M1"]; run["scratch"]["remember"] = "secret plan"
        self.f.finish("M1")
        self.assertEqual(run["scratch"], {})
        before = set(self.k.authority.grants)
        self.f.start(self.env(capabilities=["status", "log", "wipe"]), "M2", now=T0)
        self.assertTrue(self.f.ask("M2", "wipe", "task", now=T0)["why"].startswith("AUTHORITY_CEILING"))
        self.assertEqual(set(self.k.authority.grants), before)

    def test_ag03_the_kill_switch_stops_immediately_with_evidence_intact_and_a_legal_state(self):
        self.f.start(self.env(), "M1", now=T0)
        r = self.f.ask("M1", "status", "task", now=T0)
        self.f.kill("M1")
        self.assertTrue(self.f.ask("M1", "log", "task", now=T0)["why"].startswith("KILLED"))
        self.assertTrue(self.k.evidence_ok(r["evidence"]))
        self.assertEqual(self.k.missions["M1"]["state"], "FAILED")
        restored = DurableMicrokernel.restore(self.k.wal.path, {"P": peer})
        self.assertEqual(restored.missions["M1"]["state"], "FAILED")                                                # the durable log agrees: nothing half-done
        self.assertIn(r["evidence"], restored.evidence)

    def test_ag04_a_spent_autonomy_budget_escalates_to_a_human(self):
        self.f.start(self.env(autonomy=1, max_steps=5), "M1", now=T0)
        self.assertEqual(self.f.ask("M1", "log", "task", now=T0)["state"], "RESULT")                                # one consequential step allowed
        r = self.f.ask("M1", "log", "task", now=T0)
        self.assertEqual((r["state"], self.f.runs["M1"]["state"]), ("ESCALATED", "ESCALATED"))
        self.assertTrue(self.f.ask("M1", "status", "task", now=T0)["why"].startswith("ESCALATED"))                  # even reads wait for the human

    def test_ag05_agent_to_agent_obeys_both_envelopes(self):
        self.f.start(self.env(agent_id="BOT", capabilities=["status"], ceiling="read"), "A", now=T0)
        self.f.start(self.env(agent_id="BOT2", capabilities=["status", "log"], ceiling="write"), "B", now=T0)
        r = self.f.ask_agent("A", "B", "status", "task", now=T0)
        self.assertEqual((r["state"], r["via"], r.get("mission")), ("RESULT", "answerer", "B"))
        self.assertEqual(len([x for x in self.k.log if x["mission"] == "A"]), 0)                                    # the asker was charged, never routed
        self.assertEqual(self.f.runs["A"]["steps"], 1)
        self.assertTrue(self.f.ask_agent("A", "B", "log", "task", now=T0)["why"].startswith("OUTSIDE_ENVELOPE"))   # A may not ask for what A may not do
        self.f.start(self.env(agent_id="BOT2", capabilities=["status"], ceiling="read"), "C", now=T0)
        self.f.start(self.env(agent_id="BOT", capabilities=["status", "log"], ceiling="write"), "D", now=T0)
        self.assertTrue(self.f.ask_agent("D", "C", "log", "task", now=T0)["why"].startswith("OUTSIDE_ENVELOPE"))   # nor may C answer beyond C's envelope
        self.assertEqual(self.f.ask_agent("D", "C", "log", "task", now=T0)["via"], "answerer")


if __name__ == "__main__":
    unittest.main()
