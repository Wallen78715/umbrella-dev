"""TIME AS A FIRST-CLASS SYSTEM. A fact has many times (event, observation, evidence, decision, execution, receipt,
expiration) and they are never assumed equal. Temporal truth: TRUE_AT / OBSERVED_AT / VERIFIED_UNTIL / STALE_AFTER /
UNKNOWN_AFTER. Causality is ordered by causal ids, never by wall clock (§052). Invalidating evidence collapses every
claim, decision, mission and statement derived from it (§017). believed_at(t) reconstructs what the federation believed
at t from the event log, not what it knows now (§018); replay is deterministic only when every non-deterministic step
recorded model, version, input, parameters and output (§019). The flight recorder is bounded and payload-free (§020)."""
import hashlib
import json

CLOCKS = ("eventTime", "observationTime", "evidenceTime", "decisionTime", "executionTime", "receiptTime", "expiration")
KINDS = ("COMMAND", "APPROVAL", "MISSION", "ROUTE", "ACTION", "EVIDENCE", "STATE", "CLAIM", "DECISION", "STATEMENT")


def truth_at(stamp, t):
    """The temporal status of a statement with the given stamp when asked at time t."""
    ev, obs, ver_until, exp = stamp.get("eventTime"), stamp.get("observationTime"), stamp.get("verifiedUntil"), stamp.get("expiration")
    if ev is not None and t < ev:
        return "UNKNOWN_AT_T: before the event"
    if obs is not None and t < obs:
        return "TRUE_AT_T_BUT_NOT_YET_OBSERVED"
    if exp is not None and t >= exp:
        return "UNKNOWN_AFTER_T: expired"
    if ver_until is not None and t >= ver_until:
        return "STALE_AFTER_T: verified until %s" % ver_until
    if ver_until is not None:
        return "VERIFIED_UNTIL_T"
    return "OBSERVED_AT_T"


class CausalGraph:
    def __init__(self):
        self.nodes, self.edges, self.counter = {}, [], 0

    def add(self, node_id, kind, causes=(), **attrs):
        assert kind in KINDS
        self.counter += 1                                                    # causal id: strictly after every cause, whatever the clock says
        cid = max([self.counter] + [self.nodes[c]["causalId"] + 1 for c in causes if c in self.nodes])
        self.counter = cid
        self.nodes[node_id] = dict(attrs, kind=kind, causalId=cid, status="VALID")
        for c in causes:
            self.edges.append((c, node_id))
        return self.nodes[node_id]

    def why(self, node_id):
        out, stack = [], [node_id]
        while stack:
            n = stack.pop()
            for c, e in self.edges:
                if e == n and c not in out:
                    out.append(c); stack.append(c)
        return sorted(out, key=lambda x: self.nodes[x]["causalId"])

    def dependents(self, node_id):
        out, stack = [], [node_id]
        while stack:
            n = stack.pop()
            for c, e in self.edges:
                if c == n and e not in out:
                    out.append(e); stack.append(e)
        return sorted(out, key=lambda x: self.nodes[x]["causalId"])

    def invalidate(self, evidence_id, at, reason):
        """Nothing derived from invalidated evidence keeps its certainty."""
        collapsed = self.dependents(evidence_id)
        for n in [evidence_id] + collapsed:
            self.nodes[n].update(status="INVALIDATED", invalidatedAt=at, because=reason if n == evidence_id else "derived from %s" % evidence_id)
        return collapsed

    def to_json(self):
        body = {"nodes": self.nodes, "edges": [list(e) for e in self.edges], "counter": self.counter}
        return json.dumps(dict(body, digest=hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()), sort_keys=True)

    @classmethod
    def from_json(cls, text):
        """Restore a causal graph; its invalidations survive. A saved graph whose digest does not match, or in which a
        dependent of invalidated evidence claims to be VALID, is refused (found by the hostile instrument)."""
        d = json.loads(text); g = cls()
        body = {k: d[k] for k in ("nodes", "edges", "counter")}
        if d.get("digest") != hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest():
            raise ValueError("CAUSAL_GRAPH_TAMPERED: digest mismatch")
        g.nodes, g.edges, g.counter = d["nodes"], [tuple(x) for x in d["edges"]], d["counter"]
        for n, v in g.nodes.items():
            if v.get("status") == "INVALIDATED":
                revived = [x for x in g.dependents(n) if g.nodes[x].get("status") != "INVALIDATED"]
                if revived:
                    raise ValueError("CAUSAL_INCONSISTENCY: %s depend on invalidated %s but claim to be valid" % (revived, n))
        return g

    def causal_order(self, ids):
        return sorted(ids, key=lambda x: self.nodes[x]["causalId"])


