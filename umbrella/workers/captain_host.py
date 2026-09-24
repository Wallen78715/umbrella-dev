"""CAPTAIN MIND worker -- READ-ONLY onboarding (consolidation §013). Runs Captain Mind CM-04B from its read-only
frozen checkout, in its own process, with its own state directory. Exposes status() and nothing else: Captain's
command pipeline accepts commands only from EBRAHIM, and Umbrella never issues them."""
import json
import os
import sys

sys.path.insert(0, __file__.rsplit("/umbrella/", 1)[0])
from umbrella.workers import host_common as H  # noqa: E402

ROOT = os.environ["UMBRELLA_CAPTAIN_ROOT"]
sys.path.insert(0, ROOT)
from captain_mind.kernel import CaptainMind  # noqa: E402

IDENTITY = H.git_identity(ROOT)
KERNEL = CaptainMind(os.environ["CAPTAIN_STATE"])      # Captain's own sovereign state, never the frozen tree


def hello():
    return {"system": "CAPTAIN_MIND", **IDENTITY, "captainId": KERNEL.identity.captain_id}


def status():
    st = json.loads(json.dumps(KERNEL.status(), default=str))
    return {"system": "CAPTAIN_MIND", "candidate": IDENTITY["commit"], "operation": "captain_mind.status",
            "output": st, "transformations": ["serialised with json default=str inside the Captain worker"]}


H.serve({"hello": hello, "status": status})
