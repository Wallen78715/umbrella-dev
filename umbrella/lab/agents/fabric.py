"""BOUNDED AGENTS. An agent is code that PROPOSES steps; the fabric decides whether each step is inside the agent's
envelope (identity, mission type, allowed capabilities, resource budget, deadline, data limits, authority ceiling,
autonomy budget) and routes it through the kernel. The agent never touches the authority store, never keeps memory
across missions, cannot grant itself anything, stops immediately on the kill switch (evidence intact, mission state
legal), escalates to a human when its autonomy budget is spent, and is subject to the same rules when it asks another
agent (§087). No ambient super-agent: every action is a routed, recorded, envelope-checked step."""
import time

from ..microkernel.kernel import MISSION_TYPES

from ..vocabulary import ACTION_RANK


class Envelope:
    def __init__(self, agent_id, mission_type, capabilities, max_steps, deadline, data_classes=("PUBLIC",), ceiling="read", autonomy=1):
        assert mission_type in MISSION_TYPES and ceiling in ACTION_RANK
        self.agent_id, self.mission_type, self.capabilities = agent_id, mission_type, set(capabilities)
        self.max_steps, self.deadline, self.data_classes, self.ceiling, self.autonomy = int(max_steps), float(deadline), set(data_classes), ceiling, int(autonomy)


class Fabric:
    """The only door an agent has. It exposes ask(); it never exposes the kernel or the authority store."""

    def __init__(self, kernel, registry):
        self._kernel, self._registry, self.runs = kernel, registry, {}

    def start(self, envelope, mission_id, now=None):
        now = time.time() if now is None else now
        self._kernel.prepare(mission_id, envelope.mission_type, envelope.agent_id, [])
        self._kernel.transition(mission_id, "AUTHORIZED"); self._kernel.transition(mission_id, "RUNNING")
        self.runs[mission_id] = {"envelope": envelope, "steps": 0, "autonomyLeft": envelope.autonomy, "killed": False, "state": "RUNNING", "evidence": [], "scratch": {}}
        return self.runs[mission_id]

    def kill(self, mission_id):
        """Immediate, bounded stop: the run refuses every further step; evidence already recorded stays; the mission ends legally."""
        run = self.runs[mission_id]
        run["killed"], run["state"] = True, "KILLED"
        if self._kernel.missions[mission_id]["state"] == "RUNNING":
            self._kernel.transition(mission_id, "FAILED")
        return run

    def _admit(self, mission_id, capability, purpose, now):
        """Envelope checks and charging only -- no routing. Returns (run, cap, refusal-or-None)."""
        run = self.runs[mission_id]; env = run["envelope"]
        if run["killed"]:
            return run, None, {"state": "REFUSED", "why": "KILLED: the kill switch is set"}
        if run["state"] == "ESCALATED":
            return run, None, {"state": "REFUSED", "why": "ESCALATED: waiting for a human; no autonomous step may run"}
        if now > env.deadline:
            run["state"] = "EXPIRED"; return run, None, {"state": "REFUSED", "why": "TIME_LIMIT: the envelope's deadline has passed"}
        if run["steps"] >= env.max_steps:
            run["state"] = "BUDGET_EXHAUSTED"; return run, None, {"state": "REFUSED", "why": "RESOURCE_LIMIT: %d steps allowed" % env.max_steps}
        if capability not in env.capabilities:
            return run, None, {"state": "REFUSED", "why": "OUTSIDE_ENVELOPE: %s is not among the agent's capabilities" % capability}
        cap = self._registry.get(capability)
        if cap is None:
            return run, None, {"state": "REFUSED", "why": "MISSING_CAPABILITY"}
        if ACTION_RANK[cap["action"]] > ACTION_RANK[env.ceiling]:
            return run, None, {"state": "REFUSED", "why": "AUTHORITY_CEILING: %s exceeds the agent's ceiling %s" % (cap["action"], env.ceiling)}
        if cap.get("dataClass", "PUBLIC") not in env.data_classes:
            return run, None, {"state": "REFUSED", "why": "DATA_LIMIT: %s data is outside the envelope" % cap.get("dataClass")}
        if ACTION_RANK[cap["action"]] >= ACTION_RANK["write"]:
            if run["autonomyLeft"] <= 0:
                run["state"] = "ESCALATED"
                return run, None, {"state": "ESCALATED", "why": "AUTONOMY_BUDGET_SPENT: a human must approve further consequential steps"}
            run["autonomyLeft"] -= 1
        run["steps"] += 1
        return run, cap, None

    def ask(self, mission_id, capability, purpose, now=None, on_behalf_of=None):
        """One proposed step: admitted (or refused) by the envelope, then routed through the kernel."""
        now = time.time() if now is None else now
        run, cap, refusal = self._admit(mission_id, capability, purpose, now)
        if refusal:
            return refusal
        env = run["envelope"]
        step = {"id": "a%d" % run["steps"], "who": env.agent_id, "action": cap["action"], "resource": capability, "purpose": purpose, "peer": cap["peer"]}
        if on_behalf_of:
            step["onBehalfOf"] = on_behalf_of
        r = self._kernel.route(mission_id, step, now=now)
        if r["state"] == "RESULT":
            run["evidence"].append(r["evidence"])
        elif ACTION_RANK[cap["action"]] >= ACTION_RANK["write"]:
            run["autonomyLeft"] += 1                                         # a refused consequential step consumed no consequence
        return r

    def ask_agent(self, from_mission, to_mission, capability, purpose, now=None):
        """Agent-to-agent: the asking agent pays from its own budget AND the answering agent's envelope must allow the step."""
        now = time.time() if now is None else now
        _, _, refusal = self._admit(from_mission, capability, purpose, now)   # the asker is checked and charged, never routed: no double execution
        if refusal:
            return dict(refusal, via="asker")
        answer = self.ask(to_mission, capability, purpose, now, on_behalf_of=self.runs[from_mission]["envelope"].agent_id)
        if answer["state"] != "RESULT" and ACTION_RANK[self._registry[capability]["action"]] >= ACTION_RANK["write"]:
            self.runs[from_mission]["autonomyLeft"] += 1                      # the asker's budget is refunded when the answerer refuses
        return dict(answer, via="answerer")

    def finish(self, mission_id):
        run = self.runs[mission_id]
        if self._kernel.missions[mission_id]["state"] == "RUNNING":
            self._kernel.transition(mission_id, "SUCCEEDED" if run["state"] == "RUNNING" else "FAILED")
        run["state"] = run["state"] if run["state"] != "RUNNING" else "FINISHED"
        run["scratch"] = {}                                                  # nothing survives a mission: no hidden persistence
        return {"state": run["state"], "evidence": list(run["evidence"]), "steps": run["steps"]}
