"""RUNTIME INVARIANT MONITOR AND INCIDENT RESPONSE (Track 2 §038, §094-§095).

At the kernel boundary: what the caller receives must be exactly what the peer said (state, truth state, result,
refusal reason) -- UNKNOWN never strengthens -- and the kernel itself never authors a RESULT. A violation fails
CLOSED: the caller gets a refusal, never the altered answer; an incident is recorded with HASHES of the evidence
(no payloads); the route is quarantined; every other route keeps working. The incident log is append-only + fsync.
"""
import hashlib
import json
import os
import time

from ..canonical import canonical
from .kernel import KERNEL

PRESERVED = ("state", "truthState", "result", "refusalReason")


def _h(obj):
    return hashlib.sha256(canonical(obj)).hexdigest() if obj is not None else None


class Monitor:
    def __init__(self, kernel, log_path=None):
        self.kernel, self.log_path, self.incidents = kernel, log_path, []
        kernel.observers.append(self.observe)

    def observe(self, env, raw, returned):
        violations = []
        if raw is not None:
            violations += ["STATE_PRESERVED:%s" % k for k in PRESERVED if returned.get(k) != raw.get(k)]
        if returned.get("responder") == KERNEL and returned.get("state") == "RESULT":
            violations.append("NO_FABRICATED_RESULT")
        if not violations:
            return None
        incident = {"incidentId": "INC-%d-%s" % (len(self.incidents) + 1, env.get("requestId")), "invariants": violations,
                    "route": [env.get("sourceSystem"), env.get("targetSystem"), env.get("targetCapability")],
                    "requestId": env.get("requestId"), "at": time.time(),
                    "evidence": {"requestSha256": _h(env), "peerSaidSha256": _h(raw), "kernelWouldHaveSaidSha256": _h(returned)}}
        self.incidents.append(incident)
        if self.log_path:
            with open(self.log_path, "a") as f:
                f.write(json.dumps(incident, sort_keys=True) + "\n")
                f.flush()
                os.fsync(f.fileno())
        return incident
