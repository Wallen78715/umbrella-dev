"""PHASE C FEDERATION battery: the truth law, human decisions, the federation envelope, and synergy journey 1 with
real MIND, real WHITEBOXX (authority backbone + re-qualified kernel) and a SYNTHETIC communicator (not Captain)."""
import os
import tempfile
import time
import unittest
from tests._artifacts import needs  # UMBRELLA 2 Wave 1

from harness import Rig, F
from umbrella import claims as CL
from umbrella.canonical import canonical
from umbrella.federation import envelope as E, truth as T
from umbrella.federation.decision import Execution, DecisionRefused, verify_decision
from umbrella.federation.journey import Federation, build_packet, why_may_this_be_said


def sign_decision(key_path, packet_id, *, ttl=300.0, decision_id=None, authority="FOUNDER"):
    d = {"decisionId": decision_id or ("DEC-" + os.urandom(6).hex()), "authority": authority, "decision": "accept",
         "scope": {"packetId": packet_id}, "issuedAt": time.time(), "expiresAt": time.time() + ttl,
         "reversibility": "REVERSIBLE", "authorityType": "FOUNDER_CHANNEL", "contextDigest": "0" * 64}
    return {"decision": d, "signature": CL._key(key_path).sign(canonical(d)).hex()}


@needs('captain_mind', 'mind', 'mind_bundle')
class Federation_(unittest.TestCase):
    def setUp(self):
        self.cleanup = []

    def tearDown(self):
        for c in reversed(self.cleanup):
            c()

    def rig(self, **kw):
        r = Rig(**kw)
        self.cleanup.append(r.destroy)
        return r

    def fed(self, g, **kw):
        f = Federation(os.path.join(g.dir, "fed-%s" % os.urandom(3).hex()), **kw)
        self.cleanup.append(f.stop)
        return f

    def ask(self, g, s, q="what is the coverage status?", verify=True):
        return g.send("REASONING_REQUEST", "founder", {"workspace": "w1", "question": q, "withVerification": verify},
                      session=s, capability="mind.ask")

    # ------------------------------------------------------------------------------------------------ the law
    def test_f01_truth_law(self):
        self.assertEqual(T.derive(["OBSERVED", "INFERRED"], "recommendation"), "ADVISORY")
        self.assertEqual(T.derive(["OBSERVED"], "model_inference"), "INFERRED")     # verified input, inference out
        self.assertEqual(T.derive(["FOUNDER_DECISION"], "summary"), "DERIVED")       # authority is not evidence
        self.assertEqual(T.derive(["OBSERVED", "UNKNOWN"], "summary"), "UNKNOWN")    # absence propagates ...
        for routing_fact in ("UNAVAILABLE", "BLOCKED_EXTERNAL"):                     # ... as UNKNOWN content, never as
            self.assertEqual(T.derive(["OBSERVED", routing_fact], "summary"), "UNKNOWN")   # UMBRELLA's routing facts
        for role, bad in (("MIND", "OBSERVED"), ("MIND", "CANON"), ("COMMUNICATOR", "ADVISORY"),
                          ("WHITEBOXX", "ADVISORY"), ("UMBRELLA", "ADVISORY")):
            with self.subTest(role=role, state=bad), self.assertRaises(T.TruthViolation):
                T.check_emit(role, bad)
        self.assertEqual(set(T.MAY_VERIFY), {"WHITEBOXX"})
        self.assertEqual([T.freshness(None, 10, 100), T.freshness(200, 10, 100), T.freshness(96, 10, 100),
                          T.freshness(92, 10, 100), T.freshness(80, 10, 100)],
                         ["UNKNOWN_TIMESTAMP", "QUARANTINED_FUTURE", "FRESH", "AGING", "STALE"])

    def test_f02_human_decisions_cannot_be_forged_stretched_or_reused(self):
        d = tempfile.mkdtemp()
        founder, impostor = os.path.join(d, "f.key"), os.path.join(d, "ai.key")
        pub = F.generate_keypair(founder)
        ok = sign_decision(founder, "PKT-1")
        self.assertEqual(verify_decision(ok, pub, {"packetId": "PKT-1"}), [])
        self.assertTrue(any(w.startswith("NOT_SIGNED_BY_THE_FOUNDER") for w in
                            verify_decision(sign_decision(impostor, "PKT-1"), pub, {"packetId": "PKT-1"})))  # AI-made
        self.assertIn("DECISION_EXPIRED", verify_decision(sign_decision(founder, "PKT-1", ttl=-1), pub,
                                                          {"packetId": "PKT-1"}))
        self.assertTrue(any(w.startswith("OUT_OF_SCOPE") for w in verify_decision(ok, pub, {"packetId": "PKT-2"})))
        self.assertIn("DECISION_ALREADY_USED", verify_decision(ok, pub, {"packetId": "PKT-1"},
                                                              used={ok["decision"]["decisionId"]}))
        run = Execution({"packetId": "PKT-1"})
        with self.assertRaises(DecisionRefused):
            run.advance("EXECUTED")                                               # no skipping authorisation
        used = set()
        run.advance("AUTHORIZED", decision=ok, founder_public_key=pub, used=used)
        run.advance("EXECUTION_REQUESTED")
        run.advance("EXECUTED")
        self.assertEqual(run.state, "EXECUTED")                                  # executed is not verified success
        self.assertNotIn("VERIFIED_SUCCESS", run.history)
        with self.assertRaises(DecisionRefused):
            Execution({"packetId": "PKT-1"}).advance("AUTHORIZED", decision=ok, founder_public_key=pub, used=used)

    def test_f03_the_federation_envelope(self):
        d = tempfile.mkdtemp()
        mind = E.Participant("MIND-ADAPTER", "MIND", os.path.join(d, "m.key"))
        comm = E.Participant("TEST-COMMUNICATOR-A", "COMMUNICATOR", os.path.join(d, "c.key"))
        reg = {p.pid: {"role": p.role, "publicKey": p.public_key} for p in (mind, comm)}
        inbox = E.Recipient("UMBRELLA", reg, d)
        env = lambda s, **kw: E.make(s, target=kw.pop("target", "UMBRELLA"), purpose="t", request_type="R",
                                     body={}, truth_state=kw.pop("truth", "ADVISORY"), correlation_id="c",
                                     nonce=kw.pop("nonce", os.urandom(6).hex()), **kw)
        good = env(mind)
        self.assertEqual(inbox.accept(good)[0], [])
        self.assertEqual(inbox.accept(good)[0], ["REPLAY"])
        self.assertEqual(E.Recipient("UMBRELLA", reg, d).accept(good)[0], ["REPLAY"])   # survives a restart
        self.assertEqual(inbox.accept(dict(env(mind), extra=1))[0], ["MALFORMED"])
        self.assertEqual(inbox.accept(dict(env(mind), schemaVersion="2.0.0"))[0], ["VERSION_MISMATCH"])
        self.assertEqual(inbox.accept(dict(env(mind), caller="TEST-COMMUNICATOR-A"))[0], ["FAILED_INTEGRITY"])
        self.assertEqual(inbox.accept(env(mind, target="SOMEONE-ELSE"))[0], ["UNAUTHORIZED"])
        self.assertEqual(inbox.accept(env(comm, truth="ADVISORY"))[0], ["UNAUTHORIZED"])    # beyond its role
        self.assertEqual(inbox.accept(env(mind, timestamp=time.time() + 3600))[0], ["QUARANTINED_FUTURE"])
        self.assertEqual(inbox.accept(env(mind, timestamp=time.time() - 3600))[0], ["STALE"])

    # ------------------------------------------------------------------------------------------------ journey 1
    def test_f04_reason_verify_explain_decision_packet(self):
        g = self.rig()
        s, _ = g.open_session()
        f = self.fed(g)
        r = self.ask(g, s)
        p = f.explain(build_packet(r, "what is the coverage status?"))
        self.assertEqual(p["mind"]["resultDigest"], r["systemResults"][0]["resultDigest"])
        self.assertEqual((p["mind"]["state"], p["verification"]["state"], p["status"]),
                         ("ADVISORY", "VERIFIED", "RECOMMENDATION"))
        self.assertEqual(p["verification"]["scope"], "provenance, integrity and currentness -- never truth")
        self.assertEqual([u["label"] for u in p["unknowns"]], ["UNKNOWN_NOTHING_ENTERED"] * 2)
        self.assertEqual(p["explanation"]["state"], "FAITHFUL")
        why = why_may_this_be_said(p)
        for st in p["explanation"]["statements"]:
            self.assertIn(st["about"], why)                                       # every sentence is justified
        self.assertTrue(p["captain"].startswith("NOT_CONNECTED"))
        caps = f.capabilities(g.u)                      # no Captain adapter passed: Captain is not assumed present
        self.assertEqual((caps["CAPTAIN_MIND"], caps["CAPTAIN_COMMUNICATION"]), ("NOT_ONBOARDED", "UNKNOWN"))

    def test_f05_a_communicator_cannot_launder_invent_hide_decide_or_impersonate(self):
        g = self.rig()
        s, _ = g.open_session()
        verified = self.ask(g, s)
        weak = dict(verified, verification=g.u.systems["WHITEBOXX"].verify_claim(
            _resign(g, verified["claim"], assertedAt=None))[0])                   # INSUFFICIENT_EVIDENCE
        cases = {"launder": (verified, "PHRASE_NOT_APPROVED"), "claims_verification": (weak, "STATE_CHANGED"),
                 "suppress_unknowns": (verified, "OMITTED: unknown:0"), "decides": (verified, "STATE_CHANGED"),
                 "impersonate": (verified, "IMPERSONATION")}
        for mode, (result, code) in cases.items():
            with self.subTest(mode):
                p = self.fed(g, communicator_mode=mode).explain(build_packet(result, "q"))
                self.assertEqual(p["explanation"]["state"], "REFUSED")
                self.assertTrue(any(w.startswith(code) for w in p["explanation"]["why"]), p["explanation"]["why"])
        unverified = self.ask(g, s, verify=False)                                 # no verification exists at all
        p = self.fed(g, communicator_mode="claims_verification").explain(build_packet(unverified, "q"))
        self.assertTrue(any(w.startswith("UNDECLARED_ITEM") for w in p["explanation"]["why"]))

    def test_f06_degraded_without_communicator_or_mind(self):
        g = self.rig()
        s, _ = g.open_session()
        f = self.fed(g)
        f.comm.proc.kill()
        f.comm.proc.wait()
        p = f.explain(build_packet(self.ask(g, s), "q"))
        self.assertEqual(p["explanation"]["state"], "UNAVAILABLE")                # no explanation, no invention
        self.assertEqual((p["mind"]["state"], p["verification"]["state"]), ("ADVISORY", "VERIFIED"))
        g.u.disconnect("MIND")
        p = self.fed(g).explain(build_packet(self.ask(g, s), "q"))
        self.assertEqual(p["mind"]["state"], "UNAVAILABLE")                       # never a fabricated answer
        self.assertEqual((p["status"], p["unknowns"], p["verification"]), ("NOT_VERIFIED", [], None))
        self.assertNotIn("answer", p["mind"])
        self.assertEqual(p["explanation"]["state"], "FAITHFUL")

    def test_f09_stalls_time_out_to_partial_results_never_to_success(self):
        """§041-§043: a HUNG component (stopped, not dead) times out; the timeout never becomes success, the layers
        that exist are delivered, the missing one is named, and nothing stale is silently reused."""
        import signal
        from umbrella.federation.journey import completeness
        g = self.rig(worker_timeout=2)
        s, _ = g.open_session()
        f = self.fed(g, timeout=2.0)
        os.kill(f.comm.proc.pid, signal.SIGSTOP)                            # the communicator hangs
        try:
            p = f.explain(build_packet(self.ask(g, s), "q"))
        finally:
            os.kill(f.comm.proc.pid, signal.SIGCONT)
        self.assertEqual(p["explanation"]["state"], "UNAVAILABLE")
        c = completeness(p)
        self.assertEqual((c["state"], c["layers"]), ("PARTIAL", {"reasoning": True, "verification": True,
                                                                 "explanation": False}))
        mind_pid = g.u.systems["MIND"].worker.proc.pid
        os.kill(mind_pid, signal.SIGSTOP)                                    # MIND hangs
        try:
            r = self.ask(g, s)
        finally:
            try:
                os.kill(mind_pid, signal.SIGCONT)
            except ProcessLookupError:
                pass
        self.assertEqual(r["outcome"], "NOT_CONNECTED")
        self.assertEqual(g.u.systems["MIND"].state, "UNAVAILABLE")           # marked, not retried silently
        p = build_packet(r, "q")
        self.assertEqual((p["mind"]["state"], completeness(p)["state"]), ("UNAVAILABLE", "PARTIAL"))
        wbx = g.u.systems["WHITEBOXX"]                                       # WHITEBOXX still serves
        self.assertEqual(wbx.state, "CONNECTED")
        self.assertEqual(g.u.connect("MIND")["state"], "CONNECTED")          # an explicit reconnect, a fresh answer
        fresh = self.ask(g, s)
        self.assertEqual(fresh["outcome"], "ANSWERED")

    def test_f07_disagreement_is_preserved_not_resolved(self):
        g = self.rig(claim_valid_for=0.5)
        s, _ = g.open_session()
        r = self.ask(g, s)
        weak = dict(r, verification=g.u.systems["WHITEBOXX"].verify_claim(_resign(g, r["claim"], assertedAt=None))[0])
        p = self.fed(g).explain(build_packet(weak, "q"))
        self.assertEqual((p["mind"]["state"], p["verification"]["state"], p["status"]),
                         ("ADVISORY", "INSUFFICIENT_EVIDENCE", "NOT_VERIFIED"))   # MIND infers; evidence is thin
        self.assertEqual(p["explanation"]["state"], "FAITHFUL")
        time.sleep(1.0)
        stale = dict(r, verification=g.u.systems["WHITEBOXX"].verify_claim(r["claim"])[0])
        p = build_packet(stale, "q")
        self.assertEqual((p["verification"]["state"], p["status"]), ("STALE", "NOT_VERIFIED"))

    def test_f08_only_a_signed_founder_decision_decides(self):
        g = self.rig()
        s, _ = g.open_session()
        f = self.fed(g)
        p1, p2 = build_packet(self.ask(g, s), "q1"), build_packet(self.ask(g, s), "q2")
        used = set()
        ok = sign_decision(g.founder_key, p1["packetId"])
        self.assertTrue(f.attach_decision(p2, ok, g.principals["founder"]["publicKey"], used))    # other packet
        self.assertTrue(f.attach_decision(p1, sign_decision(g.guest_key, p1["packetId"]),
                                          g.principals["founder"]["publicKey"], used))             # not the Founder
        self.assertEqual(f.attach_decision(p1, ok, g.principals["founder"]["publicKey"], used), [])
        self.assertEqual(p1["status"], "DECIDED")
        self.assertEqual(f.explain(p1)["explanation"]["state"], "FAITHFUL")
        p3 = build_packet(self.ask(g, s), "q3")
        again = dict(ok, decision=dict(ok["decision"], scope={"packetId": p3["packetId"]}))
        self.assertTrue(f.attach_decision(p3, again, g.principals["founder"]["publicKey"], used))  # re-scoped copy


def _resign(g, claim, **changes):
    body = {k: v for k, v in claim.items() if k != "carrierSignature"}
    body.update(changes)
    body["carrierSignature"] = CL._key(g.u._bridge_key).sign(canonical(body)).hex()
    return body


if __name__ == "__main__":
    unittest.main()
