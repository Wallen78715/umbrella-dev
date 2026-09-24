"""DATA POLICY and EXTERNAL-ACTION TRUTH (Order 02 §049-§052, §084)."""
import os
import tempfile
import time
import unittest

from harness import F
from umbrella import claims as CL
from umbrella.canonical import canonical
from umbrella.portfolio import policy as P, registry as R, work as W


def decision(key_path, scope):
    d = {"decisionId": "DEC-" + os.urandom(4).hex(), "authority": "FOUNDER", "decision": "allow", "scope": scope,
         "issuedAt": time.time(), "expiresAt": time.time() + 60, "reversibility": "REVERSIBLE",
         "authorityType": "FOUNDER_CHANNEL", "contextDigest": "0" * 64}
    return {"decision": d, "signature": CL._key(key_path).sign(canonical(d)).hex()}


class Policy(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.founder = os.path.join(self.d, "f.key")
        self.pub = F.generate_keypair(self.founder)

    def test_po01_minimum_sharing_by_default(self):
        for req, own, cls, why in (("LION_BEAT", "HEARTAID", "HEALTH_DATA", "analytics"),       # §050, verbatim
                                   ("COMMERCE", "CYBERKIDZ", "USER_DATA", "marketing"),
                                   ("HEALTHKIDZ", "LION_BEAT", "HEALTH_DATA", "shared context"),
                                   ("UMBRELLA", "HEALTHKIDZ", "CHILD_DATA", "portfolio view")):    # §052
            with self.subTest(req=req, own=own):
                self.assertEqual(P.access(req, own, cls, why)[0], "DENY")
        self.assertEqual(P.access("HEALTHKIDZ", "HEALTHKIDZ", "HEALTH_DATA", "own use")[0], "ALLOW")
        self.assertEqual(P.access("ANYONE", "HEALTHKIDZ", "PUBLIC", "read")[0], "ALLOW")

    def test_po02_child_and_health_data_need_a_contract_and_a_signed_founder_decision(self):
        scope = {"requester": "HEALTHKIDZ", "owner": "LION_BEAT", "dataClass": "CHILD_DATA", "purpose": "shared progress"}
        c = [{"id": "C-1", **scope, "dataClass": "CHILD_DATA"}]
        self.assertEqual(P.access(**{"requester": "HEALTHKIDZ", "owner": "LION_BEAT", "data_class": "CHILD_DATA",
                                     "purpose": "shared progress", "contracts": c})[0], "DENY")      # contract alone
        forged = [{"scope": scope}]                                                             # a dict that says so
        self.assertEqual(P.access("HEALTHKIDZ", "LION_BEAT", "CHILD_DATA", "shared progress", c, forged, self.pub)[0], "DENY")
        ai = [decision(os.path.join(self.d, "ai.key"), scope)]                                    # signed by the wrong key
        self.assertEqual(P.access("HEALTHKIDZ", "LION_BEAT", "CHILD_DATA", "shared progress", c, ai, self.pub)[0], "DENY")
        real = [decision(self.founder, scope)]
        self.assertEqual(P.access("HEALTHKIDZ", "LION_BEAT", "CHILD_DATA", "shared progress", c, real, self.pub)[0], "ALLOW")
        self.assertEqual(P.access("HEALTHKIDZ", "LION_BEAT", "CHILD_DATA", "advertising", c, real, self.pub)[0], "DENY")

    def test_po03_heartaid_work_always_needs_the_founder(self):
        q = W.queue_at(os.path.join(self.d, "q.jsonl"))
        base = dict(project="HEARTAID", objective="o", origin="t", work_class="repair", base="b", branch="x",
                    allowed=["docs/*"], forbidden=[], required_proof=["tests"])
        with self.assertRaises(W.WorkRefused):
            W.create_job(q, job_id="JOB-H", **base)                                            # no standing authority
        j = W.create_job(q, job_id="JOB-H2", decision=decision(self.founder, {"jobId": "JOB-H2"}),
                         founder_public_key=self.pub, **base)
        self.assertEqual((j["authority"], j["gated"]), ("FOUNDER_DECISION", True))

    def test_po04_no_external_action_without_a_connector_receipt(self):
        q = W.queue_at(os.path.join(self.d, "q.jsonl"))
        j = {"jobId": "JOB-E", "status": "APPROVED_BY_RULING"}
        with self.assertRaises(W.WorkRefused):
            W.record_execution(q, dict(j), {"externalAction": "email_sent"})                  # "sent", says who?
        with self.assertRaises(W.WorkRefused):
            W.record_execution(q, dict(j), {"externalAction": "listing_published", "receipt": {"connector": "etsy"}})
        ok = W.record_execution(q, dict(j), {"externalAction": "artifact_published", "receipt": {
            "connector": "Artifact tool", "response": "Published ... at https://claude.ai/artifact/...",
            "verifiedBy": "read back; sha256 identical"}})
        self.assertEqual(ok["execution"]["receipt"]["connector"], "Artifact tool")


if __name__ == "__main__":
    unittest.main()
