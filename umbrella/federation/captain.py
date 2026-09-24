"""CAPTAIN MIND ADAPTER -- the real Captain, read-only (Experiment 02, as far as Captain's real surfaces allow).

The adapter asks Captain what it can do and believes Captain's OWN capability truth. Today Captain reports its
VOICE layer and captain_voice capability NOT CONNECTED, so Captain cannot take the communicator role -- and no
substitute may present itself as Captain. The synthetic communicator stays labelled synthetic.
"""
import os

from ..adapters import Adapter
from .. import manifests as M

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class CaptainMindAdapter(Adapter):
    host_script = os.path.join(HERE, "workers", "captain_host.py")
    identity_keys = ("commit", "tree")

    def __init__(self, captain_root, state_dir, timeout=60.0):
        os.makedirs(state_dir, exist_ok=True)
        super().__init__(M.get("CAPTAIN_MIND"), {"UMBRELLA_CAPTAIN_ROOT": captain_root, "CAPTAIN_STATE": state_dir},
                         timeout=timeout)

    def status(self):
        return self.call("status")

    def communication(self):
        """Captain's own answer to 'can you communicate with people?' -- carried, never upgraded."""
        out, _ = self.status()
        st = out["output"]
        voice_layer = st["layers"].get("CAPTAIN_VOICE", "UNKNOWN")
        voice_cap = st["capabilities"].get("captain_voice", {}).get("state", "UNKNOWN")
        can = voice_layer not in ("NOT CONNECTED", "NOT BUILT", "UNKNOWN") and \
            voice_cap not in ("NOT CONNECTED", "NOT BUILT", "UNKNOWN")
        return {"state": "AVAILABLE" if can else "NOT_CONNECTED",
                "because": "Captain's own capability truth: CAPTAIN_VOICE=%s, captain_voice=%s" % (voice_layer, voice_cap)}
