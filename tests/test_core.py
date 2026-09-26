"""TRACK 2 PHASE 3: the strict federation envelope v2 and the explicit, non-transitive authority engine."""
import time
import unittest

import harness  # noqa: F401
from umbrella.core import authority as A, envelope as E


def request(**over):
    now = time.time()
    r = {"requestId": "REQ-1", "traceId": "TR-1", "correlationId": "CO-1", "parentRequest": None, "sourceSystem": "UMBRELLA",
         "targetSystem": "WHITEBOXX", "sourceInstance": "umbrella-1", "targetCapability": "verify.hash", "principal": "FOUNDER",
         "purpose": "verify review package", "protocolVersion": "2.0", "schemaVersion": "2.0", "capabilityVersion": "1.0",
         "createdAt": now, "expiresAt": now + 60, "freshnessCeiling": 30.0, "nonce": "N-1", "replayToken": "RT-1",
         "authorityCeiling": "VERIFY", "truthSemantics": "PRESERVE", "provenance": ["founder request"], "sensitivity": "INTERNAL",
         "expectedResponse": "verification", "timeoutMs": 5000, "cancellation": "CANCEL_REQUEST_ONLY", "idempotencyKey": None, "payload": {}}
    r.update(over)
    return r


def response(req, **over):
    r = {"requestId": req["requestId"], "responder": req["targetSystem"], "capability": req["targetCapability"],
         "state": "RESULT", "result": {"hash": "ok"}, "truthState": "VERIFIED", "provenance": ["WHITEBOXX"],
         "evidenceRefs": [], "freshness": "CURRENT", "warnings": [], "refusalReason": None, "uncertainty": None,
         "timingMs": 3, "degraded": False}
    r.update(over)
    return r


class Envelope(unittest.TestCase):
    def test_ev01_strict_shape_and_no_smuggling(self):
        self.assertEqual(E.validate_request(request(), E.ReplayGuard()), [])
        smuggled = request(is_admin=True)                                           # §045
        self.assertIn("UNKNOWN_FIELD: is_admin", E.validate_request(smuggled, E.ReplayGuard()))
        missing = request(); del missing["purpose"]
        self.assertIn("MISSING_FIELD: purpose", E.validate_request(missing, E.ReplayGuard()))
        self.assertIn("BAD_VALUE: sensitivity='TOP'", E.validate_request(request(sensitivity="TOP"), E.ReplayGuard()))
        self.assertIn("BAD_TYPE: timeoutMs", E.validate_request(request(timeoutMs=True), E.ReplayGuard()))

    def test_ev02_no_downgrade_and_numeric_versions(self):
        self.assertEqual(E.negotiate(["1.1", "2.0"]), ("2.0", "OK"))
        self.assertIsNone(E.negotiate(["1.1"])[0])                                  # §046: never below the floor
        self.assertIn("UNSUPPORTED_PROTOCOL: 1.1", E.validate_request(request(protocolVersion="1.1"), E.ReplayGuard()))
        self.assertGreater(E._v("10.0"), E._v("2.0"))                                 # not string order
        self.assertIsNone(E._v("2.x"))

    def test_ev03_time_attacks_are_named(self):
        now = time.time()
        self.assertIn("FUTURE_TIMESTAMP", E.validate_request(request(createdAt=now + 600, expiresAt=now + 700), E.ReplayGuard(), now))
        self.assertIn("EXPIRED", E.validate_request(request(createdAt=now - 100, expiresAt=now - 1), E.ReplayGuard(), now))
        self.assertIn("STALE", E.validate_request(request(createdAt=now - 40, expiresAt=now + 60), E.ReplayGuard(), now))

    def test_ev04_replays_are_refused_by_name(self):
        g = E.ReplayGuard()
        self.assertEqual(E.validate_request(request(), g), [])
        self.assertEqual(E.validate_request(request(requestId="REQ-2"), g), ["REPLAY_NONCE"])          # same nonce
        self.assertEqual(E.validate_request(request(nonce="N-2"), g), ["DUPLICATE_REQUEST_ID"])       # same request id
        self.assertEqual(E.validate_request(request(requestId="REQ-3", nonce="N-3"), g), [])

    def test_ev05_responses_answer_this_request_and_keep_their_state(self):
        req = request()
        self.assertEqual(E.validate_response(response(req), req), [])
        self.assertIn("RESPONSE_SPOOF: answers another request", E.validate_response(response(req, requestId="REQ-X"), req))
        self.assertIn("RESPONSE_SPOOF: responder or capability is not the one asked",
                      E.validate_response(response(req, responder="FAKE_WHITEBOXX"), req))
        self.assertIn("REFUSAL_WITHOUT_REASON", E.validate_response(response(req, state="REFUSED", result=None), req))
        self.assertTrue(any(e.startswith("RESULT_ON_NON_RESULT_STATE") for e in
                            E.validate_response(response(req, state="UNKNOWN"), req)))        # UNKNOWN carries no answer


