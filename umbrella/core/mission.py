"""FEDERATION MISSIONS (Track 2 §012-§014, §023, §026-§029, §033, §035, §084, §097).

A mission is validated BEFORE anything runs (capabilities exist, no dependency cycle). Each step's state is exact:
AUTHORIZED != STARTED != SUCCEEDED; a timeout or crash on a consequential step is OUTCOME_UNKNOWN, never FAILED and
never retried blindly; only an idempotent step, re-sent with the SAME idempotency key, is retried. If some
irreversible steps succeeded and a later one did not, the mission is PARTIALLY_COMPLETED -- never FAILED -- and any
compensation is appended after the action, never rewriting it. A step needing a human waits for a VERIFIED Founder
decision for exactly that mission step. A budget of calls stops a runaway mission as EXPIRED.
"""
import time

from .. import founder_keys

FINAL = ("COMPLETED", "PARTIALLY_COMPLETED", "REFUSED", "FAILED", "CANCELLED", "EXPIRED")


class Mission:
    def __init__(self, mission_id, purpose, steps, max_calls=20, source="UMBRELLA"):
        self.id, self.purpose, self.max_calls, self.source = mission_id, purpose, max_calls, source
        self.steps = {s["id"]: dict(s, state="PENDING", attempts=0, events=[]) for s in steps}
        self.order = [s["id"] for s in steps]
        self.state, self.history, self.calls, self.reason = "CREATED", ["CREATED"], 0, None
        self.approvals = {}

    def _to(self, state, reason=None):
        self.state, self.reason = state, reason
        self.history.append(state)

    def _ev(self, step, event, **kw):
        step["events"].append(dict(kw, event=event, at=time.time()))

    def validate(self, kernel):
        for s in self.steps.values():
            peer = kernel.peers.get(s["target"])
            if peer is None or s["capability"] not in peer.capabilities:
                self._to("REFUSED", "NO_SUCH_CAPABILITY: %s/%s" % (s["target"], s["capability"]))
                return False
        state = {}                                                          # §035: a cycle can never finish

        def visit(n):
            if state.get(n) == 1:
                return True
            if state.get(n) == 2:
                return False
            state[n] = 1
            if any(visit(d) for d in self.steps[n].get("dependsOn", [])):
                return True
            state[n] = 2
            return False
        if any(visit(n) for n in self.order):
            self._to("REFUSED", "DEADLOCK: the step dependencies form a cycle")
            return False
        self._to("VALIDATED")
        return True

    def approve(self, step_id, decision, key_registry):
        """§014/§073: only a verified Founder decision for exactly this mission step; nothing synthesized."""
        why = founder_keys.verify(key_registry, decision, {"missionId": self.id, "stepId": step_id})
        if why:
            return why
        self.approvals[step_id] = decision["decision"]["decisionId"]
        return []

    def _ready(self, s):
        return all(self.steps[d]["state"] == "SUCCEEDED" for d in s.get("dependsOn", []))

    def run(self, kernel, envelope_for):
        if self.state == "RECOVERED_NEEDS_REVIEW":                  # §060: a restored mission never resumes by itself
            return self
        if self.state == "CREATED" and not self.validate(kernel):
            return self
        if self.state in FINAL:
            return self
        self._to("RUNNING")
        for sid in self.order:
            s = self.steps[sid]
            if s["state"] != "PENDING":
                continue
            if not self._ready(s):
                s["state"] = "SKIPPED"
                continue
            if s.get("approval") and sid not in self.approvals:
                s["state"] = "WAITING_FOR_HUMAN"
                self._to("WAITING", "WAITING_FOR_HUMAN: %s" % sid)
                s["state"] = "PENDING"
                return self
            key = "%s:%s" % (self.id, sid) if s.get("idempotent") else None       # one key for every attempt
            while True:
                if self.calls >= self.max_calls:                                     # §033
                    self._to("EXPIRED", "BUDGET_EXHAUSTED: %d calls" % self.calls)
                    return self
                self.calls += 1
                s["attempts"] += 1
                s["state"] = "AUTHORIZED"
                self._ev(s, "AUTHORIZED")
                s["state"] = "STARTED"
                self._ev(s, "STARTED", attempt=s["attempts"])
                env = envelope_for(self, s, key)
                s["lastRequestId"] = env["requestId"]
                r = kernel.route(env)
                self._ev(s, "RESPONSE", state=r["state"], reason=r["refusalReason"])
                if r["state"] == "RESULT":
                    s["state"], s["result"] = "SUCCEEDED", r["result"]
                    self._ev(s, "SUCCEEDED" if not s.get("consequential") else "ACTION_EXECUTED")
                    break
                if r["state"] == "REFUSED":
                    s["state"] = "REFUSED"
                    break
                definitive = r["state"] == "UNAVAILABLE" and (r["refusalReason"] or "").startswith("PEER_NOT_CONNECTED")
                if not definitive and s.get("consequential") and not s.get("idempotent"):
                    s["state"] = "OUTCOME_UNKNOWN"                                  # §026/§097: never retry blindly
                    break
                if s.get("idempotent") and s["attempts"] < s.get("maxAttempts", 3):
                    continue                                                          # safe: same key, no double effect
                s["state"] = "OUTCOME_UNKNOWN" if s.get("consequential") else "FAILED"
                break
            if s["state"] != "SUCCEEDED":
                break
        done = [x for x in self.steps.values() if x["state"] == "SUCCEEDED"]
        irreversible = [x["id"] for x in done if x.get("consequential")]
        unknown = [x["id"] for x in self.steps.values() if x["state"] == "OUTCOME_UNKNOWN"]
        if len(done) == len(self.steps):
            self._to("COMPLETED")
        elif unknown:
            self._to("WAITING", "OUTCOME_UNKNOWN: %s -- a human must establish what happened" % unknown)
        elif irreversible:
            self._to("PARTIALLY_COMPLETED", "executed and irreversible: %s" % irreversible)     # §028: never FAILED
        else:
            self._to("FAILED", "no step with lasting effect succeeded")
        return self

    def compensate(self, step_id, kernel, envelope_for):
        """§029: a compensating action is a NEW event after the original; the original stays in history."""
        s = self.steps[step_id]
        if s["state"] != "SUCCEEDED" or not s.get("compensation"):
            return None
        comp = dict(s["compensation"], id=step_id + ":compensation", state="PENDING", attempts=0, events=[])
        r = kernel.route(envelope_for(self, comp, None))
        self._ev(s, "COMPENSATION_EXECUTED" if r["state"] == "RESULT" else "COMPENSATION_" + r["state"])
        return r


