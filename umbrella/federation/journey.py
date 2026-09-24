"""SYNERGY JOURNEY 1 (§021): REASON -> VERIFY -> EXPLAIN -> DECISION PACKET.

UMBRELLA assembles; it authors nothing. Every value in a packet comes from MIND, WHITEBOXX, the communicator or a
signed Founder decision, or is a routing fact (UNAVAILABLE). Disagreement is preserved, never resolved (§081).
"""
import os
import time

from ..rpc import Worker, WorkerUnavailable, WorkerProtocolError
from . import envelope as E
from .communicator import validate_explanation
from .decision import verify_decision
from .truth import check_emit, freshness, verification_from_kernel

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMM_HOST = os.path.join(HERE, "workers", "synthetic_communicator_host.py")
COMMUNICATORS = {"TEST-COMMUNICATOR-A"}


def _unknown_index(obj, path=""):
    """A STRUCTURAL index of MIND's own UNKNOWN labels -- found, never interpreted, so none can be lost in transit."""
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out += _unknown_index(v, "%s.%s" % (path, k) if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out += _unknown_index(v, "%s[%d]" % (path, i))
    elif isinstance(obj, str) and obj.startswith("UNKNOWN"):
        out.append({"path": path, "label": obj})
    return out


def build_packet(result, question, now=None):
    now = time.time() if now is None else now
    answered = result.get("outcome") in ("ANSWERED", "DECLINED", "ANSWERED_UNVERIFIED", "DECLINED_UNVERIFIED") \
        and result.get("systemResults")
    if answered:
        sr = result["systemResults"][0]
        mind = {"state": check_emit("MIND", "ADVISORY" if result["outcome"] in ("ANSWERED", "ANSWERED_UNVERIFIED")
                                    else "UNKNOWN"),
                "resultDigest": sr["resultDigest"], "candidate": sr["candidate"], "carriedVerbatim": True}
        unknowns = _unknown_index(sr["output"].get("structured"))
    else:
        mind = {"state": check_emit("UMBRELLA", "UNAVAILABLE"), "why": result.get("reasons", [])}
        unknowns = []
    verification = None
    if result.get("trust") == "UNVERIFIED_ADVISORY":               # R-02-004: WHITEBOXX was unavailable
        verification = {"state": "UNAVAILABLE", "claimId": None, "scope": "none -- WHITEBOXX unavailable",
                        "freshness": "UNKNOWN_TIMESTAMP", "by": "(WHITEBOXX unavailable)"}
    elif result.get("verification") is not None:
        c = result["claim"]
        verification = {"state": verification_from_kernel(result["verification"]), "claimId": c["claimId"],
                        "scope": "provenance, integrity and currentness -- never truth",
                        "freshness": freshness(c["assertedAt"], c["validForSeconds"], now),
                        "by": "WHITEBOXX %s" % result["verification"]["candidate"][:7]}
    status = "RECOMMENDATION" if (mind["state"] == "ADVISORY" and verification is not None
                                  and verification["state"] == "VERIFIED") else "NOT_VERIFIED"
    if result.get("trust") == "UNVERIFIED_ADVISORY" and mind["state"] == "ADVISORY":
        status = "UNVERIFIED_ADVISORY"
    return {"packetId": "PKT-" + os.urandom(8).hex(), "question": question, "mind": mind,
            "verification": verification, "unknowns": unknowns, "status": status, "decision": None,
            "explanation": None, "captain": "NOT_CONNECTED / CONTRACT_READY",
            "provenance": [{"step": "reason", "by": "MIND %s" % (mind.get("candidate", "")[:7] or "(unavailable)")},
                           {"step": "carry", "by": "UMBRELLA (claim carrier, authors nothing)"},
                           {"step": "verify", "by": verification["by"] if verification else "(not performed)"}]}


def admit_records(whiteboxx, envelopes, product_keys):
    """JOURNEYS 2-3 (§022, §023): WHITEBOXX adjudicates every product record first; only VERIFIED ones may be
    reasoned on. Every record keeps its own state -- none is flattened into another's."""
    out = []
    for env in envelopes:
        key = product_keys.get(env.get("caller")) if isinstance(env, dict) else None
        if key is None:
            out.append({"messageId": (env or {}).get("messageId"), "state": "FAILED", "why": ["unknown product"],
                        "eligible": False})
            continue
        v, _ = whiteboxx.verify_product_record(env, key)
        out.append({"messageId": env.get("messageId"), "state": v["state"], "why": v.get("why", []),
                    "eligible": v["state"] == "VERIFIED", "verdictBy": "WHITEBOXX %s" % v["candidate"][:7]})
    return out


def completeness(packet):
    """§043: say exactly which layers are present. Never 'complete' unless every layer is."""
    layers = {"reasoning": packet["mind"]["state"] not in ("UNAVAILABLE", "BLOCKED_EXTERNAL"),
              "verification": packet["verification"] is not None and packet["verification"]["state"] not in
              ("UNKNOWN", "TIMEOUT"),
              "explanation": (packet.get("explanation") or {}).get("state") == "FAITHFUL"}
    return {"layers": layers, "state": "COMPLETE" if all(layers.values()) else "PARTIAL"}


def why_may_this_be_said(packet):
    """§061: for every statement in a packet, the evidence and authority that allow it to be said."""
    reasons = {"mind": "MIND produced it (%s); state %s" % (packet["mind"].get("candidate", "unavailable")[:7],
                                                           packet["mind"]["state"])}
    if packet["verification"]:
        reasons["verification"] = "WHITEBOXX kernel verdict %s on claim %s" % (packet["verification"]["state"],
                                                                              packet["verification"]["claimId"])
    for i, u in enumerate(packet["unknowns"]):
        reasons["unknown:%d" % i] = "MIND's own label %s at %s" % (u["label"], u["path"])
    reasons["status"] = ("a signed Founder decision %s" % packet["decision"]["decision"]["decisionId"]
                         if packet["status"] == "DECIDED" else "derived from the states above; no decision exists")
    return reasons


class Federation:
    def __init__(self, state_dir, communicator_mode="honest", with_communicator=True, timeout=60.0):
        os.makedirs(state_dir, exist_ok=True)
        self.dir, self.comm = state_dir, None
        self.registry = {}
        if with_communicator:
            self.comm = Worker(COMM_HOST, {"COMM_MODE": communicator_mode,
                                           "COMM_KEY": os.path.join(state_dir, "communicator.key")}, timeout=timeout)
            hello, _ = self.comm.call("hello")
            self.registry[hello["node_id"]] = {"role": hello["role"], "publicKey": hello["publicKey"]}
        self.inbox = E.Recipient("UMBRELLA", self.registry, state_dir)

    def capabilities(self, umbrella, captain=None):
        """§011: what is actually available right now -- asked, not assumed."""
        caps = {"MIND": umbrella.systems["MIND"].state, "WHITEBOXX": umbrella.systems["WHITEBOXX"].state,
                "COMMUNICATOR (synthetic TEST-COMMUNICATOR-A)": "CONNECTED" if self.comm and self.comm.alive()
                else "UNAVAILABLE"}
        if captain is None or captain.state != "CONNECTED":
            caps["CAPTAIN_MIND"] = "UNAVAILABLE" if captain is not None else "NOT_ONBOARDED"
            caps["CAPTAIN_COMMUNICATION"] = "UNKNOWN"
        else:
            caps["CAPTAIN_MIND"] = "CONNECTED_READONLY"
            caps["CAPTAIN_COMMUNICATION"] = captain.communication()["state"]
        return caps

    def captain_line(self, captain):
        """What a packet may say about Captain -- exactly what Captain says about itself."""
        if captain is None or captain.state != "CONNECTED":
            return "CAPTAIN_MIND not reachable; nothing is said on Captain's behalf"
        c = captain.communication()
        return "CAPTAIN_MIND CONNECTED_READONLY; communication %s (%s)" % (c["state"], c["because"])

    def explain(self, packet):
        if self.comm is None or not self.comm.alive():
            packet["explanation"] = {"state": "UNAVAILABLE", "note": "machine-readable packet only"}
            return packet
        try:
            env, _ = self.comm.call("explain", {"packet": packet, "correlationId": packet["packetId"],
                                                "nonce": os.urandom(12).hex()})
        except (WorkerUnavailable, WorkerProtocolError) as e:        # a timeout is never an explanation
            packet["explanation"] = {"state": "UNAVAILABLE", "why": str(e)}
            return packet
        failures, accepted = self.inbox.accept(env)
        if failures:
            packet["explanation"] = {"state": "REFUSED", "why": failures}
            return packet
        violations = validate_explanation(packet, accepted["body"]["explanation"], COMMUNICATORS)
        packet["explanation"] = ({"state": "REFUSED", "why": violations} if violations else
                                 {"state": "FAITHFUL", "by": accepted["caller"], "messageId": accepted["messageId"],
                                  "statements": accepted["body"]["explanation"]["statements"]})
        return packet

    def attach_decision(self, packet, signed, founder_public_key, used):
        why = verify_decision(signed, founder_public_key, {"packetId": packet["packetId"]}, used=used)
        if why:
            return why
        used.add(signed["decision"]["decisionId"])
        packet["decision"], packet["status"] = signed, "DECIDED"
        return []

    def stop(self):
        if self.comm:
            self.comm.stop()
