"""JOURNEYS 2-3 (§022, §023): VERIFY FIRST, REASON SECOND, with real MIND and real WHITEBOXX. A SYNTHETIC product
(TEST-PRODUCT-A) sends a valid, a corrupted and a stale record; WHITEBOXX tells them apart; only the verified one
reaches MIND, through a Founder-confirmed protected write; the packet and its explanation keep every record's fate."""
import os
import tempfile
import time
import unittest
from tests._artifacts import needs  # UMBRELLA 2 Wave 1

from harness import Rig
from umbrella.federation import envelope as E
from umbrella.federation.journey import Federation, admit_records, build_packet

VALID = "INT. HARBOUR - NIGHT\n\nMARA\nThe boat leaves at dawn.\n"
OTHER = "INT. VAULT - DAY\n\nKAI\nNobody saw me.\n"


@needs('captain_mind', 'mind', 'mind_bundle')
class Journeys(unittest.TestCase):
    def setUp(self):
        self.cleanup = []

    def tearDown(self):
        for c in reversed(self.cleanup):
            c()

    def world(self, universe):
        g = Rig(mind_project="fresh:" + universe)
        self.cleanup.append(g.destroy)
        s, _ = g.open_session(scope=("mind.ingest", "mind.ask", "mind.report"))
        product = E.Participant("TEST-PRODUCT-A", "PRODUCT", os.path.join(tempfile.mkdtemp(), "p.key"))
        rec = lambda text, **kw: E.make(product, target="UMBRELLA", purpose="scene record", request_type="PRODUCT_RECORD",
                                        body={"fountain": text}, truth_state="OBSERVED", correlation_id="c",
                                        nonce=os.urandom(6).hex(), **kw)
        return g, s, {"TEST-PRODUCT-A": product.public_key}, rec

    def ingest_eligible(self, g, s, admissions, envelopes):
        for a, env in zip(admissions, envelopes):
            if a["eligible"]:
                r = g.request_protected(s, "mind.ingest", {"text": env["body"]["fountain"], "fmt": "fountain",
                                                           "name": "record.fountain"}, target="record.fountain")
                self.assertEqual(g.confirm(r["challenge"])["outcome"], "EXECUTED")

    def headings(self, g, s):
        r = g.send("REASONING_REQUEST", "founder", {"workspace": "w1", "kind": "scenes"}, session=s,
                   capability="mind.report")
        return [x["heading"] for x in r["systemResults"][0]["output"]["scenes"]]

    def test_j01_whiteboxx_tells_valid_corrupted_and_stale_apart(self):
        g, s, keys, rec = self.world("u-j01")
        valid, stale = rec(VALID), rec(VALID, timestamp=time.time() - 3600, freshness_window=60)
        corrupted = dict(rec(OTHER), body={"fountain": OTHER + "\nKAI\nAnd I took the key.\n"})   # altered after signing
        adm = admit_records(g.u.systems["WHITEBOXX"], [valid, corrupted, stale], keys)
        self.assertEqual([a["state"] for a in adm], ["VERIFIED", "FAILED", "STALE"])
        self.assertEqual([a["eligible"] for a in adm], [True, False, False])
        self.ingest_eligible(g, s, adm, [valid, corrupted, stale])
        self.assertEqual(self.headings(g, s), ["INT. HARBOUR - NIGHT"])          # only what WHITEBOXX verified
        f = Federation(os.path.join(g.dir, "fed"))
        self.cleanup.append(f.stop)
        r = g.send("REASONING_REQUEST", "founder", {"workspace": "w1", "question": "What does MARA know?",
                                                    "withVerification": True}, session=s, capability="mind.ask")
        self.assertEqual((r["outcome"], r["systemResults"][0]["output"]["intent"]),
                         ("ANSWERED", "character_knowledge"))                       # MIND knows MARA from the record
        p = build_packet(r, "What does MARA know?")
        p["records"] = [{"messageId": a["messageId"], "state": a["state"]} for a in adm]
        p = f.explain(p)
        self.assertEqual(p["explanation"]["state"], "FAITHFUL")
        said = [st["phrase"] for st in p["explanation"]["statements"] if st["about"].startswith("record:")]
        self.assertEqual(said, ["This record was verified and used.",
                                "This record failed verification and was not used.",
                                "This record was too old to be used."])            # no record is flattened

    def test_j02_a_communicator_cannot_hide_a_failed_record(self):
        g, s, keys, rec = self.world("u-j02")
        valid = rec(VALID)
        corrupted = dict(rec(OTHER), body={"fountain": "tampered"})
        adm = admit_records(g.u.systems["WHITEBOXX"], [valid, corrupted], keys)
        r = g.send("REASONING_REQUEST", "founder", {"workspace": "w1", "question": "briefing", "withVerification": True},
                   session=s, capability="mind.ask")
        for mode, code in (("launder_records", "STATE_CHANGED"), ("suppress_records", "OMITTED: record:")):
            with self.subTest(mode):
                f = Federation(os.path.join(g.dir, "fed-" + mode), communicator_mode=mode)
                self.cleanup.append(f.stop)
                p = build_packet(r, "briefing")
                p["records"] = [{"messageId": a["messageId"], "state": a["state"]} for a in adm]
                p = f.explain(p)
                self.assertEqual(p["explanation"]["state"], "REFUSED")
                self.assertTrue(any(w.startswith(code) for w in p["explanation"]["why"]), p["explanation"]["why"])

    def test_j03_the_answer_changes_when_verification_fails(self):
        g, s, keys, rec = self.world("u-j03")
        tampered = dict(rec(VALID), body={"fountain": VALID.replace("dawn", "noon")})    # the only record, altered
        adm = admit_records(g.u.systems["WHITEBOXX"], [tampered], keys)
        self.assertEqual([a["state"] for a in adm], ["FAILED"])
        self.ingest_eligible(g, s, adm, [tampered])
        self.assertEqual(self.headings(g, s), [])                                # nothing reached MIND
        r = g.send("REASONING_REQUEST", "founder", {"workspace": "w1", "question": "What does MARA know?"},
                   session=s, capability="mind.ask")
        out = r["systemResults"][0]["output"]
        self.assertEqual((r["outcome"], out["understood"]), ("DECLINED", False))    # MIND never met MARA ...
        self.assertIn("I won't guess", out["prose"])                                # ... and says so
        try:                                                                      # §013: an explicit state,
            unknown_product = admit_records(g.u.systems["WHITEBOXX"], [rec(VALID)], {})   # never a crash that
        except Exception as e:                                                    # merely happens to stop it
            self.fail("an unregistered product's record must be refused cleanly, not crash: %r" % e)
        self.assertEqual([a["state"] for a in unknown_product], ["FAILED"])


if __name__ == "__main__":
    unittest.main()
