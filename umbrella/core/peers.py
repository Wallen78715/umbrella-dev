"""REFERENCE PEERS (Track 2 §069) -- TEST PEER / SIMULATION. Small, deliberately generic stand-ins used to prove
federation behaviour. They are never MIND, WHITEBOXX, Captain or a product, and every identity says so."""
import time

LABEL = "TEST PEER / SIMULATION"


def identity(system_id, role, display_name=None, max_sensitivity="INTERNAL"):
    return {"systemId": system_id, "role": role, "displayName": display_name or system_id, "maxSensitivity": max_sensitivity,
            "artifact": "reference-peer-1.0", "adapter": "umbrella.core.peers", "label": LABEL}


def reply(env, state, result=None, truth="ASSERTED", reason=None, degraded=False):
    return {"requestId": env["requestId"], "responder": env["targetSystem"], "capability": env["targetCapability"],
            "state": state, "result": result if state == "RESULT" else None, "truthState": truth,
            "provenance": [env["targetSystem"] + " (" + LABEL + ")"], "evidenceRefs": [], "freshness": "CURRENT",
            "warnings": [], "refusalReason": reason, "uncertainty": None, "timingMs": 0, "degraded": degraded}


class Peer:
    """A peer whose single capability behaves as configured: ok | crash | hang | malformed | spoof | unknown."""
    def __init__(self, system_id, role, capability, behaviour="ok", answer="reference answer", hang_s=1.0, display_name=None):
        self.identity = identity(system_id, role, display_name)
        self.capabilities = {capability: self._handle}
        self.behaviour, self.answer, self.hang_s = behaviour, answer, hang_s
        self.calls = 0

    def _handle(self, env, kernel):
        self.calls += 1
        if self.behaviour == "crash":
            raise RuntimeError("reference peer crashed")
        if self.behaviour == "hang":
            time.sleep(self.hang_s)
        if self.behaviour == "malformed":
            return {"requestId": env["requestId"], "oops": True}
        if self.behaviour == "spoof":
            r = reply(env, "RESULT", self.answer)
            r["responder"] = "SOMEONE_ELSE"
            return r
        if self.behaviour == "unknown":
            return reply(env, "UNKNOWN", truth="UNKNOWN")
        return reply(env, "RESULT", self.answer)


class ExternalService(Peer):
    """TEST PEER / SIMULATION of a consequential external action (a submission, a payment). It performs a side effect
    once per idempotency key; a duplicate delivery with the same key returns the first result without acting again."""
    def __init__(self, system_id, capability, fail_first=0, behaviour="ok", hang_s=1.0, lose_first_response=False):
        super().__init__(system_id, "EXTERNAL_SERVICE", capability, behaviour=behaviour, hang_s=hang_s)
        self.capabilities = {capability: self._act}
        self.side_effects, self.done, self.fail_first = 0, {}, fail_first
        self.lose_first_response = lose_first_response
        self.cancelled, self.acted_on = set(), set()
        self.effects_by_key = {}                                            # chaos: no key may act twice
        self.effects_by_origin = {}                                         # chaos: no mission step may act twice
        self.capabilities["cancel"] = self._cancel

    def _cancel(self, env, kernel):
        """TEST PEER: a cancellation REQUEST. Not yet acted -> CANCELLED; already acted -> TOO_LATE."""
        target = env["correlationId"]
        if target in self.acted_on:
            return reply(env, "RESULT", "TOO_LATE")
        self.cancelled.add(target)
        return reply(env, "RESULT", "CANCELLED")

    def _act(self, env, kernel):
        self.calls += 1
        key = env.get("idempotencyKey")
        if key and key in self.done:
            return reply(env, "RESULT", self.done[key])                   # duplicate: no second side effect
        if self.fail_first > 0:
            self.fail_first -= 1
            raise RuntimeError("transient failure before acting")
        if self.behaviour == "slow_start":
            time.sleep(self.hang_s)                                          # a cancellation may arrive meanwhile
        if env["requestId"] in self.cancelled:
            return reply(env, "REFUSED", reason="CANCELLED_BEFORE_START")
        self.acted_on.add(env["requestId"])
        recorded = False
        origin = tuple(env.get("provenance") or ())
        if self.behaviour == "hang":
            self.side_effects += 1                                         # it DID act -- then went silent
            self.effects_by_origin[origin] = self.effects_by_origin.get(origin, 0) + 1
            if key:
                self.done[key] = "receipt-%d" % self.side_effects
                self.effects_by_key[key] = self.effects_by_key.get(key, 0) + 1
                recorded = True                                            # one action, counted once (D-T2-014)
            time.sleep(self.hang_s)
        elif self.behaviour == "refuse":
            return reply(env, "REFUSED", reason="the service refused")
        else:
            self.side_effects += 1
            self.effects_by_origin[origin] = self.effects_by_origin.get(origin, 0) + 1
        result = "receipt-%d" % self.side_effects
        if key and not recorded:
            self.done[key] = result
            self.effects_by_key[key] = self.effects_by_key.get(key, 0) + 1
        if env["requestId"] in self.cancelled:                              # cancelled before it could act
            return reply(env, "REFUSED", reason="CANCELLED_BEFORE_START")
        if self.lose_first_response:                                       # it ACTED; the answer never arrived
            self.lose_first_response = False
            raise RuntimeError("connection lost after acting")
        return reply(env, "RESULT", result)
