"""TRACK 2 PHASE 12: the engineering console is derived, counts what happened by code, hides no degradation,
and explains a route with the trace's own words only."""
import unittest

import harness  # noqa: F401
from umbrella.core import authority as A, console as CO, kernel as K, peers as P
from test_kernel import GRANTS, env


def strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from strings(v)


class Console(unittest.TestCase):
    def setUp(self):
        self.k = K.Kernel(A.Authority(GRANTS), failure_threshold=1)
        self.k.register(P.Peer("VERIFIER", "VERIFIER", "verify.hash", answer="hash matches"))
        self.k.register(P.Peer("BROKEN", "VERIFIER", "verify.hash", behaviour="crash"))

    def test_cs01_refusals_are_counted_by_their_code_and_degradation_is_shown(self):
        e = env()
        self.k.route(dict(e)); self.k.route(dict(e)); self.k.route(dict(e))           # two replays
        self.k.route(env(source="CAPTAIN"))                                               # no grant
        self.k.route(env(target="BROKEN"))                                                # crash -> circuit opens
        c = CO.console(self.k)
        self.assertEqual(c["refusalsByCode"].get("ENVELOPE:REPLAY_NONCE"), 2)
        self.assertEqual(c["refusalsByCode"].get("AUTHORITY:NO_EXPLICIT_GRANT"), 1)
        self.assertEqual(c["refusalsByCode"].get("PEER_CRASHED"), 1)
        self.assertIn("BROKEN", c["degraded"])
        self.assertEqual(c["peers"]["VERIFIER"]["label"], "TEST PEER / SIMULATION")

    def test_cs02_explain_route_uses_only_the_trace(self):
        class Relay(P.Peer):
            def __init__(self):
                super().__init__("REASONER", "REASONER", "reason.ask")
                self.capabilities = {"reason.ask": self.relay}

            def relay(self, e, kernel):
                child = env(source="REASONER", target="VERIFIER", capability="verify.hash", parent=e["requestId"])
                self.child_id = child["requestId"]
                kernel.route(child)
                return P.reply(e, "RESULT", "relayed")
        relay = Relay()
        self.k.register(relay)
        root = env(target="REASONER", capability="reason.ask")
        self.k.route(root)
        x = CO.explain_route(self.k, relay.child_id)
        self.assertEqual([(l["caller"], l["called"]) for l in x["chain"]], [("UMBRELLA", "REASONER"), ("REASONER", "VERIFIER")])
        self.assertEqual([l["purpose"] for l in x["chain"]], ["review", "review"])
        recorded = set(strings(self.k.trace))
        self.assertEqual([s for s in strings(x) if s not in recorded], [])                 # §087: nothing invented
        self.assertEqual(CO.explain_route(self.k, "NEVER-SENT")["explanation"], "NOT_IN_TRACE")


if __name__ == "__main__":
    unittest.main()
