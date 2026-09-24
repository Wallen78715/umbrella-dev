"""Test harness. Builds a real UMBRELLA over the real frozen MIND and WHITEBOXX checkouts, with a Founder key and a
second, non-Founder principal ("guest") for isolation tests. Nothing here is a mock of either frozen system; hostile
fixtures replace a worker only where a test says so."""
import os
import shutil
import subprocess
import tempfile

import sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from umbrella import founder as F, protocol as P, session_capability as SC  # noqa: E402
from umbrella.orchestrator import Umbrella  # noqa: E402

MIND_ROOT = os.environ.get("UMBRELLA_MIND_ROOT", "/home/claude/frozen-systems/mind")
WBX_ROOT = os.environ.get("UMBRELLA_WBX_ROOT", "/home/claude/frozen-systems/whiteboxx")
CAPTAIN_ROOT = os.environ.get("UMBRELLA_CAPTAIN_ROOT", "/home/claude/frozen-systems/captain_mind")
FAKE_MIND = os.path.join(ROOT, "tests", "fixtures", "fake_mind_host.py")


def frozen_identity(root):
    def g(*a):
        return subprocess.run(["git", *a], cwd=root, capture_output=True, text=True).stdout.strip()
    return {"commit": g("rev-parse", "HEAD"), "tree": g("rev-parse", "HEAD^{tree}"),
            "status": g("status", "--porcelain", "--untracked-files=all", "--ignored")}


class Rig:
    def __init__(self, *, challenge_ttl=120.0, capability_ttl=900.0, manifests=None, host_scripts=None, connect=True,
                 state_dir=None, keys_dir=None, mind_project="demo", claim_valid_for=300.0, worker_timeout=60,
                 mind_root=None):
        self.dir = keys_dir or tempfile.mkdtemp(prefix="umbrella-test-")
        self.founder_key = os.path.join(self.dir, "founder.key")
        self.guest_key = os.path.join(self.dir, "guest.key")
        if not os.path.exists(self.founder_key):
            F.generate_keypair(self.founder_key)
            F.generate_keypair(self.guest_key)
        self.principals = {"founder": {"publicKey": F.public_hex_of(self.founder_key), "role": "founder"},
                           "guest": {"publicKey": F.public_hex_of(self.guest_key), "role": "principal"}}
        self.state_dir = state_dir or os.path.join(self.dir, "state")
        self.u = Umbrella(self.state_dir, mind_root=mind_root or MIND_ROOT, wbx_root=WBX_ROOT, principals=self.principals,
                          manifests=manifests, host_scripts=host_scripts, challenge_ttl=challenge_ttl,
                          capability_ttl=capability_ttl, mind_project=mind_project, timeout=worker_timeout,
                          claim_valid_for=claim_valid_for,
                          founder_public_key=self.principals["founder"]["publicKey"])   # TEST key only
        self.caps = {}          # session id -> capability secret, as the requester received it
        if connect:
            self.u.connect("WHITEBOXX")
            self.u.connect("MIND")

    def key(self, who):
        return self.founder_key if who == "founder" else self.guest_key

    def envelope(self, mtype, principal, payload, *, secret=None, **kw):
        """Build an envelope; if it names a session we hold a capability for, attach the request-bound proof."""
        kw.setdefault("source", "FOUNDER_CHANNEL" if mtype.endswith("CONFIRM") else "CLIENT")
        env = P.make(mtype, principal, payload, **kw)
        secret = secret if secret is not None else self.caps.get(kw.get("session"))
        if secret:
            SC.attach(env, secret)
        return env

    def send(self, mtype, principal, payload, **kw):
        return self.u.handle(self.envelope(mtype, principal, payload, **kw))

    def open_session(self, principal="founder", workspace="w1", scope=("mind.ask", "mind.report"), signer=None):
        r = self.send("SESSION_OPEN_REQUEST", principal, {"workspace": workspace, "scope": list(scope)})
        assert r["outcome"] == "CHALLENGE_ISSUED", r
        conf = F.sign_challenge(self.key(signer or principal), r["challenge"])
        r2 = self.send("SESSION_OPEN_CONFIRM", principal, conf)
        if r2.get("session"):
            self.caps[r2["session"]] = r2["sessionCapability"]
        return r2.get("session"), r2

    def ask(self, session, question, principal="founder", workspace="w1"):
        return self.send("REASONING_REQUEST", principal, {"workspace": workspace, "question": question},
                         session=session, capability="mind.ask")

    def request_protected(self, session, capability, action_payload, target="S1", principal="founder",
                          workspace="w1"):
        return self.send("PROTECTED_ACTION_REQUEST", principal,
                         {"workspace": workspace, "target": target, "actionPayload": action_payload},
                         session=session, capability=capability)

    def confirm(self, challenge, signer="founder", principal="founder", correlation_id=None):
        return self.send("PROTECTED_ACTION_CONFIRM", principal, F.sign_challenge(self.key(signer), challenge),
                         correlation_id=correlation_id)

    def close(self):
        self.u.shutdown()

    def destroy(self):
        self.close()
        shutil.rmtree(self.dir, ignore_errors=True)


REGISTER = {"source_id": "umbrella-test-notes", "kind": "NOTES", "version": "v1", "supplied_by": "operator:founder",
            "description": "registered through UMBRELLA"}
ANCHOR_DANGLING = {"scene_ref": "S1", "story_time": 1.0, "evidence_id": "no-such-evidence"}
