"""MIND worker host. Runs in its own process from the read-only frozen MIND checkout.

It calls MIND only through the surfaces MIND's contract lists: MindPlatform (Platform API 1.3.0) and
mind_language.nl.ask (the listed natural-language surface). It never reads MIND's store directly and never
imports an internal engine. MIND's output is serialised with MIND's own MindPlatform.to_json and returned
VERBATIM under "output"; this host adds identity, it does not interpret.
"""
import json
import os
import sys

sys.path.insert(0, __file__.rsplit("/umbrella/", 1)[0])
from umbrella.workers import host_common as H  # noqa: E402

ROOT = os.environ["UMBRELLA_MIND_ROOT"]
sys.path.insert(0, ROOT)

from mind_universe.platform import MindPlatform, PLATFORM_API_VERSION  # noqa: E402
from mind_language import nl  # noqa: E402

IDENTITY = H.git_identity(ROOT)
IDENTITY["PLATFORM_API_VERSION"] = PLATFORM_API_VERSION

WRITE_SIGNATURES = {
    "mind.ingest": ("ingest", ("text",), ("fmt", "name")),
    "mind.anchor": ("anchor", ("scene_ref", "story_time", "evidence_id"), ("reason", "supersede")),
    "mind.register_source": ("register_source", ("source_id", "kind", "version", "supplied_by"), ("description",)),
    "mind.reveal_secret": ("reveal_secret", ("secret_id", "to_character", "at", "pathway", "from_character",
                                             "evidence_id"), ("scene_ref", "to_audience", "reason")),
}

_platform = None


def platform():
    global _platform
    if _platform is None:
        project = os.environ.get("UMBRELLA_MIND_PROJECT", "demo")
        if project.startswith("fresh:"):
            # An empty universe through the Platform API alone: MindPlatform(runtime_root, universe_id).
            uid = project.split(":", 1)[1]
            _platform = MindPlatform(os.path.join(os.environ["MIND_WORKSTATION_HOME"], "fresh", uid), uid)
            return _platform
        if project == "demo":
            from mind_workstation.projects import ProjectRegistry
            from mind_workstation.demo import build_demo_project
            rec = build_demo_project(ProjectRegistry())
        else:
            from mind_workstation.projects import ProjectRegistry
            rec = ProjectRegistry().get(project)
        _platform = MindPlatform(rec["runtime_root"], rec["project_id"])
    return _platform


def _wrap(operation, output):
    P = platform()
    return {"system": "MIND", "candidate": IDENTITY["commit"], "api": PLATFORM_API_VERSION,
            "operation": operation, "output": json.loads(P.to_json(output)),
            "transformations": ["serialised by MindPlatform.to_json inside the MIND worker"]}


def hello():
    return {"system": "MIND", **IDENTITY}


def ask(question):
    a = nl.ask(platform(), question)
    return _wrap("mind.ask", {"question": a.question, "intent": a.intent, "understood": a.understood,
                              "prose": a.prose, "structured": a.structured, "provenance": a.provenance})


def report(kind, args=None):
    return _wrap("mind.report", platform().report(kind, **(args or {})))


def doctor():
    return _wrap("doctor", platform().doctor())


def write(action, payload, ticket):
    if not ticket:
        raise PermissionError("a MIND write without a WHITEBOXX execution ticket is refused")
    name, required, optional = WRITE_SIGNATURES[action]
    extra = set(payload) - set(required) - set(optional)
    missing = set(required) - set(payload)
    if extra or missing:
        raise ValueError("payload does not match %s: missing %s, undeclared %s" % (action, sorted(missing), sorted(extra)))
    out = getattr(platform(), name)(**payload)
    wrapped = _wrap(action, out)
    wrapped["ticket"] = ticket
    return wrapped


H.serve({"hello": hello, "ask": ask, "report": report, "doctor": doctor, "write": write})
