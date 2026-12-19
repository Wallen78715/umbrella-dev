"""FEDERATION MICROKERNEL (Frontier 146). The core owns exactly: identities, authority (the calculus), routing, mission
state, evidence references. Everything else -- peers, adapters, presentation -- is a module the core calls through a
handler. A READ_ONLY mission is physically incapable of a write: the mission type restricts the actions the kernel will
even evaluate (§023). Side effects are declared and checked (§108). Illegal lifecycle transitions are rejected (§055)."""
import hashlib
import json
import time

from .calculus import Authority
from ..vocabulary import ACTIONS, ACTION_RANK  # noqa: F401  (one vocabulary for every lab, §154)

_R0 = frozenset(a for a, r in ACTION_RANK.items() if r == 0)             # read, ask, answer: never consequential

MISSION_TYPES = {"READ_ONLY": {"actions": set(_R0), "sideEffects": {"NONE"}}, "ADVISORY": {"actions": set(_R0) | {"advise"}, "sideEffects": {"NONE"}},   # DERIVED from the shared
                 "VERIFY": {"actions": set(_R0) | {"verify"}, "sideEffects": {"NONE"}}, "STATE_CHANGING": {"actions": set(_R0) | {"write"}, "sideEffects": {"NONE", "LOCAL_STATE", "PRODUCT_STATE"}},   # vocabulary: a
                 "EXTERNAL_EFFECT": {"actions": set(_R0) | {"write", "execute", "act"}, "sideEffects": {"NONE", "LOCAL_STATE", "PRODUCT_STATE", "EXTERNAL"}}}   # hard-coded list drifted (differential F1)
STEP_FIELDS = ("who", "action", "resource", "purpose", "peer")


def malformed(step):
    """Every field the kernel reads, checked before it is read (differential F2: a malformed step crashed the kernel)."""
    if not isinstance(step, dict):
        return ["step"]
    return [k for k in STEP_FIELDS if not isinstance(step.get(k), str)]
TRANSITIONS = {"PREPARED": {"AUTHORIZED", "REFUSED"}, "AUTHORIZED": {"RUNNING", "REFUSED"}, "RUNNING": {"SUCCEEDED", "FAILED", "OUTCOME_UNKNOWN", "REFUSED"},
               "SUCCEEDED": set(), "FAILED": set(), "OUTCOME_UNKNOWN": {"SUCCEEDED", "FAILED"}, "REFUSED": set()}


class IllegalTransition(RuntimeError):
    pass


class Breaker:
    """FAILURE ISOLATION per peer (the differential's S16). CLOSED -> OPEN after `threshold` consecutive peer failures
    (a crash or an unknown outcome); OPEN refuses without calling; after `cooldown` one probe is allowed (HALF_OPEN) and
    only a NON-CONSEQUENTIAL step may be that probe; success closes, failure reopens and restarts the cooldown.
    Nothing is ever retried: the breaker only refuses. Breaker state is runtime state and resets on restart."""

    def __init__(self, threshold=3, cooldown=30.0):
        self.threshold, self.cooldown, self.state, self.failures, self.opened_at, self.probing = threshold, cooldown, "CLOSED", 0, None, False

    def allow(self, now, consequential):
        if self.state == "OPEN":
            if now - self.opened_at < self.cooldown:
                return False, "CIRCUIT_OPEN since %.0fs: the peer is isolated after %d consecutive failures" % (now - self.opened_at, self.failures)
            self.state = "HALF_OPEN"
        if self.state == "HALF_OPEN":
            if consequential:
                return False, "CIRCUIT_HALF_OPEN: only a non-consequential step may probe a recovering peer"
            if self.probing:
                return False, "CIRCUIT_HALF_OPEN: one probe at a time"
            self.probing = True
        return True, None

    def record(self, ok, now):
        self.probing = False
        if ok:
            self.state, self.failures = "CLOSED", 0
            return
        self.failures += 1
        if self.state == "HALF_OPEN" or self.failures >= self.threshold:
            self.state, self.opened_at = "OPEN", now


