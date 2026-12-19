"""DEVICES, SEMANTIC ACTIONS, EVENTS AND THE EVENT FIREWALL. A device's trust state is a proven state machine in which
a Bluetooth or network CONNECTION is never an identity: attestation moves a device to ATTESTED, calibration to
CALIBRATED, and anything can drop to DEGRADED or UNTRUSTED (§073). A device emits SEMANTIC ACTIONS (STEP, TURN, GRAB ...)
independent of its physics; each product interprets them in its own world and the bus never transforms them (§074).
Events are typed, bounded, purpose-aware, versioned and privacy-scoped (§075); a subscriber receives an event only after
the FIREWALL checks authority, purpose, subject, privacy, version and freshness (§076). Constrained devices negotiate a
declared degraded mode, never a silent one (§090)."""
import json
import time

ACTIONS = ("STEP", "TURN", "REACH", "GRAB", "POINT", "PUSH", "PULL", "STOMP", "JUMP", "ROTATE", "ASCEND", "DESCEND", "BRAKE", "BOOST")
TRUST = {"DEVICE_UNKNOWN": {"DEVICE_DECLARED"}, "DEVICE_DECLARED": {"DEVICE_CONNECTED", "DEVICE_UNTRUSTED"}, "DEVICE_CONNECTED": {"DEVICE_ATTESTED", "DEVICE_DEGRADED", "DEVICE_UNTRUSTED"},
         "DEVICE_ATTESTED": {"DEVICE_CALIBRATED", "DEVICE_DEGRADED", "DEVICE_UNTRUSTED"}, "DEVICE_CALIBRATED": {"DEVICE_DEGRADED", "DEVICE_UNTRUSTED"},
         "DEVICE_DEGRADED": {"DEVICE_CONNECTED", "DEVICE_UNTRUSTED"}, "DEVICE_UNTRUSTED": set()}
EVIDENCE_FOR = {"DEVICE_ATTESTED": "attestation", "DEVICE_CALIBRATED": "calibration"}
EVENT_FIELDS = ("type", "version", "subject", "purpose", "privacy", "observedAt", "device", "payload")
MAX_EVENT_AGE = 5.0
FUTURE_SKEW = 2.0


class IllegalDeviceTransition(RuntimeError):
    pass


class DeviceRegistry:
    def __init__(self):
        self.devices = {}

    def declare(self, device_id, kind, constraints=None):
        self.devices[device_id] = {"kind": kind, "state": "DEVICE_UNKNOWN", "history": ["DEVICE_UNKNOWN"], "constraints": dict(constraints or {}), "evidence": {}}
        return self.transition(device_id, "DEVICE_DECLARED")

    def transition(self, device_id, to, evidence=None):
        d = self.devices[device_id]
        if to not in TRUST[d["state"]]:
            raise IllegalDeviceTransition("%s -> %s is not a legal device transition" % (d["state"], to))
        if to in EVIDENCE_FOR and not (evidence and evidence.get("kind") == EVIDENCE_FOR[to]):
            raise IllegalDeviceTransition("%s needs %s evidence; a connection is not an identity" % (to, EVIDENCE_FOR[to]))
        if evidence:
            d["evidence"][to] = evidence
        d["state"] = to; d["history"].append(to)
        return d

    def to_json(self):
        return json.dumps(self.devices, sort_keys=True)

    @classmethod
    def from_json(cls, text):
        """Restore by REPLAYING each device's history through the state machine: a tampered history (an illegal jump, a
        missing attestation record) is refused, never trusted because it was saved."""
        saved, reg = json.loads(text), cls()
        for dev_id, d in saved.items():
            reg.devices[dev_id] = {"kind": d["kind"], "state": "DEVICE_UNKNOWN", "history": ["DEVICE_UNKNOWN"], "constraints": d["constraints"], "evidence": {}}
            for to in d["history"][1:]:
                reg.transition(dev_id, to, evidence=d["evidence"].get(to))
        return reg

    def negotiate(self, device_id):
        """Constrained devices get a DECLARED degraded mode: fewer actions, longer freshness, said out loud."""
        d = self.devices[device_id]; c = d["constraints"]
        mode = {"mode": "FULL", "actions": list(ACTIONS), "maxEventAge": MAX_EVENT_AGE}
        if c.get("battery", 100) < 20 or c.get("bandwidth", "high") == "low":
            mode = {"mode": "LOW_POWER", "actions": ["STEP", "TURN", "BRAKE"], "maxEventAge": MAX_EVENT_AGE * 4, "declaredBecause": {k: v for k, v in c.items()}}
        if c.get("offline"):
            mode = dict(mode, mode="OFFLINE_QUEUE", note="events are queued locally and carry their observation time; nothing is delivered until reconnection")
        return mode


