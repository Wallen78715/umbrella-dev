"""ADAPTERS. They may translate, validate, normalise and route. They may NOT invent, upgrade UNKNOWN, erase a
refusal, grant authority or fabricate reasoning.

Each adapter owns one worker process and one manifest. Connecting verifies the running system against the pinned
identity; anything else is INCOMPATIBLE and the worker is stopped. A disconnected adapter answers NOT_CONNECTED --
it never substitutes anything for the system it fronts.
"""
import os
import subprocess

from .canonical import digest
from .rpc import Worker, WorkerUnavailable, WorkerProtocolError

HERE = os.path.dirname(os.path.abspath(__file__))
CONNECTION_STATES = ("NOT_CONNECTED", "CONNECTED", "INCOMPATIBLE", "UNAVAILABLE")
ENFORCEMENT = "UMBRELLA_ENFORCED"   # F-U8: frozen MIND cannot check WHITEBOXX authority; this adapter is the monitor


class _WriteGrant:
    """Minted ONLY by WhiteboxAdapter.protected_confirm, and only while the WHITEBOXX worker is inside its frozen
    execute() and has called back for this exact action and payload digest. Live for that callback, single use."""
    __slots__ = ("ticket", "action", "payload_digest", "used")

    def __init__(self, ticket, action, payload_digest):
        self.ticket, self.action, self.payload_digest, self.used = ticket, action, payload_digest, False


_LIVE_GRANTS = set()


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

    def live_identity_violations(self):
        """Re-read the frozen checkout NOW (a worker's handshake was computed once, at start)."""
        root = next((v for k, v in self.env.items() if k.endswith("_ROOT")), None)
        if root is None:
            return ["no frozen root known for %s" % self.system_id]
        g = lambda *a: subprocess.run(["git", *a], cwd=root, capture_output=True, text=True).stdout.strip()
        pin, v = self.manifest["candidateIdentity"], []
        if (g("rev-parse", "HEAD"), g("rev-parse", "HEAD^{tree}")) != (pin["commit"], pin["tree"]):
            v.append("%s frozen checkout is no longer at its pinned commit and tree" % self.system_id)
        if g("status", "--porcelain", "--untracked-files=no"):
            v.append("%s frozen checkout has modified tracked files" % self.system_id)
        return v


class MindAdapter(Adapter):
    """MIND: reasoning. Reads only through ask/report.

    THE SINGLE WRITE GATEWAY (Founder ruling F-U8, UMBRELLA_ENFORCED). execute_protected is the only method that
    can reach MIND's four protected writes, and it requires a live _WriteGrant -- which exists only while the
    WHITEBOXX worker is inside its frozen execute() after a verified Founder confirmation. The generic call()
    refuses the worker's write operation from anywhere else."""
    host_script = os.path.join(HERE, "workers", "mind_host.py")
    identity_keys = ("commit", "tree")

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._writing = False

    def call(self, op, args=None, on_callback=None):
        if op == "write" and not self._writing:
            raise PermissionError("MIND writes are reachable only through the UMBRELLA_ENFORCED gateway "
                                  "(MindAdapter.execute_protected with a live WHITEBOXX grant)")
        return super().call(op, args, on_callback)

    def ask(self, question):
        return self.call("ask", {"question": question})

    def report(self, kind, args=None):
        kinds = self.manifest["capabilities"]["mind.report"]["kinds"]
        if kind not in kinds:
            raise ValueError("report kind %r is not in the manifest" % kind)
        args = dict(args or {})
        if set(args) != set(kinds[kind]):
            raise ValueError("report kind %r takes exactly %s" % (kind, sorted(kinds[kind])))
        return self.call("report", {"kind": kind, "args": args})

    def execute_protected(self, grant, action, payload):
        if not isinstance(grant, _WriteGrant) or grant not in _LIVE_GRANTS or grant.used:
            raise PermissionError("no live WHITEBOXX write grant; the UMBRELLA_ENFORCED gateway refuses")
        grant.used = True
        cap = self.manifest["capabilities"].get(action)
        if cap is None or cap["kind"] != "PROTECTED_WRITE" or action != grant.action:
            raise PermissionError("%r is not the protected MIND capability WHITEBOXX authorized" % action)
        if digest(payload) != grant.payload_digest:
            raise PermissionError("payload does not match the digest WHITEBOXX executed against")
        self._writing = True
        try:
            return self.call("write", {"action": action, "payload": payload, "ticket": grant.ticket})
        finally:
            self._writing = False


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

    def read_gate(self, session, principal, workspace, scope, bound, proof):
        return self.call("read_gate", {"session": session, "principal": principal, "workspace": workspace,
                                       "scope": scope, "bound": bound, "proof": proof})

    def verify_claim(self, claim):
        return self.call("verify_claim", {"claim": claim})

    def verify_product_record(self, envelope, public_key):
        return self.call("verify_product_record", {"envelope": envelope, "publicKey": public_key})

    def protected_challenge(self, session, principal, workspace, action, target, scope, payload_digest, bound, proof):
        return self.call("protected_challenge", {"session": session, "principal": principal, "workspace": workspace,
                                                 "action": action, "target": target, "scope": scope,
                                                 "payloadDigest": payload_digest, "bound": bound, "proof": proof})

    def protected_confirm(self, challenge_id, signer, signature, payload, mind_available, on_callback):
        def gated(name, args):
            if name != "mind_write":
                raise PermissionError("undeclared callback %r" % name)
            grant = _WriteGrant(args["ticket"], args["action"], args["payloadDigest"])
            _LIVE_GRANTS.add(grant)
            try:
                return on_callback(name, args, grant)
            finally:
                _LIVE_GRANTS.discard(grant)
        return self.call("protected_confirm", {"challengeId": challenge_id, "signer": signer,
                                               "signature": signature, "payload": payload,
                                               "mind_available": mind_available}, on_callback=gated)