class EventLog:
    """Event-sourced federation belief (§054). Events carry their own clocks; state is a pure function of the log."""

    def __init__(self):
        self.events = []

    def append(self, kind, subject, payload, event_time, **clocks):
        e = {"seq": len(self.events) + 1, "kind": kind, "subject": subject, "payload": payload, "eventTime": event_time}
        e.update({k: v for k, v in clocks.items() if k in CLOCKS})
        self.events.append(e)
        return e

    def believed_at(self, t):
        """What was believed at t: apply every event whose eventTime <= t, in log order, and nothing later."""
        state = {}
        for e in self.events:
            if e["eventTime"] > t:
                continue
            if e["kind"] == "ASSERT":
                state[e["subject"]] = dict(e["payload"], status="BELIEVED", since=e["eventTime"])
            elif e["kind"] == "INVALIDATE" and e["subject"] in state:
                state[e["subject"]].update(status="INVALIDATED", at=e["eventTime"])
            elif e["kind"] == "NONDETERMINISTIC":
                state[e["subject"]] = dict(e["payload"], status="RECORDED_OUTPUT")
        return state

    def save(self, path):
        """Hash-chained JSON lines, fsynced. Returns the ANCHOR (count, head) to keep elsewhere: a deleted tail leaves a
        valid shorter chain and is caught only against it (found by the hostile instrument)."""
        import os
        prev = "0" * 64
        with open(path, "w") as f:
            for e in self.events:
                rec = dict(e, prev=prev)
                rec["hash"] = hashlib.sha256(json.dumps(rec, sort_keys=True).encode()).hexdigest()
                prev = rec["hash"]
                f.write(json.dumps(rec, sort_keys=True) + "\n")
            f.flush(); os.fsync(f.fileno())
        return {"count": len(self.events), "head": prev}

    @classmethod
    def load(cls, path, anchor=None):
        """Every intact event in order; a torn tail is discarded and REPORTED; a gap, an altered or reordered record is
        refused (hash chain); a deleted tail is refused against the anchor."""
        log, report, prev = cls(), {"tornTailDiscarded": False}, "0" * 64
        with open(path) as f:
            for i, line in enumerate(f, 1):
                try:
                    rec = json.loads(line)
                except ValueError:
                    report.update(tornTailDiscarded=True, atLine=i); break
                if rec.get("seq") != len(log.events) + 1:
                    raise ValueError("EVENT_LOG_GAP: expected seq %d, found %s" % (len(log.events) + 1, rec.get("seq")))
                body = {k: v for k, v in rec.items() if k != "hash"}
                if rec.get("prev") != prev or rec.get("hash") != hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest():
                    raise ValueError("EVENT_LOG_TAMPERED at line %d" % i)
                prev = rec["hash"]
                log.events.append({k: v for k, v in rec.items() if k not in ("prev", "hash")})
        if anchor and (len(log.events) < anchor["count"] or (len(log.events) == anchor["count"] and prev != anchor["head"])) and not report["tornTailDiscarded"]:
            raise ValueError("EVENT_LOG_TRUNCATED: the anchor says %d events, found %d" % (anchor["count"], len(log.events)))
        return log, report

    def replay(self):
        """Deterministic replay: the same log must give the same belief and the same digest. A non-deterministic step
        without its full record makes determinism unclaimable -- and that is said, not hidden."""
        unrecorded = [e["subject"] for e in self.events if e["kind"] == "NONDETERMINISTIC" and not all(k in e["payload"] for k in ("model", "version", "input", "parameters", "output"))]
        digest = hashlib.sha256(json.dumps(self.believed_at(float("inf")), sort_keys=True, default=str).encode()).hexdigest()
        return {"deterministic": not unrecorded, "unrecordedNondeterminism": unrecorded, "digest": digest}


class FlightRecorder:
    """Bounded, payload-free, tamper-evident (§020)."""
    FIELDS = ("requestId", "route", "policyDecision", "responseClass", "evidenceRefs", "humanDecision", "executionState", "incident")

    def __init__(self, capacity=1000):
        self.capacity, self.records, self.prev = capacity, [], "0" * 64

    def record(self, **fields):
        rec = {k: fields.get(k) for k in self.FIELDS}
        if "payload" in fields:
            rec["payloadSha256"] = hashlib.sha256(json.dumps(fields["payload"], sort_keys=True, default=str).encode()).hexdigest()   # never the payload itself
        rec["prev"] = self.prev
        rec["hash"] = hashlib.sha256(json.dumps(rec, sort_keys=True, default=str).encode()).hexdigest()
        self.prev = rec["hash"]
        self.records.append(rec)
        if len(self.records) > self.capacity:
            self.records.pop(0)                                              # bounded: the oldest record goes, the chain head stays
        return rec

    def verify(self):
        prev = self.records[0]["prev"] if self.records else "0" * 64
        for r in self.records:
            body = {k: v for k, v in r.items() if k != "hash"}
            if r["prev"] != prev or r["hash"] != hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest():
                return False
            prev = r["hash"]
        return True
