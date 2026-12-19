"""A PROOF-CARRYING PEER IN ITS OWN PROCESS.   python3 -m umbrella.lab.federation.proof_peer SOCKET CONFIG STORE [MODE]
The protocol alone is a pure validator: it accepts the same signed request every time within its freshness window
(Grand Discovery 8 probe). This peer is the stateful receiver a real deployment needs, and it FAILS CLOSED:
  FORM           strict schema (an unknown field or a newer protocol version is refused, never ignored)
  CRYPTOGRAPHIC  the sender's signature over the whole request; the parameters bound by their digest
  FRESHNESS      the request's window and every evidence dependency's lifetime, judged by THIS process's clock
  ORDER          ONLY the sender's writer epoch and sequence number -- wall clocks are never used to order anything;
                 a replaced sender (older epoch), an out-of-order sequence and a replayed id are refused
  EVIDENCE       every dependency resolved and not stale
  AUTHORIZATION  policy and capability versions, the authority proof, a CURRENT and correctly SCOPED human approval,
                 all against the CURRENT configuration (a cryptographically valid proof can stop being authorized)
Accepting persists the request id, sender epoch and sequence, and the response (fsync) BEFORE any reply. A signed STATUS
query returns a stored response (DONE) or fences the id (NOT_DONE: a late delivery is then refused forever).
Modes: ok | die_after_accept | die_before_accept (receiver restarts around consumption; test hooks)."""
import hashlib
import json
import os
import socket
import sys
import threading
import time

from ...canonical import canonical
from ..microkernel.calculus import Authority, Grant
from ..proofcarrying import protocol as P
from .peer_server import FRAME_DEADLINE, reply
from .remote import recv_frame

PROTOCOL_VERSION = "PC-1"
PEER_FIELDS = ("protocolVersion", "missionId", "senderEpoch", "senderSeq", "parameters", "parametersDigest")
ALLOWED = set(P.REQ_PROOF) | set(PEER_FIELDS) | {"humanApproval"}
DIMENSIONS = {"FORM": ("INCOMPLETE_PROOF_CONTEXT", "MALFORMED_FIELD", "UNKNOWN_FIELD", "UNSUPPORTED_PROTOCOL_VERSION", "REQUEST_TOO_LARGE"),
              "CRYPTOGRAPHIC": ("IDENTITY_PROOF_FAILED", "UNKNOWN_SENDER", "PARAMETERS_DIGEST_MISMATCH"),
              "FRESHNESS": ("FRESHNESS_WINDOW_INVALID", "EVIDENCE_STALE", "FUTURE_REQUEST"),
              "ORDER": ("STALE_SENDER_EPOCH", "OUT_OF_ORDER", "REPLAYED_REQUEST", "FENCED"),
              "EVIDENCE": ("EVIDENCE_DEPENDENCY_UNRESOLVED", "EVIDENCE_DEPENDENCY_STALE"),
              "AUTHORIZATION": ("POLICY_VERSION_MISMATCH", "CAPABILITY_VERSION_MISMATCH", "AUTHORITY_DENIED", "AUTHORITY_PROOF_MISMATCH", "HUMAN_APPROVAL")}


def digest(obj):
    return "sha256:" + hashlib.sha256(canonical(obj)).hexdigest()


def verdict(why):
    """Each dimension separately: PASS, FAIL, or NOT_EVALUATED when a form failure stopped evaluation."""
    out = {d: ("FAIL" if any(w.startswith(p) for w in why for p in prefixes) else "PASS") for d, prefixes in DIMENSIONS.items()}
    if out["FORM"] == "FAIL":
        out = {d: (v if d == "FORM" else "NOT_EVALUATED") for d, v in out.items()}
    return out


