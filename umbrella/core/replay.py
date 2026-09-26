"""DETERMINISTIC REPLAY (Track 2 §064, §091): a recorder captures every answer a mission received; a replay kernel
serves those answers back, in order, to the SAME mission logic; the outcome -- mission state, every step's state and
result -- must be identical. A tampered recording shows up as a named divergence, not as a quiet difference."""
import hashlib
import json


class Recorder:
    def __init__(self, kernel):
        self.log = []
        kernel.observers.append(self.observe)

    def observe(self, env, raw, out):
        self.log.append({"target": env.get("targetSystem"), "capability": env.get("targetCapability"), "out": dict(out)})
        return None


def signature(mission):
    body = {"state": mission.state, "steps": [[sid, mission.steps[sid]["state"], mission.steps[sid].get("result")] for sid in mission.order]}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest(), body


class _Stub:
    def __init__(self, caps):
        self.capabilities = {c: None for c in caps}


class ReplayKernel:
    """Serves the recorded answers for (target, capability) in their recorded order; calls nothing."""
    def __init__(self, recording):
        self.queues, caps = {}, {}
        for r in recording:
            self.queues.setdefault((r["target"], r["capability"]), []).append(r["out"])
            caps.setdefault(r["target"], set()).add(r["capability"])
        self.peers = {t: _Stub(c) for t, c in caps.items()}

    def route(self, env, now=None):
        q = self.queues.get((env["targetSystem"], env["targetCapability"]), [])
        if not q:
            return {"requestId": env["requestId"], "responder": "REPLAY", "capability": env["targetCapability"], "state": "REFUSED",
                    "result": None, "truthState": "NONE", "provenance": ["REPLAY"], "evidenceRefs": [], "freshness": "HISTORICAL",
                    "warnings": [], "refusalReason": "REPLAY_EXHAUSTED: the recording has no further answer here",
                    "uncertainty": None, "timingMs": 0, "degraded": True}
        return dict(q.pop(0), requestId=env["requestId"])


def compare(original, replayed):
    a, b = signature(original), signature(replayed)
    if a[0] == b[0]:
        return {"deterministic": True}
    diffs = [s1[0] for s1, s2 in zip(a[1]["steps"], b[1]["steps"]) if s1 != s2]
    return {"deterministic": False, "divergence": diffs or ["MISSION_STATE: %s vs %s" % (a[1]["state"], b[1]["state"])]}
