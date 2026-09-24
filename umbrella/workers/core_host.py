"""UMBRELLA TRUST CORE -- its own process. The control plane, reachable only over this IPC contract.

Operations: hello, status, propose, commit, policy_for, route_permits, twin. There is deliberately NO operation that
signs caller-supplied material: a Core that signed on request would be a signing oracle and a Core bypass.
The Core keeps its own control-plane evidence file; it never sees a payload.
"""
import json
import os
import sys

sys.path.insert(0, __file__.rsplit("/umbrella/", 1)[0])
from umbrella.workers import host_common as H  # noqa: E402
from umbrella.mesh.core import TrustCore, CoreRefused  # noqa: E402
from umbrella.mesh.core_client import CORE_PROTOCOL_VERSION  # noqa: E402

CORE = TrustCore(os.environ["CORE_STATE"], os.environ["FOUNDER_PUBLIC_KEY"],
                 policy_ttl=float(os.environ.get("CORE_POLICY_TTL", "600")),
                 change_ttl=float(os.environ.get("CORE_CHANGE_TTL", "120")),
                 pins=json.loads(os.environ.get("CORE_PINS", "{}")))
PROTOCOL = os.environ.get("CORE_PROTOCOL_OVERRIDE", CORE_PROTOCOL_VERSION)   # used only to prove mismatch refusal


def hello():
    return {"service": "UMBRELLA_TRUST_CORE", "coreProtocol": PROTOCOL, "pid": os.getpid(),
            "publicKey": CORE.public_key, "policyVersion": CORE.policy_version}


def status():
    return {"state": "CORE_ONLINE", "pid": os.getpid(), "policyVersion": CORE.policy_version}


def commit(confirmation):
    try:
        return {"committed": CORE.commit(confirmation)}
    except CoreRefused as e:
        return {"refused": str(e)}


H.serve({"hello": hello, "status": status, "propose": lambda change: CORE.propose(change), "commit": commit,
         "policy_for": lambda node_id: CORE.policy_for(node_id),
         "route_permits": lambda source, destination, operation: CORE.route_permits(source, destination, operation),
         "twin": lambda: CORE.twin()})
