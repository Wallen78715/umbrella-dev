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