class ProofPeer:
    def __init__(self, cfg, store_path, mode="ok"):
        self.cfg, self.store_path, self.mode, self.lock = cfg, store_path, mode, threading.Lock()
        self.auth = Authority()
        for who, action, resource, purposes, until, decision, side_effects in cfg["grants"]:
            self.auth.issue(Grant(who, action, resource, purposes, until=until, decision=decision, side_effects=side_effects))
        self.evidence = {e: {} for e in cfg["evidence"]} if isinstance(cfg["evidence"], list) else cfg["evidence"]
        self.accepted, self.fenced, self.order = {}, set(), {}                 # order: sender -> (epoch, last seq)
        if os.path.exists(store_path):
            with open(store_path) as f:
                for line in f:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        break                                                # a torn last line never became durable
                    if r["kind"] == "ACCEPTED":
                        self.accepted[r["requestId"]] = r["response"]
                        e, s = self.order.get(r["sender"], (0, 0))
                        self.order[r["sender"]] = (r["epoch"], r["seq"]) if r["epoch"] > e else (e, max(s, r["seq"]))
                    elif r["kind"] == "FENCED":
                        self.fenced.add(r["requestId"])
                    elif r["kind"] == "EPOCH":
                        e, s = self.order.get(r["sender"], (0, 0))
                        if r["epoch"] > e:
                            self.order[r["sender"]] = (r["epoch"], 0)

    def now(self):
        return time.time() + float(self.cfg.get("clockOffset", 0))              # THIS process's clock (the offset is a test hook)

    def persist(self, rec):
        with open(self.store_path, "a") as f:
            f.write(json.dumps(rec, sort_keys=True) + "\n")
            f.flush(); os.fsync(f.fileno())

    def form(self, r):
        why = ["UNKNOWN_FIELD: %s" % k for k in sorted(set(r) - ALLOWED)]
        missing = [k for k in PEER_FIELDS if k not in r]
        if missing:
            why.append("INCOMPLETE_PROOF_CONTEXT: missing %s" % ", ".join(missing))
        elif r["protocolVersion"] != PROTOCOL_VERSION:
            why.append("UNSUPPORTED_PROTOCOL_VERSION: %s (this receiver speaks %s)" % (r["protocolVersion"], PROTOCOL_VERSION))
        elif not (isinstance(r["senderEpoch"], int) and isinstance(r["senderSeq"], int) and isinstance(r["parameters"], dict) and isinstance(r["parametersDigest"], str)):
            why.append("MALFORMED_FIELD: senderEpoch/senderSeq must be integers, parameters an object")
        return why

    def learn_epoch(self, r):
        """A correctly signed request proves its writer epoch exists: a newer epoch fences the older one at once, durably."""
        with self.lock:
            e, s = self.order.get(r["sender"], (0, 0))
            if r["senderEpoch"] > e:
                self.persist({"kind": "EPOCH", "sender": r["sender"], "epoch": r["senderEpoch"]})
                self.order[r["sender"]] = (r["senderEpoch"], 0)

    def order_check(self, r):
        rid, sender, e, s = r["requestId"], r["sender"], r["senderEpoch"], r["senderSeq"]
        if rid in self.fenced:
            return ["FENCED: a status query already closed %s as not done" % rid]
        if rid in self.accepted:
            return ["REPLAYED_REQUEST: %s was already accepted -- a request id is accepted at most once" % rid]
        last_e, last_s = self.order.get(sender, (0, 0))
        if e < last_e:
            return ["STALE_SENDER_EPOCH: %s epoch %d, a newer writer epoch %d has been seen" % (sender, e, last_e)]
        if e == last_e and s <= last_s:
            return ["OUT_OF_ORDER: %s epoch %d sequence %d, already at %d (order comes from sequence numbers, never from clocks)" % (sender, e, s, last_s)]
        return []

    def status(self, frame, conn):
        body = frame["request"]; rid = body.get("requestId")
        key = self.cfg["trust"].get(body.get("sender"))
        try:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(bytes.fromhex(frame["signature"]), canonical(body))
        except Exception:                                                  # noqa: BLE001
            reply(conn, {"requestId": rid, "state": "REFUSED", "why": ["STATUS_UNVERIFIED: only the original sender may ask"]})
            return
        with self.lock:
            if rid in self.accepted:
                reply(conn, {"requestId": rid, "status": "DONE", "response": self.accepted[rid]}); return
            self.persist({"kind": "FENCED", "requestId": rid}); self.fenced.add(rid)   # NOT_DONE must mean never
        reply(conn, {"requestId": rid, "status": "NOT_DONE", "fenced": True})

    def handle(self, conn):
        with conn:
            conn.settimeout(FRAME_DEADLINE)
            try:
                frame = recv_frame(conn)
            except (OSError, ValueError):
                return
            received_at = self.now()
            req = frame.get("request") if isinstance(frame, dict) else None
            if isinstance(req, dict) and req.get("type") == "STATUS":
                return self.status(frame, conn)
            rid = req.get("requestId") if isinstance(req, dict) else None
            if self.mode == "die_before_accept":
                os._exit(7)                                                  # the receiver dies before consuming the request
            why = self.form(req) if isinstance(req, dict) else ["INCOMPLETE_PROOF_CONTEXT: no request"]
            if not why:
                why = P.accept_request(frame, self.cfg["trust"], self.auth, self.cfg["policyVersion"], self.cfg["capabilityVersions"], self.evidence, self.cfg["decisions"], received_at)
                if not any(w.startswith(("INCOMPLETE_PROOF_CONTEXT", "MALFORMED_FIELD", "REQUEST_TOO_LARGE")) for w in why):
                    if not any(w.startswith(("IDENTITY_PROOF_FAILED", "UNKNOWN_SENDER")) for w in why):
                        self.learn_epoch(req)                                # AUTHENTICATED, even if refused: its epoch exists (boundary campaign finding)
                    if digest(req["parameters"]) != req["parametersDigest"]:
                        why.append("PARAMETERS_DIGEST_MISMATCH: the parameters are not the ones the digest names")
                    with self.lock:
                        why += self.order_check(req)
            with self.lock:
                if not why:
                    why = self.order_check(req)                              # re-checked under the lock that also records acceptance
                    if not why:
                        resp = P.make_response(req, self.cfg["responder"], "OBSERVATION", "status of %s" % req["capability"], req["evidenceDependencies"], {"origin": self.cfg["responder"]},
                                               "low: a single observation", self.cfg["policyVersion"], "SUCCEEDED", now=received_at)
                        resp.update(requestDigest=digest(req), receivedAt=received_at, receiverClock="the receiving process's wall clock -- not comparable with the sender's; ordering uses sender epoch and sequence only",
                                    receiver={"responder": self.cfg["responder"], "protocolVersion": PROTOCOL_VERSION, "pid": os.getpid()})
                        self.persist({"kind": "ACCEPTED", "requestId": rid, "sender": req["sender"], "epoch": req["senderEpoch"], "seq": req["senderSeq"], "response": resp})   # BEFORE any reply
                        self.accepted[rid] = resp
                        e, s = self.order.get(req["sender"], (0, 0))
                        self.order[req["sender"]] = (req["senderEpoch"], req["senderSeq"]) if req["senderEpoch"] > e else (e, req["senderSeq"])
            if why:
                reply(conn, {"requestId": rid, "state": "REFUSED", "why": why, "verdict": verdict(why), "receivedAt": received_at})
                return
            if self.mode == "die_after_accept":
                os._exit(8)                                                  # accepted and persisted; the reply is lost
            reply(conn, {"requestId": rid, "state": "RESULT", "response": resp, "verdict": verdict([])})


def main(sock_path, config_path, store_path, mode="ok"):
    with open(config_path) as f:
        peer = ProofPeer(json.load(f), store_path, mode)
    if os.path.exists(sock_path):
        os.unlink(sock_path)
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(sock_path); srv.listen(64)
    with open(sock_path + ".ready", "w") as f:
        f.write(str(os.getpid()))
    while True:
        conn, _ = srv.accept()
        threading.Thread(target=peer.handle, args=(conn,), daemon=True).start()


if __name__ == "__main__":
    main(*sys.argv[1:5])
