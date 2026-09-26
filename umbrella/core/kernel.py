"""THE FEDERATION KERNEL ROUTER (Track 2 §005, §026, §030, §034, §037, §047-§048).

route(): strict envelope -> explicit authority (the CALLER may ask this target/capability for this purpose) ->
capability bound to the target's registered IDENTITY -> no cycle, bounded depth -> the peer called in isolation
(a crash is UNAVAILABLE; no answer within the timeout is TIMEOUT_OUTCOME_UNKNOWN -- neither failure nor success) ->
the response validated -> every step traced. The kernel refuses with reasons; it never answers for a peer.
"""
import threading
import time

from . import envelope as E
from .resilience import Breaker, InFlight

KERNEL = "UMBRELLA_KERNEL"


class KernelError(ValueError):
    pass


class Kernel:
    def __init__(self, authority, max_depth=4, failure_threshold=3, cooldown=30.0, max_inflight=8):
        self.authority, self.max_depth = authority, max_depth
        self.peers, self.guard, self.trace, self._requests = {}, E.ReplayGuard(), [], {}
        self.breakers, self._bargs, self.inflight = {}, (failure_threshold, cooldown), InFlight(max_inflight)
        self.observers, self.quarantine = [], {}                        # §094/§095: runtime monitor hooks
        self.keys_in_flight, self._klock = set(), threading.Lock()       # §023: never two live calls with one key
        self._post = lambda r: r                                          # identity; a test hook to simulate a defect

    def register(self, peer):
        idt = peer.identity
        if not all(idt.get(k) for k in ("systemId", "artifact", "adapter", "role")):
            raise KernelError("identity binds systemId, artifact, adapter and role")
        if idt["systemId"] in self.peers:                                  # §048: a name is not an identity
            raise KernelError("IDENTITY_COLLISION: %s is already registered" % idt["systemId"])
        self.peers[idt["systemId"]] = peer

    def unregister(self, system_id):
        self.peers.pop(system_id, None)

    def _refuse(self, env, state, reason):
        r = {"requestId": env.get("requestId", "?"), "responder": KERNEL, "capability": env.get("targetCapability", "?"),
             "state": state, "result": None, "truthState": "NONE", "provenance": [KERNEL], "evidenceRefs": [],
             "freshness": "CURRENT", "warnings": [], "refusalReason": reason, "uncertainty": None, "timingMs": 0,
             "degraded": state != "REFUSED"}
        self._log(env, state, reason)
        return r

    def _log(self, env, state, reason=None, served=None):
        self.trace.append({"requestId": env.get("requestId"), "traceId": env.get("traceId"), "parent": env.get("parentRequest"),
                           "from": env.get("sourceSystem"), "to": env.get("targetSystem"),
                           "capability": env.get("targetCapability"), "state": state, "reason": reason,
                           "purpose": env.get("purpose"), "principal": env.get("principal"), "servedBy": served})

    def _chain(self, env):
        seen, cur = [], env.get("parentRequest")
        while cur:
            parent = self._requests.get(cur)
            if parent is None:
                break
            seen.append(parent)
            cur = parent.get("parentRequest")
        return seen

    def route(self, env, now=None):
        """Route, then let every observer check the kernel boundary; a violation fails CLOSED and quarantines the route."""
        key = (env.get("sourceSystem"), env.get("targetSystem"), env.get("targetCapability"))
        if key in self.quarantine:
            return self._refuse(env, "REFUSED", "INCIDENT_QUARANTINE: %s" % self.quarantine[key])
        ctx = {"raw": None}
        out = self._route(env, now, ctx)
        for obs in self.observers:
            incident = obs(env, ctx["raw"], out)
            if incident:
                self.quarantine[key] = incident["incidentId"]
                return self._refuse(env, "REFUSED", "INCIDENT: %s (%s)" % (incident["invariants"], incident["incidentId"]))
        return out

    def _route(self, env, now, ctx):
        errs = E.validate_request(env, self.guard, now)
        if errs:
            return self._refuse(env, "REFUSED", "ENVELOPE: " + "; ".join(errs))
        verdict, why = self.authority.decide(env["sourceSystem"], "ask", env["targetSystem"], env["targetCapability"],
                                             env["purpose"])
        if verdict != "ALLOW":
            return self._refuse(env, "REFUSED", "AUTHORITY: " + why)
        peer = self.peers.get(env["targetSystem"])
        if peer is None:
            return self._refuse(env, "UNAVAILABLE", "PEER_NOT_CONNECTED: %s" % env["targetSystem"])
        if env["targetCapability"] not in peer.capabilities:              # §047: only its own registered capabilities
            return self._refuse(env, "REFUSED", "NO_CAPABILITY: %s does not offer %s" % (env["targetSystem"], env["targetCapability"]))
        rank = {s: i for i, s in enumerate(E.SENSITIVITY)}                # §042: never above what the peer handles
        ceiling = peer.identity.get("maxSensitivity", "INTERNAL")
        if rank.get(env["sensitivity"], 99) > rank.get(ceiling, -1):
            return self._refuse(env, "REFUSED", "SENSITIVITY_EXCEEDS_PEER: a %s request to a peer declared for %s" % (env["sensitivity"], ceiling))
        served = "%s@%s" % (peer.identity["systemId"], peer.identity.get("artifact"))   # §066: captured at DISPATCH
        chain = self._chain(env)
        if len(chain) >= self.max_depth:
            return self._refuse(env, "REFUSED", "DEPTH_EXCEEDED: %d" % len(chain))
        if env["targetSystem"] in {p["sourceSystem"] for p in chain} | {p["targetSystem"] for p in chain}:
            return self._refuse(env, "REFUSED", "CYCLE_REFUSED: %s is already in this call chain" % env["targetSystem"])
        sid, t = env["targetSystem"], time.time() if now is None else now
        breaker = self.breakers.setdefault(sid, Breaker(*self._bargs))       # §031: one breaker per peer
        allowed, why = breaker.allow(t)
        if not allowed:
            return self._refuse(env, "UNAVAILABLE", why)
        ikey = (sid, env.get("idempotencyKey")) if env.get("idempotencyKey") else None
        if ikey:
            with self._klock:                                             # D-T2-011: a concurrent duplicate would race
                if ikey in self.keys_in_flight:                           # the peer's own check-then-act
                    if breaker.state == "HALF_OPEN":
                        breaker.probing = False
                    return self._refuse(env, "UNAVAILABLE", "IDEMPOTENCY_KEY_IN_FLIGHT: an earlier attempt with this key has not returned")
                self.keys_in_flight.add(ikey)
        if not self.inflight.enter(sid):                                  # §032: bounded, never unlimited
            if ikey:
                with self._klock:
                    self.keys_in_flight.discard(ikey)
            if breaker.state == "HALF_OPEN":
                breaker.probing = False
            return self._refuse(env, "UNAVAILABLE", "BACKPRESSURE: %d calls to %s already in flight" % (self.inflight.limit, sid))
        self._requests[env["requestId"]] = env
        self._log(env, "ROUTED", served=served)
        box, done = {}, threading.Event()

        def call():
            try:
                box["r"] = peer.capabilities[env["targetCapability"]](env, self)
            except Exception as e:                                        # §030: one peer's crash stays with that peer
                box["crash"] = "%s: %s" % (type(e).__name__, e)
            finally:
                self.inflight.leave(sid)                                  # a hung call counts until it truly returns
                if ikey:
                    with self._klock:
                        self.keys_in_flight.discard(ikey)                 # the key is free only when the call returns
                done.set()
        threading.Thread(target=call, daemon=True).start()
        if not done.wait(env["timeoutMs"] / 1000.0):
            breaker.failure("TIMEOUT_OUTCOME_UNKNOWN", t)
            return self._refuse(env, "TIMEOUT_OUTCOME_UNKNOWN", "no answer within %d ms; the peer may still act" % env["timeoutMs"])
        if "crash" in box:
            breaker.failure("PEER_CRASHED: " + box["crash"], t)
            return self._refuse(env, "UNAVAILABLE", "PEER_CRASHED: " + box["crash"])
        breaker.success()                                                 # it answered: the circuit is healthy
        rerrs = E.validate_response(box.get("r"), env)
        if rerrs:
            return self._refuse(env, "REFUSED", "RESPONSE_REJECTED: " + "; ".join(rerrs))
        ctx["raw"] = box["r"]
        out = self._post(dict(box["r"]))
        self._log(env, out["state"], out.get("refusalReason"), served)      # D-T2-012 reason; §066 the version that served
        return out
