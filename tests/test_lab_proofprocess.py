"""THE PROOF-CARRYING PROTOCOL ACROSS A REAL PROCESS BOUNDARY (Grand Discovery 8). The complete decision context must
survive: a valid proof crosses and its truth survives; every tampered, incomplete, incompatible, stale, unapproved,
mis-approved, replayed, reordered, superseded or no-longer-authorized proof is refused with its reason and its failing
DIMENSION; a receiver that dies around consumption is recovered by a signed status that returns the stored response or
fences the id; ordering comes from sender epoch and sequence, never from wall clocks; freshness is judged by the
receiver's clock within a stated skew, and a backward clock step never re-opens a consumed request.
RECOVERS: umbrella/lab/federation/proof_peer.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from umbrella.lab.federation.proof_peer import digest  # noqa: E402
from umbrella.lab.federation.remote import exchange  # noqa: E402
from umbrella.lab.microkernel.calculus import Grant  # noqa: E402
from umbrella.lab.proofcarrying import protocol as P  # noqa: E402

APPROVAL = {"action": "write", "capability": "status", "purpose": "repair", "parametersDigest": digest({"level": 2})}


def keypair():
    k = Ed25519PrivateKey.generate()
    return k, k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


class ProofProcess(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="u2pp-"); self.addCleanup(shutil.rmtree, self.d, True)
        self.key = keypair()
        self.read = Grant("A", "ask", "status", ["audit"])
        self.write = Grant("A", "write", "status", ["repair"], decision="FR-9", side_effects="PRODUCT_STATE")
        self.sock, self.store, self.n, self.seq, self.procs = os.path.join(self.d, "pp.sock"), os.path.join(self.d, "seen.jsonl"), 0, 0, []

    def start(self, offset=0.0, mode="ok", decision="CURRENT", grants=None, stale_evidence=False, approves=APPROVAL):
        now = time.time()
        cfg = {"trust": {"A": self.key[1]}, "policyVersion": "P7", "capabilityVersions": {"status": "1.2"}, "responder": "P", "clockOffset": offset,
               "grants": grants if grants is not None else [["A", "ask", "status", ["audit"], None, None, "NONE"], ["A", "write", "status", ["repair"], None, "FR-9", "PRODUCT_STATE"]],
               "evidence": {"sha256:abc": {}, "sha256:old": {"validUntil": now - 10 if stale_evidence else now + 3600}},
               "decisions": {"FR-9": dict({"status": decision}, **({"approves": approves} if approves else {}))}}
        path = os.path.join(self.d, "cfg.json")
        with open(path, "w") as f:
            json.dump(cfg, f)
        for p in self.procs:
            if p.poll() is None:
                p.kill()
            p.wait()
        ready = self.sock + ".ready"
        if os.path.exists(ready):
            os.remove(ready)
        p = subprocess.Popen([sys.executable, "-B", "-m", "umbrella.lab.federation.proof_peer", self.sock, path, self.store, mode], env=dict(os.environ, PYTHONPATH=ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.procs.append(p); self.addCleanup(lambda: (p.poll() is None and p.kill(), p.wait()))
        t = time.time() + 10
        while not os.path.exists(ready):
            self.assertLess(time.time(), t, "the proof peer did not start"); self.assertIsNone(p.poll())
            time.sleep(0.02)
        return p

    def request(self, epoch=1, seq=None, params=None, **over):
        self.n += 1
        if seq is None:
            self.seq += 1; seq = self.seq
        now = time.time(); params = params if params is not None else {}
        req = {"requestId": "R-%d-%f" % (self.n, now), "sender": "A", "capability": "status", "capabilityVersion": "1.2", "purpose": "audit", "policyVersion": "P7",
               "authorityProof": self.read.id, "provenance": {"origin": "sender process", "labels": ["builder-run"], "note": "\u00e5\u00e4\u00f6 \u2713"},
               "issuedAt": now, "expiresAt": now + 60, "evidenceDependencies": ["sha256:abc"], "action": "ask",
               "protocolVersion": "PC-1", "missionId": "M-%d" % self.n, "senderEpoch": epoch, "senderSeq": seq, "parameters": params, "parametersDigest": digest(params)}
        req.update(over)
        return req

    def write_request(self, **over):
        return self.request(action="write", purpose="repair", authorityProof=self.write.id, humanApproval="FR-9", params={"level": 2}, **over)

    def send(self, req, key=None, tamper=None):
        w = P.sign_request(req, (key or self.key)[0])
        if tamper:
            tamper(w["request"])
        try:
            return exchange(self.sock, w, deadline=5.0)
        except OSError:
            return None

    def status(self, rid, key=None):
        body = {"type": "STATUS", "requestId": rid, "sender": "A", "issuedAt": time.time()}
        return exchange(self.sock, P.sign_request(body, (key or self.key)[0]), deadline=5.0)

    def refused(self, r, code, dimension=None):
        self.assertIsNotNone(r, "no reply")
        self.assertEqual(r.get("state"), "REFUSED", r)
        self.assertTrue(any(w.startswith(code) for w in r.get("why", [])), r.get("why"))
        if dimension:
            self.assertEqual(r.get("verdict", {}).get(dimension), "FAIL", r.get("verdict"))

    def test_pp01_a_valid_proof_crosses_and_its_complete_context_and_truth_survive(self):
        """list items 1 and the carried context (identity, mission, target, parameters, provenance, epoch, timestamps)"""
        proc = self.start()
        req = self.write_request()
        r = self.send(req)
        self.assertEqual((r or {}).get("state"), "RESULT", r)
        resp = r["response"]
        self.assertEqual(P.accept_response(resp, req), [])
        self.assertEqual(resp["requestDigest"], digest(req))                                   # the answer is bound to THIS request's full content
        self.assertEqual((resp["truthStatus"], resp["receiver"]["pid"]), ("OBSERVATION", proc.pid))
        self.assertIn("not comparable", resp["receiverClock"])                                 # two clocks, never silently compared
        self.assertEqual(r["verdict"], {d: "PASS" for d in ("FORM", "CRYPTOGRAPHIC", "FRESHNESS", "ORDER", "EVIDENCE", "AUTHORIZATION")})
        self.assertFalse(P.present(resp, "VERIFICATION")["ok"])

    def test_pp02_changed_policy_substituted_authority_and_missing_elements_fail_closed(self):
        """items 2, 3, 5, 7, 16"""
        self.start()
        cases = [("policy version changed", self.request(policyVersion="P6"), "POLICY_VERSION_MISMATCH", "AUTHORIZATION"),
                 ("authority proof forged", self.request(authorityProof="G-000000000000"), "AUTHORITY_PROOF_MISMATCH", "AUTHORIZATION"),
                 ("authority proof substituted by another real grant", self.request(authorityProof=self.write.id), "AUTHORITY_PROOF_MISMATCH", "AUTHORIZATION"),
                 ("evidence dependency missing", self.request(evidenceDependencies=["sha256:nope"]), "EVIDENCE_DEPENDENCY_UNRESOLVED", "EVIDENCE"),
                 ("human approval absent", self.request(action="write", purpose="repair", authorityProof=self.write.id), "HUMAN_APPROVAL_REQUIRED", "AUTHORIZATION"),
                 ("incomplete context", {k: v for k, v in self.request().items() if k != "senderSeq"}, "INCOMPLETE_PROOF_CONTEXT", "FORM")]
        for name, req, code, dim in cases:
            with self.subTest(name):
                self.refused(self.send(req), code, dim)

    def test_pp03_target_or_parameters_changed_in_transit_are_refused(self):
        """item 4"""
        self.start()
        self.refused(self.send(self.request(), tamper=lambda r: r.update(capability="wipe")), "IDENTITY_PROOF_FAILED", "CRYPTOGRAPHIC")
        self.refused(self.send(self.request(params={"level": 1}), tamper=lambda r: r["parameters"].update(level=9)), "IDENTITY_PROOF_FAILED", "CRYPTOGRAPHIC")
        self.refused(self.send(self.request(params={"level": 1}, parametersDigest=digest({"level": 2}))), "PARAMETERS_DIGEST_MISMATCH", "CRYPTOGRAPHIC")

    def test_pp04_stale_evidence_is_judged_by_the_receiver_and_refused(self):
        """item 6"""
        self.start(stale_evidence=True)
        self.refused(self.send(self.request(evidenceDependencies=["sha256:old"])), "EVIDENCE_DEPENDENCY_STALE", "EVIDENCE")

    def test_pp05_an_approval_approves_one_thing_only(self):
        """item 8"""
        self.start()
        self.refused(self.send(self.request(action="write", purpose="repair", authorityProof=self.write.id, humanApproval="FR-9", params={"level": 9})), "HUMAN_APPROVAL_FOR_ANOTHER_ACTION", "AUTHORIZATION")
        self.start(approves=None)
        self.refused(self.send(self.write_request()), "HUMAN_APPROVAL_UNSCOPED", "AUTHORIZATION")

    def test_pp06_replayed_and_duplicated_deliveries_are_accepted_once_even_across_a_restart(self):
        """items 9 and 18"""
        self.start()
        req = self.write_request()
        self.assertEqual(self.send(req)["state"], "RESULT")
        self.refused(self.send(req), "REPLAYED_REQUEST", "ORDER")
        self.start()
        self.refused(self.send(req), "REPLAYED_REQUEST", "ORDER")

    def test_pp07_a_receiver_that_dies_around_consumption_is_recovered_by_a_signed_status(self):
        """item 10"""
        self.start(mode="die_after_accept")
        req = self.write_request()
        self.assertIsNone(self.send(req))                                                      # accepted, persisted, the reply lost
        self.start()
        st = self.status(req["requestId"])
        self.assertEqual(st.get("status"), "DONE")
        self.assertEqual((P.accept_response(st["response"], req), st["response"]["requestDigest"]), ([], digest(req)))
        self.refused(self.send(req), "REPLAYED_REQUEST")                                        # never executed a second time
        self.assertEqual(self.status(req["requestId"], key=keypair()).get("state"), "REFUSED")  # only the original sender may ask
        self.start(mode="die_before_accept")
        lost = self.write_request()
        self.assertIsNone(self.send(lost))                                                     # the receiver died BEFORE consuming it
        self.start()
        self.assertEqual(self.status(lost["requestId"]).get("status"), "NOT_DONE")             # ... and the id is now fenced
        self.refused(self.send(lost), "FENCED", "ORDER")                                       # a late delivery can never act after NOT_DONE

    def test_pp08_order_comes_from_sender_epoch_and_sequence_never_from_clocks(self):
        """items 11 and 19"""
        self.start()
        self.assertEqual(self.send(self.request(epoch=1, seq=3))["state"], "RESULT")
        self.refused(self.send(self.request(epoch=1, seq=2)), "OUT_OF_ORDER", "ORDER")          # reordered delivery
        self.assertEqual(self.send(self.request(epoch=2, seq=1))["state"], "RESULT")           # a newer writer epoch replaces the sender
        self.refused(self.send(self.request(epoch=1, seq=9)), "STALE_SENDER_EPOCH", "ORDER")    # the replaced (zombie) sender
        self.start()
        self.refused(self.send(self.request(epoch=1, seq=10)), "STALE_SENDER_EPOCH", "ORDER")   # remembered across a restart
        late = self.request(epoch=2, seq=5); late["issuedAt"] -= 30; late["expiresAt"] -= 30  # an EARLIER wall clock does not make it earlier in order
        self.assertEqual(self.send(late)["state"], "RESULT")

    def test_pp08b_a_newer_epoch_seen_only_in_a_refused_request_still_fences_the_old_one(self):
        """item 11, found by the boundary campaign: an authenticated request proves its epoch even when refused"""
        self.start()
        self.assertEqual(self.send(self.request(epoch=1, seq=1))["state"], "RESULT")
        self.refused(self.send(self.request(epoch=2, seq=1, policyVersion="P6")), "POLICY_VERSION_MISMATCH")   # the new writer's first request is refused ...
        self.refused(self.send(self.request(epoch=1, seq=2)), "STALE_SENDER_EPOCH", "ORDER")     # ... yet the zombie is already fenced
        self.start()
        self.refused(self.send(self.request(epoch=1, seq=3)), "STALE_SENDER_EPOCH", "ORDER")     # and stays fenced across a restart
        self.assertEqual(self.send(self.request(epoch=2, seq=1))["state"], "RESULT")             # the refused request consumed no sequence number

    def test_pp09_clocks_that_disagree_are_judged_by_the_receiver_within_a_stated_skew(self):
        """items 12, 13, 14"""
        self.start(offset=-20.0)
        self.assertEqual(self.send(self.request())["state"], "RESULT")                         # behind by 20 s: within the 30 s skew
        self.start(offset=-90.0)
        self.refused(self.send(self.request()), "FUTURE_REQUEST", "FRESHNESS")                 # behind by 90 s: the request looks issued in the future
        self.start(offset=+120.0)
        self.refused(self.send(self.request()), "EVIDENCE_STALE", "FRESHNESS")                 # ahead by 120 s: a 60 s request has expired

    def test_pp10_a_backward_clock_step_never_reopens_a_consumed_request(self):
        """item 15"""
        self.start()
        req = self.request()
        self.assertEqual(self.send(req)["state"], "RESULT")
        self.start(offset=-300.0)                                                              # the receiver's clock steps back 5 minutes
        self.refused(self.send(req), "REPLAYED_REQUEST", "ORDER")                              # the replay guard is not time-based
        self.refused(self.send(self.request()), "FUTURE_REQUEST", "FRESHNESS")                 # and fresh requests fail closed until clocks agree

    def test_pp11_unknown_fields_and_newer_protocol_versions_are_refused_not_ignored(self):
        """item 17"""
        self.start()
        self.refused(self.send(self.request(approvalOverride=True)), "UNKNOWN_FIELD", "FORM")
        self.refused(self.send(self.request(protocolVersion="PC-2")), "UNSUPPORTED_PROTOCOL_VERSION", "FORM")

    def test_pp12_a_cryptographically_valid_proof_stops_being_authorized_when_state_changes(self):
        """item 20"""
        self.start()
        self.assertEqual(self.send(self.write_request())["state"], "RESULT")
        self.start(decision="SUPERSEDED")                                                      # the human decision was superseded
        r = self.send(self.write_request())
        self.refused(r, "HUMAN_APPROVAL_REQUIRED", "AUTHORIZATION")
        self.assertEqual(r["verdict"]["CRYPTOGRAPHIC"], "PASS")                                # valid signature, no longer authorized
        self.start(grants=[])                                                                  # every grant revoked
        self.refused(self.send(self.request()), "AUTHORITY_DENIED", "AUTHORIZATION")


if __name__ == "__main__":
    unittest.main()
