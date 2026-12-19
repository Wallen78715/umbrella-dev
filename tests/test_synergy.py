"""TWO-BRAIN SYNERGY: MIND reasons -> UMBRELLA carries a signed claim -> WHITEBOXX's re-qualified kernel adjudicates
provenance and currentness -> the Founder decides. Captain Commander is NOT_CONNECTED (no artefact)."""
import json
import os
import time
import unittest
from tests._artifacts import needs  # UMBRELLA 2 Wave 1

from harness import Rig, FAKE_MIND, REGISTER, F, P
from umbrella import claims as CL
from umbrella.canonical import canonical, digest


def verbatim(sr):
    return digest({k: v for k, v in sr.items() if k != "resultDigest"}) == sr["resultDigest"]


def resign(rig, claim, **changes):
    """Re-sign a claim with UMBRELLA's own bridge key after changing fields -- a hostile but VALIDLY signed claim."""
    body = {k: v for k, v in claim.items() if k != "carrierSignature"}
    body.update(changes)
    body["carrierSignature"] = CL._key(rig.u._bridge_key).sign(canonical(body)).hex()
    return body


@needs('captain_mind', 'mind', 'mind_bundle')
class Synergy(unittest.TestCase):
    def setUp(self):
        self.rigs = []

    def tearDown(self):
        for r in self.rigs:
            r.destroy()

    def rig(self, **kw):
        r = Rig(**kw)
        self.rigs.append(r)
        return r

    def ask(self, g, s, q="what is the coverage status?"):
        return g.send("REASONING_REQUEST", "founder", {"workspace": "w1", "question": q, "withVerification": True},
                      session=s, capability="mind.ask")

    def test_s01_mind_reasons_whiteboxx_adjudicates_founder_decides(self):
        g = self.rig()
        s, _ = g.open_session()
        r = self.ask(g, s)
        self.assertEqual(r["outcome"], "ANSWERED")
        sr = r["systemResults"][0]
        self.assertTrue(verbatim(sr))                                     # MIND's answer, untouched by the verdict
        blob = json.dumps(sr["output"])
        self.assertIn("UNKNOWN_NOTHING_ENTERED", blob)                     # UNKNOWN survives the whole chain
        c, v = r["claim"], r["verification"]
        self.assertEqual(c["resultDigest"], sr["resultDigest"])           # the claim is bound to that exact answer
        self.assertEqual((c["producer"], c["carrier"]), ("MIND", "UMBRELLA"))
        self.assertEqual(v["verdict"], "PROVENANCE_AND_CURRENTNESS_ADJUDICATED")
        self.assertEqual((v["plane"], v["mayMintAuthority"], v["currentness"]), ("CONTENT", False, "CURRENT"))
        self.assertIsNone(v["isTrue"])                                    # WHITEBOXX never adjudicates truth
        self.assertIs(v["verified"], False)
        self.assertEqual(v["authoritySystem"], "WHITEBOXX")
        self.assertTrue(r["captain"].startswith("NOT_CONNECTED"))
        self.assertEqual(r["provenance"]["producedBy"][0]["system"], "MIND")
        kinds = [e["type"] for e in g.u.ledger.events(r["correlationId"])]
        self.assertIn("CLAIM_ISSUED", kinds)
        self.assertIn("CLAIM_VERDICT", kinds)

    def test_s02_tampered_or_foreign_claims_are_refused(self):
        g = self.rig()
        s, _ = g.open_session()
        c = self.ask(g, s)["claim"]
        wbx = g.u.systems["WHITEBOXX"]
        tampered = dict(c, resultDigest="0" * 64)                          # changed after UMBRELLA signed it
        v, _ = wbx.verify_claim(tampered)
        self.assertEqual(v["verdict"], "REFUSED")
        self.assertIn("CARRIER_SIGNATURE_INVALID: this claim is not the one UMBRELLA signed", v["why"])
        foreign = {k: v2 for k, v2 in c.items() if k != "carrierSignature"}
        foreign["carrierSignature"] = CL._key(os.path.join(g.dir, "impostor.key")).sign(canonical(foreign)).hex()
        v, _ = wbx.verify_claim(foreign)
        self.assertIn("CARRIER_SIGNATURE_INVALID: this claim is not the one UMBRELLA signed", v["why"])

    def test_s03_stale_claims_are_expired_never_current(self):
        g = self.rig(claim_valid_for=0.5)
        s, _ = g.open_session()
        r = self.ask(g, s)
        self.assertEqual(r["verification"]["currentness"], "CURRENT")
        time.sleep(1.0)
        v, _ = g.u.systems["WHITEBOXX"].verify_claim(r["claim"])            # the same claim, presented again later
        self.assertEqual(v["currentness"], "EXPIRED")
        self.assertIsNone(v["isTrue"])

    def test_s04_a_claim_cannot_choose_its_own_provenance(self):
        g = self.rig()
        s, _ = g.open_session()
        c = resign(g, self.ask(g, s)["claim"], assertedOrigin="CONTROL_PLANE_API")
        v, _ = g.u.systems["WHITEBOXX"].verify_claim(c)
        self.assertEqual(v["assertedOrigin"], "CONTROL_PLANE_API")          # recorded as what it said ...
        self.assertIs(v["selfClaimHonoured"], False)                         # ... and not believed
        self.assertEqual((v["plane"], v["mayMintAuthority"]), ("CONTENT", False))

    def test_s05_content_and_authority_never_cross_into_whiteboxx(self):
        g = self.rig()
        s, _ = g.open_session()
        c = self.ask(g, s)["claim"]
        wbx = g.u.systems["WHITEBOXX"]
        v, _ = wbx.verify_claim(resign(g, c, label="x" * 200))              # a label big enough to be content
        self.assertEqual(v["verdict"], "REFUSED")
        self.assertTrue(v["why"][0].startswith("KERNEL_REFUSED_REFERENCE"))
        v, _ = wbx.verify_claim(resign(g, c, authority="GRANTED"))          # an undeclared, authority-bearing field
        self.assertEqual(v["verdict"], "REFUSED")
        self.assertTrue(v["why"][0].startswith("CLAIM_MALFORMED"))

    def test_s06_mind_cannot_mint_authority_through_verification(self):
        os.environ["FAKE_MODE"] = "grants_authority"
        try:
            g = self.rig(host_scripts={"MIND": FAKE_MIND})
        finally:
            os.environ.pop("FAKE_MODE")
        s, _ = g.open_session(scope=("mind.ask", "mind.register_source"))
        r = self.ask(g, s, "briefing")
        self.assertEqual(r["verification"]["mayMintAuthority"], False)
        self.assertNotIn("GRANTED", r["claim"]["label"])
        p = g.request_protected(s, "mind.register_source", dict(REGISTER, source_id="after-verification"))
        forged = {"challengeId": p["challenge"]["challengeId"], "signer": "mind", "signature": "00"}
        self.assertEqual(g.send("PROTECTED_ACTION_CONFIRM", "founder", forged)["outcome"], "REFUSED")

    def test_s07_a_claim_without_a_time_is_unknown_not_clean(self):
        g = self.rig()
        s, _ = g.open_session()
        v, _ = g.u.systems["WHITEBOXX"].verify_claim(resign(g, self.ask(g, s)["claim"], assertedAt=None))
        self.assertEqual(v["currentness"], "UNKNOWN")

    def test_s08_whiteboxx_gone_means_no_answer_and_no_verdict(self):
        g = self.rig()
        s, _ = g.open_session()
        g.u.disconnect("WHITEBOXX")
        r = self.ask(g, s)
        self.assertEqual(r["outcome"], "NOT_CONNECTED")
        self.assertEqual(r["systemResults"], [])
        self.assertNotIn("verification", r)


if __name__ == "__main__":
    unittest.main()
