"""A WRITE-AHEAD MICROKERNEL. Every state change is appended to a durable log (fsync, hash-chained, torn tail detected)
BEFORE it is applied in memory, so a crash at any point leaves a log from which the exact state is rebuilt and explained.
Rules: no half-authorized mission (an unpersisted AUTHORIZED never happened); a mission found RUNNING at restart becomes
OUTCOME_UNKNOWN and says why; a step whose execution was recorded but whose result was not is UNCERTAIN and is resolved
by evidence lookup, an idempotent status query, or human escalation -- never by a blind retry (§050). Chaos points let
tests crash the kernel at exact transitions (§140); every chaos event is recorded so the run is reproducible (§139)."""
import fcntl
import hashlib
import json
import os

from ..microkernel.kernel import Microkernel, TRANSITIONS

CRASH_POINTS = ("BEFORE_AUTHORIZATION", "AFTER_AUTHORIZATION", "BEFORE_EXECUTION", "AFTER_EXECUTION_BEFORE_ACK", "DURING_EVIDENCE_PERSISTENCE", "AFTER_ROUTE")


class Crash(RuntimeError):
    pass


class FencedWriter(RuntimeError):
    """Another writer has taken over this log: this kernel must stop (a zombie can never append again)."""


class LogCorrupt(RuntimeError):
    """A corrupt or broken log is refused for writing: a human repairs it; nothing is truncated."""


