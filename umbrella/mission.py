"""MISSIONS -- a mission is a correlationId, and its state is DERIVED from the ledger on read, never stored.

Nothing about a mission can drift from the evidence, because there is no mission record other than the evidence.
"""
MISSION_STATES = ("OPEN", "AWAITING_FOUNDER_CONFIRMATION", "ANSWERED", "DECLINED", "EXECUTED", "REFUSED",
                  "NOT_EXECUTED", "FAILED", "UNKNOWN", "REJECTED")

_TERMINAL = {"REASONING_RESULT": lambda d: d["outcome"], "PROTECTED_RESULT": lambda d: d["outcome"],
             "PROTECTED_REFUSED": lambda d: "REFUSED", "READ_REFUSED": lambda d: "REFUSED",
             "SESSION_REFUSED": lambda d: "REFUSED", "MESSAGE_REJECTED": lambda d: "REJECTED",
             "SYSTEM_UNAVAILABLE": lambda d: "FAILED"}


def mission_view(ledger, mission_id):
    ev = ledger.events(mission_id)
    if not ev:
        return None
    state, participants, failures, results, open_q, principal = "OPEN", [], [], [], [], None
    capabilities = []
    for e in ev:
        principal = principal or e["principal"]
        if e["system"] and e["system"] not in participants:
            participants.append(e["system"])
        d = e["detail"]
        if e["type"] == "MESSAGE_ACCEPTED" and d.get("capability"):
            capabilities.append(d["capability"])
        if e["type"] in ("PROTECTED_CHALLENGE_ISSUED", "SESSION_CHALLENGE_ISSUED"):
            state = "AWAITING_FOUNDER_CONFIRMATION"
            open_q.append({"challengeId": d["challenge"]["challengeId"], "expiresAt": d["challenge"]["expiresAt"]})
        if e["type"] == "SESSION_OPENED":
            state, open_q = "OPEN", []
        if e["type"] in _TERMINAL:
            state = _TERMINAL[e["type"]](d)
            open_q = []
            (results if state in ("ANSWERED", "DECLINED", "EXECUTED") else failures).append(e["hash"])
    return {"missionId": mission_id, "principal": principal, "requiredCapabilities": sorted(set(capabilities)),
            "participants": participants, "state": state, "evidence": [e["hash"] for e in ev],
            "results": results, "failures": failures, "openQuestions": open_q,
            "derivedFrom": "the ledger, on read; no mission record exists apart from the evidence"}