class Microkernel:
    def __init__(self):
        self.identities, self.authority, self.missions, self.evidence, self.handlers, self.log = {}, Authority(), {}, {}, {}, []
        self.executed = set()                                                # (mission, step) already executed: a duplicate is refused, never re-run
        self.breakers = {}                                                   # per-peer failure isolation (differential S16)

    # identity
    def register_identity(self, peer_id, public_key, handler=None, role="PRODUCT"):
        self.identities[peer_id] = {"publicKey": public_key, "registeredAt": time.time(), "role": role}
        if handler is not None:
            self.handlers[peer_id] = handler

    # mission state machine
    def prepare(self, mission_id, mission_type, requester, steps):
        assert mission_type in MISSION_TYPES
        self.missions[mission_id] = {"type": mission_type, "requester": requester, "steps": list(steps), "state": "PREPARED", "history": ["PREPARED"], "results": {}}
        return self.missions[mission_id]

    def transition(self, mission_id, to):
        m = self.missions[mission_id]
        if to not in TRANSITIONS[m["state"]]:
            raise IllegalTransition("%s -> %s is not a legal mission transition" % (m["state"], to))
        m["state"] = to
        m["history"].append(to)
        return m

    # evidence references (content-addressed)
    def attach_evidence(self, blob):
        raw = json.dumps(blob, sort_keys=True, separators=(",", ":")).encode()
        ref = "sha256:" + hashlib.sha256(raw).hexdigest()
        self.evidence[ref] = raw
        return ref

    def evidence_ok(self, ref):
        raw = self.evidence.get(ref)
        return raw is not None and ref == "sha256:" + hashlib.sha256(raw).hexdigest()

    # routing
    def route(self, mission_id, step, now=None, context=None):
        """One step: identity -> mission type -> authority verdict (fresh) -> handler -> side-effect check -> evidence."""
        now = time.time() if now is None else now
        bad = malformed(step)
        if bad:
            return self._refuse({"mission": mission_id, "step": step, "at": now}, "MALFORMED_STEP: %s" % ", ".join(bad))
        m = self.missions[mission_id]
        who, action, resource, purpose, peer = step["who"], step["action"], step["resource"], step["purpose"], step["peer"]
        rec = {"mission": mission_id, "step": step, "at": now}
        if who not in self.identities or peer not in self.identities:
            return self._refuse(rec, "UNKNOWN_IDENTITY")
        if m["state"] != "RUNNING":
            return self._refuse(rec, "MISSION_NOT_RUNNING (%s)" % m["state"])
        allowed = MISSION_TYPES[m["type"]]
        if action not in allowed["actions"]:
            return self._refuse(rec, "MISSION_TYPE_FORBIDS_ACTION: a %s mission cannot %s" % (m["type"], action))
        v = self.authority.permits(who, action, resource, purpose, now, context, {k: x["state"] for k, x in self.missions.items()}, context.get("decisions") if context else None)
        rec["verdict"] = v
        if not v["permitted"]:
            return self._refuse(rec, "AUTHORITY_DENIED: " + "; ".join(v["why"]))
        if v["sideEffects"] not in allowed["sideEffects"]:
            return self._refuse(rec, "MISSION_TYPE_FORBIDS_SIDE_EFFECT: %s in a %s mission" % (v["sideEffects"], m["type"]))
        handler = self.handlers.get(peer)
        if handler is None:
            return self._refuse(rec, "PEER_UNAVAILABLE")
        key = (mission_id, step.get("id") or "%s:%s" % (resource, action))
        if key in self.executed:
            return self._refuse(rec, "DUPLICATE_EXECUTION: %s already ran in %s" % (key[1], mission_id))
        breaker = self.breakers.setdefault(peer, Breaker())
        allowed, why = breaker.allow(now, ACTION_RANK.get(action, 9) >= ACTION_RANK["write"])
        if not allowed:
            return self._refuse(rec, why)                                    # refused WITHOUT calling the peer
        self.executed.add(key)
        self._before_handler(mission_id, key, step)                          # a durable kernel persists EXECUTING HERE: after every refusal check
        try:
            out = handler(action, resource, purpose, request_id="%s:%s" % key) if getattr(handler, "wants_request_id", False) else handler(action, resource, purpose)
        except TimeoutError as e:
            breaker.record(False, now)
            rec.update(state="OUTCOME_UNKNOWN", why="OUTCOME_UNKNOWN: %s; the peer may still act -- never retried blindly" % (str(e) or "no answer within the deadline"))   # the cause travels (two-process finding)
            self.log.append(rec)
            return rec
        except Exception as e:                                             # noqa: BLE001
            breaker.record(False, now)
            return self._refuse(rec, "PEER_FAILED: %r" % e, state="FAILED")
        breaker.record(True, now)
        if out.get("state") == "REFUSED":                                    # the peer refused (e.g. an unverifiable request): never a result
            return self._refuse(rec, "PEER_REFUSED: %s" % out.get("why"))
        if out.get("state") == "UNKNOWN":                                    # differential F4: 'I do not know' is an answer, never a result
            rec.update(state="UNKNOWN", why="PEER_ANSWERED_UNKNOWN")
            self.log.append(rec)
            return rec
        declared, observed = v["sideEffects"], out.get("sideEffects", "NONE")
        if observed != declared:
            return self._refuse(rec, "SIDE_EFFECT_VIOLATION: declared %s, observed %s" % (declared, observed), state="FAILED")
        if out.get("for") is not None and out["for"] != resource:
            return self._refuse(rec, "RESULT_MISBOUND: the peer answered for %s, not %s" % (out["for"], resource), state="FAILED")     # LIAR peer
        if out.get("requestId") is not None and out["requestId"] != key[1]:
            return self._refuse(rec, "REPLAYED_RESPONSE: the peer returned an answer for %s" % out["requestId"], state="FAILED")       # REPLAY peer
        max_age = step.get("maxAge")
        if max_age is not None and out.get("observedAt") is not None and now - out["observedAt"] > max_age:
            return self._refuse(rec, "STALE_OBSERVATION: observed %.0fs ago, limit %.0fs" % (now - out["observedAt"], max_age), state="FAILED")   # STALE peer
        if out.get("grants"):
            rec["ignoredAuthorityInResponse"] = out["grants"]                 # AUTHORITY BAIT: nothing in a response can grant anything
        claimed = out.get("truthStatus", "ASSERTION")
        role = self.identities[peer]["role"]
        truth = claimed if (claimed != "VERIFICATION" or role == "VERIFIER") else "ASSERTION"   # CONFIDENCE peer: certainty without a verifier's role is an assertion
        ref = self.attach_evidence({"mission": mission_id, "step": step, "result": out.get("result"), "truthStatus": truth, "grant": v["grant"], "temporal": v["temporal"], "at": now})
        rec.update({"state": "RESULT", "result": out.get("result"), "evidence": ref})
        m["results"][resource] = ref
        self.log.append(rec)
        return rec

    def _before_handler(self, mission_id, key, step):
        """Called once every refusal check has passed, immediately before the handler runs. In-memory kernels do nothing."""

    def _refuse(self, rec, why, state="REFUSED"):
        rec.update({"state": state, "why": why})
        self.log.append(rec)
        return rec
