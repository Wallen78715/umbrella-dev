"""TEST ORACLE -- NOT PART OF UMBRELLA.

Finding F-U15: no connected UMBRELLA read surface exposes a secret id, so a test cannot obtain one through UMBRELLA.
To exercise reveal_secret's AUTHORIZED success path anyway, this separate process opens the SAME MIND runtime that
UMBRELLA's MIND worker uses, read-only, and prints the demo secret's id and the character entity ids. It writes
nothing. It exists only so the gate path can be proven; it does not make reveal_secret usable by a Founder.
"""
import json
import os
import sys

sys.stdout, _out = sys.stderr, sys.stdout
sys.path.insert(0, os.environ["UMBRELLA_MIND_ROOT"])
from mind_universe.platform import MindPlatform  # noqa: E402
from mind_workstation.projects import ProjectRegistry  # noqa: E402

projects = ProjectRegistry().list_projects()
rec = projects[0] if isinstance(projects, list) else list(projects.values())[0]
P = MindPlatform(rec["runtime_root"], rec["project_id"])
secrets = P.knowledge._load("secrets")
chars = {P.universe.entity(c)["display_name"]: c for s in P.report("scenes")["scenes"] for c in s["characters"]}
_out.write(json.dumps({"secrets": {k: v["proposition"] for k, v in secrets.items()}, "characters": chars}) + "\n")
