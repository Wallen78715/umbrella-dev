"""REFERENCE PEERS (Track 2 §069) -- TEST PEER / SIMULATION. Small, deliberately generic stand-ins used to prove
federation behaviour. They are never MIND, WHITEBOXX, Captain or a product, and every identity says so."""
import time

LABEL = "TEST PEER / SIMULATION"


def identity(system_id, role, display_name=None):
    return {"systemId": system_id, "role": role, "displayName": display_name or system_id,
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
        if self.behaviour == "hang":
            self.side_effects += 1                                         # it DID act -- then went silent
            time.sleep(self.hang_s)
        elif self.behaviour == "refuse":
            return reply(env, "REFUSED", reason="the service refused")
        else:
            self.side_effects += 1
        result = "receipt-%d" % self.side_effects
        if key:
            self.done[key] = result
        if env["requestId"] in self.cancelled:                              # cancelled before it could act
            return reply(env, "REFUSED", reason="CANCELLED_BEFORE_START")
        if self.lose_first_response:                                       # it ACTED; the answer never arrived
            self.lose_first_response = False
            raise RuntimeError("connection lost after acting")
        return reply(env, "RESULT", result)