def cancel(mission, kernel, envelope_for, now=None):
    """§027: cancellation is a REQUEST. Pending steps are CANCELLED; for a step whose outcome is unknown the peer is
    asked, and its answer is recorded as CANCEL_ACKNOWLEDGED, TOO_LATE or OUTCOME_UNKNOWN. A mission that executed
    anything irreversible is never reported CANCELLED."""
    mission.history.append("CANCEL_REQUESTED")                       # appended; history is never rewritten
    for sid in mission.order:
        s = mission.steps[sid]
        if s["state"] == "PENDING":
            s["state"] = "CANCELLED"
        elif s["state"] == "OUTCOME_UNKNOWN":
            req = [e for e in s["events"] if e["event"] == "STARTED"]
            ask = dict(s, capability="cancel")
            env = envelope_for(mission, ask, None)
            env["correlationId"] = s.get("lastRequestId", "")               # which request this cancellation is about
            r = kernel.route(env, now=now) if now is not None else kernel.route(env)
            verdict = r["result"] if r["state"] == "RESULT" else "OUTCOME_UNKNOWN"
            s["cancel"] = {"CANCELLED": "CANCEL_ACKNOWLEDGED", "TOO_LATE": "TOO_LATE"}.get(verdict, "OUTCOME_UNKNOWN")
            mission._ev(s, "CANCEL_" + s["cancel"], attempts=len(req))
    executed = [x["id"] for x in mission.steps.values()
                if (x["state"] == "SUCCEEDED" and x.get("consequential")) or x.get("cancel") in ("TOO_LATE", "OUTCOME_UNKNOWN")]
    if executed:
        mission._to("PARTIALLY_COMPLETED", "cancel requested; executed or possibly executed: %s" % executed)
    else:
        mission._to("CANCELLED")
    return mission
