"""EVIDENCE LEDGER -- append-only, hash-chained, and refused if tampered with.

Each event records what happened, who requested it, which system acted, which authority applied, what came back.
Every event carries the hash of the one before it, so deleting, reordering or editing any event breaks the chain,
and UMBRELLA refuses to open a ledger whose chain does not verify (fail closed, never repair).
"""
import json
import os
import time

from .canonical import digest

GENESIS = "0" * 64
EVENT_TYPES = ("MESSAGE_ACCEPTED", "MESSAGE_REJECTED", "SESSION_CHALLENGE_ISSUED", "SESSION_OPENED",
               "SESSION_REFUSED", "READ_REFUSED", "REASONING_RESULT", "PROTECTED_CHALLENGE_ISSUED",
               "PROTECTED_REFUSED", "PROTECTED_RESULT", "SYSTEM_CONNECTED", "SYSTEM_DISCONNECTED",
               "SYSTEM_REFUSED_CONNECTION", "SYSTEM_UNAVAILABLE", "HEALTH", "CLAIM_ISSUED", "CLAIM_VERDICT",
               "KILL_SWITCH", "BRIDGE_RESTORED", "INCIDENT_OPENED", "INCIDENT_RESOLVED", "DEGRADED_REASONING",
               "DEGRADED_REFUSED")


class LedgerCorrupt(RuntimeError):
    pass


class Ledger:
    def __init__(self, path, event_types=EVENT_TYPES):
        self.path = path
        self.event_types = tuple(event_types)
        self._events = []
        self._message_ids = set()
        if os.path.exists(path):
            with open(path) as f:
                for line in f:
                    if line.strip():
                        self._events.append(json.loads(line))
            bad = self.verify()
            if bad:
                raise LedgerCorrupt("ledger chain broken at event %s: %s; refusing to continue on altered evidence"
                                    % bad)
            for e in self._events:
                mid = e["detail"].get("messageId") if e["type"] in ("MESSAGE_ACCEPTED",) else None
                if mid:
                    self._message_ids.add(mid)

    def verify(self):
        prev = GENESIS
        for i, e in enumerate(self._events):
            body = {k: v for k, v in e.items() if k != "hash"}
            if e.get("seq") != i:
                return (i, "sequence gap")
            if e.get("prev") != prev:
                return (i, "previous-hash mismatch")
            if digest(body) != e.get("hash"):
                return (i, "event content altered")
            prev = e["hash"]
        return None

    def verify_disk(self):
        """The file on disk must still be exactly the chain held in memory: same length, same hashes, valid chain."""
        try:
            with open(self.path) as f:
                disk = [json.loads(ln) for ln in f if ln.strip()]
        except (OSError, ValueError) as e:
            return "evidence file unreadable: %s" % e
        if [e.get("hash") for e in disk] != [e["hash"] for e in self._events]:
            return "evidence file differs from the chain in memory (%d on disk, %d in memory)" % (len(disk), len(self._events))
        prev = GENESIS
        for i, e in enumerate(disk):
            if e.get("prev") != prev or digest({k: v for k, v in e.items() if k != "hash"}) != e.get("hash"):
                return "evidence file chain broken at event %d" % i
            prev = e["hash"]
        return None

    def seen(self, message_id) -> bool:
        return message_id in self._message_ids

    def append(self, etype, *, correlation_id=None, principal=None, system=None, candidate=None, detail=None):
        if etype not in self.event_types:
            raise ValueError("undeclared event type %r" % etype)
        detail = json.loads(json.dumps(detail or {}, sort_keys=True))    # FROZEN copy: a caller changing its own
        body = {"seq": len(self._events), "prev": self._events[-1]["hash"] if self._events else GENESIS,  # object later
                "at": time.time(), "type": etype, "correlationId": correlation_id, "principal": principal,  # must never
                "system": system, "candidate": candidate, "detail": detail}                              # alter history
        event = dict(body, hash=digest(body))
        with open(self.path, "a") as f:
            f.write(json.dumps(event, sort_keys=True) + "\n")
            f.flush()
            os.fsync(f.fileno())
        self._events.append(event)
        if etype == "MESSAGE_ACCEPTED":
            self._message_ids.add(event["detail"]["messageId"])
        return event

    def events(self, correlation_id=None):
        return [dict(e) for e in self._events if correlation_id is None or e["correlationId"] == correlation_id]
