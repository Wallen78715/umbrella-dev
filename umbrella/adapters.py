"""ADAPTERS. They may translate, validate, normalise and route. They may NOT invent, upgrade UNKNOWN, erase a
refusal, grant authority or fabricate reasoning.

Each adapter owns one worker process and one manifest. Connecting verifies the running system against the pinned
identity; anything else is INCOMPATIBLE and the worker is stopped. A disconnected adapter answers NOT_CONNECTED --
it never substitutes anything for the system it fronts.
"""
import os

from .canonical import digest
from .rpc import Worker, WorkerUnavailable, WorkerProtocolError

HERE = os.path.dirname(os.path.abspath(__file__))
CONNECTION_STATES = ("NOT_CONNECTED", "CONNECTED", "INCOMPATIBLE", "UNAVAILABLE")


class NotConnected(RuntimeError):
    pass


class Adapter:
    host_script = None
    identity_keys = ("commit", "tree")

    def __init__(self, manifest, env, host_script=None, timeout=60.0):
        self.manifest, self.env, self.timeout = manifest, env, timeout
        self.host_script = host_script or self.host_script
        self.worker = None
        self.state = "NOT_CONNECTED"
        self.identity = None
        self.why = None

    @property
    def system_id(self):
        return self.manifest["systemId"]

    def identity_violations(self, hello):
        pin = self.manifest["candidateIdentity"]
        v = []
        if hello.get("system") != self.system_id:
            v.append("worker reports system %r, manifest is %r" % (hello.get("system"), self.system_id))
        for k in self.identity_keys:
            if hello.get(k) != pin[k]:
                v.append("%s %s does not match the pinned %s" % (k, hello.get(k), pin[k]))
        if hello.get("tracked_changes") != 0:
            v.append("the frozen checkout has %s tracked modifications" % hello.get("tracked_changes"))
        for k, want in self.manifest["protocolVersions"].items():
            if k.isupper() and hello.get(k) != want:
                v.append("%s %s is not the pinned %s; no downgrade or upgrade is negotiated" % (k, hello.get(k), want))
        return v

    def connect(self):
        self.disconnect()
        try:
            self.worker = Worker(self.host_script, self.env, timeout=self.timeout)
            hello, _ = self.worker.call("hello")
        except (WorkerUnavailable, WorkerProtocolError) as e:
            self._drop("UNAVAILABLE", str(e))
            return {"state": self.state, "why": [self.why]}
        v = self.identity_violations(hello)
        if v:
            self._drop("INCOMPATIBLE", "; ".join(v))
            return {"state": self.state, "why": v}
        self.identity, self.state, self.why = hello, "CONNECTED", None
        return {"state": self.state, "identity": hello}

    def _drop(self, state, why):
        if self.worker:
            self.worker.stop()
        self.worker, self.state, self.why = None, state, why

    def disconnect(self):
        if self.worker:
            self.worker.stop()
        self.worker, self.identity = None, None
        self.state = "NOT_CONNECTED"
        return {"state": self.state}

    def call(self, op, args=None, on_callback=None):
        if self.state != "CONNECTED" or self.worker is None:
            raise NotConnected("%s is %s" % (self.system_id, self.state))
        try:
            return self.worker.call(op, args, on_callback=on_callback)
        except WorkerUnavailable as e:
            self._drop("UNAVAILABLE", str(e))
            raise NotConnected("%s became UNAVAILABLE: %s" % (self.system_id, e))

    def candidate(self):
        return self.manifest["candidateIdentity"]["commit"]


class MindAdapter(Adapter):
    """MIND: reasoning. Reads only through ask/report. There is deliberately no public write method: the only path
    to a MIND write is execute_protected, reached from inside WHITEBOXX's execute() via the worker callback."""
    host_script = os.path.join(HERE, "workers", "mind_host.py")
    identity_keys = ("commit", "tree")

    def ask(self, question):
        return self.call("ask", {"question": question})

    def report(self, kind):
        if kind not in self.manifest["capabilities"]["mind.report"]["kinds"]:
            raise ValueError("report kind %r is not in the manifest" % kind)
        return self.call("report", {"kind": kind})

    def execute_protected(self, ticket, action, payload, payload_digest):
        cap = self.manifest["capabilities"].get(action)
        if cap is None or cap["kind"] != "PROTECTED_WRITE":
            raise PermissionError("%r is not a protected MIND capability" % action)
        if digest(payload) != payload_digest:
            raise PermissionError("payload does not match the digest WHITEBOXX executed against")
        return self.call("write", {"action": action, "payload": payload, "ticket": ticket})


class WhiteboxAdapter(Adapter):
    """WHITEBOXX: authority. Every call returns WHITEBOXX's decision as data; this adapter never decides."""
    host_script = os.path.join(HERE, "workers", "whiteboxx_host.py")
    identity_keys = ("commit", "tree")

    def session_challenge(self, principal, workspace, scope):
        return self.call("session_challenge", {"principal": principal, "workspace": workspace, "scope": scope})

    def session_confirm(self, challenge_id, signer, signature):
        return self.call("session_confirm", {"challengeId": challenge_id, "signer": signer, "signature": signature})

    def end_session(self, session):
        return self.call("end_session", {"session": session})

    def read_gate(self, session, principal, workspace, scope):
        return self.call("read_gate", {"session": session, "principal": principal, "workspace": workspace,
                                       "scope": scope})

    def protected_challenge(self, session, principal, workspace, action, target, scope, payload_digest):
        return self.call("protected_challenge", {"session": session, "principal": principal, "workspace": workspace,
                                                 "action": action, "target": target, "scope": scope,
                                                 "payloadDigest": payload_digest})

    def protected_confirm(self, challenge_id, signer, signature, payload, mind_available, on_callback):
        return self.call("protected_confirm", {"challengeId": challenge_id, "signer": signer,
                                               "signature": signature, "payload": payload,
                                               "mind_available": mind_available}, on_callback=on_callback)
