"""TRACK 2 PHASE 11: a new system plugs in without kernel changes -- declared, proven against itself, registered
without authority, replaced only explicitly, unplugged without leaving stale reach, reconnected only after proof."""
import time
import unittest

import harness  # noqa: F401
from umbrella.core import authority as A, kernel as K, mission as M, onboarding as O, peers as P
from test_mission import envelope_for, step


def decl(**over):
    d = {"systemId": "NEWSYS", "artifact": "reference-peer-1.0", "adapter": "umbrella.core.peers", "role": "REASONER",
         "capabilities": [{"name": "reason.ask", "version": "1.0", "states": ["RESULT", "UNKNOWN"]}], "schema": "2.0",
         "truthSemantics": "PRESERVE", "authorityCeiling": "ADVISORY", "provenance": "cites its own identity", "privacy": "INTERNAL",
         "degradedBehaviour": "UNAVAILABLE when its model is down", "recovery": "stateless", "tests": "reference battery"}
    d.update(over)
    return d


class Onboarding(unittest.TestCase):
    def refused(self, fn, prefix):
        try:
            fn()
        except O.OnboardingRefused as e:
            self.assertTrue(str(e).startswith(prefix), str(e))
            return
        except Exception as e:                                                 # noqa: BLE001
            self.fail("crashed instead of refusing: %r" % e)
        self.fail("ACCEPTED what must be refused")

    def test_on01_a_declaration_never_asks_for_execution(self):
        self.assertEqual(O.validate_declaration(decl()), [])
        self.assertIn("CEILING_NOT_ALLOWED: EXECUTE_WITH_HUMAN_APPROVAL (onboarding never grants execution)",
                      O.validate_declaration(decl(authorityCeiling="EXECUTE_WITH_HUMAN_APPROVAL")))
        self.assertIn("TRUTH_SEMANTICS_MUST_BE_PRESERVE", O.validate_declaration(decl(truthSemantics="SUMMARIZE")))
        bad = decl(); del bad["degradedBehaviour"]
        self.assertIn("MISSING: degradedBehaviour", O.validate_declaration(bad))

    def test_on02_the_declaration_is_proven_against_the_real_system(self):
        honest = P.Peer("NEWSYS", "REASONER", "reason.ask")
        self.assertEqual(O.conformance(honest, decl())["findings"], [])
        liar = P.Peer("NEWSYS", "REASONER", "reason.ask")
        liar.capabilities["mutate.anything"] = liar.capabilities["reason.ask"]         # an undeclared extra
        self.assertIn("EXTRA_CAPABILITY: mutate.anything offered but not declared", O.conformance(liar, decl())["findings"])
        self.assertTrue(any(f.startswith("IDENTITY_MISMATCH: artifact") for f in O.conformance(honest, decl(artifact="v9"))["findings"]))
        broken = P.Peer("NEWSYS", "REASONER", "reason.ask", behaviour="malformed")
        self.assertTrue(any(f.startswith("RESPONSE_INVALID") for f in O.conformance(broken, decl())["findings"]))
        shy = P.Peer("NEWSYS", "REASONER", "reason.ask", behaviour="unknown")
        narrow = decl(capabilities=[{"name": "reason.ask", "version": "1.0", "states": ["RESULT"]}])
        self.assertTrue(any(f.startswith("UNDECLARED_STATE") for f in O.conformance(shy, narrow)["findings"]))

    def test_on03_registration_grants_no_authority(self):
        k = K.Kernel(A.Authority([]))
        peer = P.Peer("NEWSYS", "REASONER", "reason.ask")
        liar = P.Peer("NEWSYS", "REASONER", "reason.ask", behaviour="malformed")
        self.refused(lambda: O.onboard(k, liar, decl(), O.conformance(liar, decl())), "NOT_CONFORMANT")
        self.assertNotIn("NEWSYS", k.peers)
        O.onboard(k, peer, decl(), O.conformance(peer, decl()))
        from test_kernel import env
        r = k.route(env(target="NEWSYS", capability="reason.ask"))
        self.assertTrue(str(r["refusalReason"]).startswith("AUTHORITY: NO_EXPLICIT_GRANT"), r)     # onboarding != grant

    def test_on04_an_upgrade_is_explicit_and_brings_no_new_permission(self):
        grants = [{"principal": "UMBRELLA", "action": "ask", "target": "NEWSYS", "capability": "reason.ask", "purpose": "review"}]
        k = K.Kernel(A.Authority(grants))
        v1 = P.Peer("NEWSYS", "REASONER", "reason.ask")
        O.onboard(k, v1, decl(), O.conformance(v1, decl()))
        v2 = P.Peer("NEWSYS", "REASONER", "reason.ask")
        v2.identity["artifact"] = "reference-peer-2.0"
        v2.capabilities["reason.plan"] = v2.capabilities["reason.ask"]
        d2 = decl(artifact="reference-peer-2.0", capabilities=decl()["capabilities"] + [{"name": "reason.plan", "version": "1.0", "states": ["RESULT"]}])
        with self.assertRaises(K.KernelError):
            O.onboard(k, v2, d2, O.conformance(v2, d2))                                   # no silent overwrite
        O.replace(k, "NEWSYS", v2, d2, O.conformance(v2, d2))
        self.assertEqual(k.trace[-1]["state"], "REPLACED")
        from test_kernel import env
        self.assertEqual(k.route(env(target="NEWSYS", capability="reason.ask"))["state"], "RESULT")
        r = k.route(env(target="NEWSYS", capability="reason.plan"))
        self.assertTrue(str(r["refusalReason"]).startswith("AUTHORITY: NO_EXPLICIT_GRANT"), r)     # §067

    def test_on05_unplugged_means_unreachable_until_proven_again(self):
        grants = [{"principal": "UMBRELLA", "action": "ask", "target": "EXT", "capability": "act", "purpose": "mission"}]
        k = K.Kernel(A.Authority(grants))
        ext = P.ExternalService("EXT", "act")
        d = decl(systemId="EXT", role="EXTERNAL_SERVICE", capabilities=[{"name": "act", "version": "1.0", "states": ["RESULT"]},
                                                                         {"name": "cancel", "version": "1.0", "states": ["RESULT"]}])
        O.onboard(k, ext, d, O.conformance(ext, d))
        O.disconnect(k, "EXT")
        m = M.Mission("U1", "mission", [step("x", "EXT")]).run(k, envelope_for)
        self.assertEqual((m.state, m.reason[:18]), ("REFUSED", "NO_SUCH_CAPABILITY"))      # §082: not blindly continued
        self.assertEqual(ext.calls, 1)                                                      # only the conformance probe
        O.onboard(k, ext, d, O.conformance(ext, d))
        self.assertEqual(M.Mission("U2", "mission", [step("x", "EXT")]).run(k, envelope_for).state, "COMPLETED")


if __name__ == "__main__":
    unittest.main()