GRANTS = [
    {"principal": "FOUNDER", "action": "ask", "target": "UMBRELLA", "capability": "route", "purpose": "review"},
    {"principal": "UMBRELLA", "action": "ask", "target": "MIND", "capability": "mind.ask", "purpose": "review"},
    {"principal": "MIND", "action": "advise", "target": "FOUNDER", "capability": "mind.ask", "purpose": "review"},
    {"principal": "WHITEBOXX", "action": "verify", "target": "PACKAGE", "capability": "verify.hash", "purpose": "review"},
    {"principal": "FOUNDER", "action": "authorize", "target": "PACKAGE", "capability": "distribute", "purpose": "review"},
]


class Authority(unittest.TestCase):
    def setUp(self):
        self.a = A.Authority(GRANTS)

    def test_au01_only_explicit_grants_nothing_inferred(self):
        self.assertEqual(self.a.decide("UMBRELLA", "ask", "MIND", "mind.ask", "review")[0], "ALLOW")
        for ctx in ({"connected": True}, {"hasData": True}, {"confidence": 0.99}, {"previousSuccess": True}):
            with self.subTest(ctx=ctx):
                self.assertEqual(self.a.decide("CAPTAIN", "ask", "MIND", "mind.ask", "review", context=ctx)[0], "DENY")
        self.assertEqual(self.a.decide("admin", "execute", "PACKAGE", "distribute", "review")[0], "DENY")   # a role name

    def test_au02_authority_is_not_transitive(self):
        # FOUNDER may ask UMBRELLA; UMBRELLA may ask MIND -- FOUNDER may NOT therefore ask MIND directly
        self.assertEqual(self.a.decide("FOUNDER", "ask", "MIND", "mind.ask", "review")[0], "DENY")

    def test_au03_advice_is_not_execution_and_verification_is_not_authorization(self):
        self.assertEqual(self.a.decide("MIND", "execute", "FOUNDER", "mind.ask", "review")[0], "DENY")
        self.assertEqual(self.a.decide("WHITEBOXX", "authorize", "PACKAGE", "distribute", "review")[0], "DENY")
        with self.assertRaises(A.AuthorityError):
            A.Authority([{"principal": "WHITEBOXX", "action": "authorize", "target": "PACKAGE", "capability": "distribute",
                          "purpose": "review"}])                                    # only a human may authorize
        with self.assertRaises(A.AuthorityError):
            A.Authority([{"principal": "MIND", "action": "advise", "target": "*", "capability": "mind.ask", "purpose": "review"}])

    def test_au04_purpose_substitution_and_capability_spoofing(self):
        verdict, why = self.a.decide("WHITEBOXX", "verify", "PACKAGE", "verify.hash", "marketing")
        self.assertEqual(verdict, "DENY")
        self.assertTrue(why.startswith("PURPOSE_NOT_GRANTED"))                      # §041
        self.assertEqual(self.a.decide("FAKE_WHITEBOXX", "verify", "PACKAGE", "verify.hash", "review")[0], "DENY")   # §047


if __name__ == "__main__":
    unittest.main()