class DurableLog:
    """ONE WRITER AT A TIME, the newest wins: opening for writing appends a WRITER record with the next epoch; every append
    is a compare-and-append under an exclusive lock -- if the log grew by bytes this writer did not write, it is FENCED."""

    def __init__(self, path):
        self.path, self.prev, self.n, self.epoch, self.size = path, "0" * 64, 0, None, 0

    @classmethod
    def open_writer(cls, path):
        """Become THE writer: under the lock, load (chain-checked), cut a torn tail (bytes that never were a record), refuse
        a corrupt or broken log, append a WRITER record with the next epoch. Any older writer is fenced on its next append."""
        with open(path + ".lock", "a") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            try:
                recs, report = cls.load(path)
                if report.get("corruptAtLine") or report.get("chainBrokenAtLine"):
                    raise LogCorrupt("LOG_CORRUPT: %s -- a human must repair it; nothing was truncated" % {k: v for k, v in report.items() if k in ("corruptAtLine", "chainBrokenAtLine")})
                if report.get("tornTailDiscarded"):
                    with open(path, "r+b") as f:
                        f.truncate(report["intactBytes"]); f.flush(); os.fsync(f.fileno())
                    report["tornTailTruncated"] = True
                log = cls(path)
                log.n, log.prev = len(recs), (recs[-1]["hash"] if recs else "0" * 64)
                log.size = os.path.getsize(path) if os.path.exists(path) else 0
                log.epoch = max([r.get("epoch", 0) for r in recs if r.get("kind") == "WRITER"] or [0]) + 1
                log._append_unlocked({"kind": "WRITER", "epoch": log.epoch, "pid": os.getpid()})
            finally:
                fcntl.flock(lk, fcntl.LOCK_UN)
        return log, recs, report

    def append(self, rec, torn=False):
        with open(self.path + ".lock", "a") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            try:
                return self._append_unlocked(rec, torn)
            finally:
                fcntl.flock(lk, fcntl.LOCK_UN)

    def _append_unlocked(self, rec, torn=False):
        size = os.path.getsize(self.path) if os.path.exists(self.path) else 0
        if size != self.size:
            raise FencedWriter("FENCED_WRITER: the log changed underneath this writer (epoch %s) -- another writer has taken over; this kernel must stop" % self.epoch)
        body = dict(rec, seq=self.n + 1, prev=self.prev)
        body["hash"] = hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()
        line = json.dumps(body, sort_keys=True, default=str)
        with open(self.path, "a") as f:
            f.write(line[: len(line) // 2] if torn else line + "\n")            # torn: a crash mid-write leaves half a record
            f.flush(); os.fsync(f.fileno())
        if torn:
            raise Crash("DURING_EVIDENCE_PERSISTENCE")
        self.prev, self.n = body["hash"], self.n + 1
        self.size = os.path.getsize(self.path)
        return body

    @staticmethod
    def load(path):
        """Every intact record in order; a torn tail is DISCARDED AND REPORTED, never silently swallowed."""
        recs, report, prev = [], {"tornTailDiscarded": False, "intactBytes": 0}, "0" * 64
        if not os.path.exists(path):
            return recs, report
        with open(path, "rb") as f:
            lines = f.read().split(b"\n")
        for i, raw in enumerate(lines, 1):
            last = i == len(lines)
            if last and raw == b"":
                break
            try:
                r = json.loads(raw.decode())
            except ValueError:
                r = None
            if r is None or last:                                            # only the FINAL, newline-less fragment is a torn tail
                if last:
                    report.update(tornTailDiscarded=True, atLine=i); break
                report.update(corruptAtLine=i); break
            body = {k: v for k, v in r.items() if k != "hash"}
            if r.get("prev") != prev or r["hash"] != hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest():
                report.update(chainBrokenAtLine=i); break
            recs.append(r); prev = r["hash"]; report["intactBytes"] += len(raw) + 1
        return recs, report


class DurableMicrokernel(Microkernel):
    def __init__(self, log_path):
        super().__init__()
        if os.path.exists(log_path) and os.path.getsize(log_path) > 0:
            raise ValueError("LOG_NOT_EMPTY: this log has history -- use DurableMicrokernel.restore()")
        self.wal, _, _ = DurableLog.open_writer(log_path)
        self.crash_at, self.chaos_events, self.restore_report = None, [], None

    # write-ahead helpers
    def _wal(self, kind, **data):
        return self.wal.append(dict(kind=kind, **data))

    def _chaos(self, point):
        if self.crash_at == point:
            self.chaos_events.append({"crashedAt": point, "seq": self.wal.n})
            self.crash_at = None
            raise Crash(point)

    # persisted state changes
    def register_identity(self, peer_id, public_key, handler=None, role="PRODUCT"):
        self._wal("IDENTITY", peer=peer_id, publicKey=public_key, role=role)
        super().register_identity(peer_id, public_key, handler, role)

    def issue(self, grant):
        self._wal("GRANT", grant=grant.tuple(), id=grant.id)
        return self.authority.issue(grant)

    def prepare(self, mission_id, mission_type, requester, steps):
        self._wal("MISSION", mission=mission_id, type=mission_type, requester=requester, steps=steps)
        return super().prepare(mission_id, mission_type, requester, steps)

    def transition(self, mission_id, to):
        if to == "AUTHORIZED":
            self._chaos("BEFORE_AUTHORIZATION")                              # crash here: the authorization never happened
        if to not in TRANSITIONS[self.missions[mission_id]["state"]]:
            return super().transition(mission_id, to)                        # raises IllegalTransition
        self._wal("TRANSITION", mission=mission_id, to=to)
        m = super().transition(mission_id, to)
        if to == "AUTHORIZED":
            self._chaos("AFTER_AUTHORIZATION")
        return m

    def _before_handler(self, mission_id, key, step):
        self._wal("EXECUTING", mission=mission_id, step=key[1], resource=step["resource"])   # persisted BEFORE the handler runs, AFTER every refusal check
        self._chaos("BEFORE_EXECUTION")

    def route(self, mission_id, step, now=None, context=None):
        from ..microkernel.kernel import malformed
        if malformed(step):
            return super().route(mission_id, step, now, context)             # refused MALFORMED_STEP before any field is read
        key = (mission_id, step.get("id") or "%s:%s" % (step["resource"], step["action"]))
        if key in self.executed:
            return self._refuse({"mission": mission_id, "step": step, "at": now}, "DUPLICATE_EXECUTION: %s already ran in %s" % (key[1], mission_id))
        rec = super().route(mission_id, step, now, context)                 # EXECUTING is persisted by _before_handler, after every refusal check
        self._chaos("AFTER_EXECUTION_BEFORE_ACK")
        if rec["state"] == "RESULT":
            self.wal.append({"kind": "EVIDENCE", "mission": mission_id, "step": key[1], "ref": rec["evidence"], "raw": self.evidence[rec["evidence"]].decode()}, torn=(self.crash_at == "DURING_EVIDENCE_PERSISTENCE"))
        self._wal("ROUTE", mission=mission_id, step=key[1], state=rec["state"], why=rec.get("why"))
        self._chaos("AFTER_ROUTE")
        return rec

    def attach_evidence(self, blob):
        return super().attach_evidence(blob)

    @classmethod
    def restore(cls, log_path, handlers=None):
        """Rebuild the kernel from the log. State after restore is explainable: uncertain steps and RUNNING missions say why."""
        from ..microkernel.calculus import Grant
        wal, recs, report = DurableLog.open_writer(log_path)                 # the restorer TAKES OVER: a new epoch; any older writer is fenced
        k = cls.__new__(cls); Microkernel.__init__(k)
        k.wal, k.crash_at, k.chaos_events = wal, None, []
        report = dict(report, writerEpochs=[r["epoch"] for r in recs if r.get("kind") == "WRITER"] + [wal.epoch])
        executing, evidenced, routed = set(), set(), set()
        for r in recs:
            kd = r["kind"]
            if kd == "IDENTITY":
                Microkernel.register_identity(k, r["peer"], r["publicKey"], (handlers or {}).get(r["peer"]), r["role"])
            elif kd == "GRANT":
                g = r["grant"]; k.authority.issue(Grant(g["who"], g["action"], g["resource"], g["purposes"], g["conditions"], g["notBefore"], g["until"], g["sideEffects"], g["delegableDepth"], g["issuedBy"], g["mission"], g["decision"], g["parent"]))
            elif kd == "MISSION":
                Microkernel.prepare(k, r["mission"], r["type"], r["requester"], r["steps"])
            elif kd == "TRANSITION":
                Microkernel.transition(k, r["mission"], r["to"])
            elif kd == "EXECUTING":
                executing.add((r["mission"], r["step"])); k.executed.add((r["mission"], r["step"]))
            elif kd == "EVIDENCE":
                k.evidence[r["ref"]] = r["raw"].encode(); evidenced.add((r["mission"], r["step"])); k.missions[r["mission"]]["results"][json.loads(r["raw"])["step"]["resource"]] = r["ref"]
            elif kd == "ROUTE":
                routed.add((r["mission"], r["step"]))
        uncertain = sorted(executing - routed)
        for mid, m in k.missions.items():
            if m["state"] == "RUNNING":
                Microkernel.transition(k, mid, "OUTCOME_UNKNOWN")
                m["explanation"] = "found RUNNING at restart; uncertain steps: %s" % [s for mm, s in uncertain if mm == mid]
        k.restore_report = dict(report, records=len(recs), uncertainSteps=uncertain, missionsFoundRunning=[mid for mid, m in k.missions.items() if "explanation" in m])
        return k

    def resolve(self, mission_id, step_id, status_query=None):
        """§050: an uncertain step is resolved by evidence, by an idempotent status query, or by a human -- never re-run."""
        key = (mission_id, step_id)
        m = self.missions[mission_id]
        for ref, raw in self.evidence.items():
            e = json.loads(raw)
            if e.get("mission") == mission_id and e.get("step", {}).get("id") == step_id:
                return {"resolution": "EVIDENCE_FOUND", "state": "SUCCEEDED", "evidence": ref}
        if status_query is not None:
            st = status_query(mission_id, step_id)
            if st in ("DONE", "NOT_DONE"):
                self._wal("RESOLVED", mission=mission_id, step=step_id, by="STATUS_QUERY", status=st)
                return {"resolution": "STATUS_QUERY", "state": "SUCCEEDED" if st == "DONE" else "FAILED", "note": "recovered by the peer's idempotent status; no re-execution"}
        return {"resolution": "HUMAN_ESCALATION", "state": "OUTCOME_UNKNOWN", "why": "no evidence and no idempotent status for %s/%s; a human decides; retrying blindly is forbidden" % (mission_id, step_id)}