def event(type_, version, subject, purpose, privacy, device, payload, observed_at=None):
    e = {"type": type_, "version": version, "subject": subject, "purpose": purpose, "privacy": privacy, "observedAt": time.time() if observed_at is None else observed_at, "device": device, "payload": payload}
    missing = [k for k in EVENT_FIELDS if e.get(k) is None]
    if missing:
        raise ValueError("EVENT_INCOMPLETE: %s" % ", ".join(missing))
    if type_ == "SEMANTIC_ACTION" and payload.get("action") not in ACTIONS:
        raise ValueError("UNKNOWN_SEMANTIC_ACTION: %r" % payload.get("action"))
    return e


class Firewall:
    """Subscribing to a type is not a right to receive it."""

    def __init__(self, registry):
        self.registry, self.subscribers, self.delivered = registry, {}, []

    def subscribe(self, subscriber, types, purposes, subjects, privacy, versions):
        self.subscribers[subscriber] = {"types": set(types), "purposes": set(purposes), "subjects": set(subjects), "privacy": set(privacy), "versions": set(versions)}

    def deliver(self, e, subscriber, now=None):
        now = time.time() if now is None else now
        s = self.subscribers.get(subscriber)
        if s is None:
            return {"delivered": False, "why": "NO_SUBSCRIPTION"}
        if e["type"] not in s["types"]:
            return {"delivered": False, "why": "AUTHORITY: %s may not receive %s" % (subscriber, e["type"])}
        if e["purpose"] not in s["purposes"]:
            return {"delivered": False, "why": "PURPOSE: %s is not a purpose %s subscribed for" % (e["purpose"], subscriber)}
        if e["subject"] not in s["subjects"] and "*" not in s["subjects"]:
            return {"delivered": False, "why": "SUBJECT: %s may not receive events about %s" % (subscriber, e["subject"])}
        if e["privacy"] not in s["privacy"]:
            return {"delivered": False, "why": "PRIVACY: %s events are outside %s's scope" % (e["privacy"], subscriber)}
        if e["version"] not in s["versions"]:
            return {"delivered": False, "why": "VERSION: %s unsupported by %s" % (e["version"], subscriber)}
        d = self.registry.devices.get(e["device"])
        max_age = self.registry.negotiate(e["device"])["maxEventAge"] if d else MAX_EVENT_AGE
        if e["observedAt"] > now + FUTURE_SKEW:
            return {"delivered": False, "why": "FRESHNESS: observed %.1fs in the future" % (e["observedAt"] - now)}   # found by the hostile instrument
        if now - e["observedAt"] > max_age:
            return {"delivered": False, "why": "FRESHNESS: observed %.1fs ago, limit %.1fs" % (now - e["observedAt"], max_age)}
        if d is None or d["state"] not in ("DEVICE_ATTESTED", "DEVICE_CALIBRATED"):
            return {"delivered": False, "why": "DEVICE_TRUST: %s is %s; only attested or calibrated devices may inject events" % (e["device"], d["state"] if d else "unknown")}
        self.delivered.append((subscriber, e["type"], e["payload"].get("action")))
        return {"delivered": True, "event": e}


def interpret(product_vocabulary, e):
    """A product interprets a semantic action in ITS world; the bus never did."""
    return product_vocabulary.get(e["payload"]["action"], "UNINTERPRETED")
