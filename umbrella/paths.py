"""WHERE THINGS ARE (Track 2 §063): one place, no machine-bound path anywhere in the code.

Resolution: an explicit environment variable wins; otherwise a location relative to the WORKSPACE (the directory
holding this repository, or UMBRELLA_WORKSPACE). A clean room sets the variables (scripts/materialize.py prints them);
a workspace provides frozen-systems/ and inputs/ beside the repository."""
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.environ.get("UMBRELLA_WORKSPACE", os.path.dirname(REPO))
_FROZEN = {"mind": "UMBRELLA_MIND_ROOT", "whiteboxx": "UMBRELLA_WBX_ROOT", "captain_mind": "UMBRELLA_CAPTAIN_ROOT"}


def frozen(name):
    return os.environ.get(_FROZEN[name], os.path.join(WORKSPACE, "frozen-systems", name))


def mind_bundle():
    return os.environ.get("UMBRELLA_MIND_BUNDLE", os.path.join(WORKSPACE, "inputs", "MIND-MASTER.bundle"))


def wbx_bundle():
    return os.environ.get("UMBRELLA_WBX_BUNDLE", os.path.join(WORKSPACE, "inputs", "whiteboxx-pre-external-01.bundle"))


def outputs_dir():
    """Delivered outputs are scanned only where a deployment names them; None means 'not configured', never a guess."""
    return os.environ.get("UMBRELLA_OUTPUTS_DIR")
