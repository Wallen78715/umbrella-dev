"""OFFLINE MODE (Track 2 §098): what the federation can truthfully do from a sealed snapshot alone. It can show the
registry, historical evidence and a DRY RUN of a mission; it cannot claim any peer is available, cannot confirm
authority, and cannot execute. Everything it returns says so."""
LABEL = "OFFLINE -- a historical snapshot; nothing here is current"


class OfflineRefused(ValueError):
    pass


class OfflineView:
    def __init__(self, snapshot):
        self.snap = snapshot

    def peers(self):
        return {p["systemId"]: {"artifact": p.get("artifact"), "capabilities": p.get("capabilities", []),
                                "availability": "UNKNOWN (offline)", "label": LABEL} for p in self.snap["peers"]}

    def evidence(self):
        return [{"ref": r, "freshness": "HISTORICAL", "label": LABEL} for r in self.snap["evidenceRefs"]]

    def dry_run(self, defn):
        caps = {p["systemId"]: set(p.get("capabilities", [])) for p in self.snap["peers"]}
        plan, blockers = [], []
        for s in defn["steps"]:
            known = s["capability"] in caps.get(s["target"], set())
            if not known:
                blockers.append("NOT_IN_SNAPSHOT: %s/%s" % (s["target"], s["capability"]))
            plan.append({"step": s["id"], "route": "%s/%s" % (s["target"], s["capability"]), "capabilityInSnapshot": known,
                         "authority": "UNVERIFIED_OFFLINE", "availability": "UNKNOWN (offline)"})
        return {"label": LABEL, "executed": False, "plan": plan, "blockers": blockers,
                "snapshotTakenAt": self.snap["takenAt"]}

    def execute(self, *args, **kwargs):
        raise OfflineRefused("OFFLINE_NO_EXECUTION: nothing is executed from a snapshot; reconnect and re-authorize first")
