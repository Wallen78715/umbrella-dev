"""FOUNDER NO-TECH MODE (Order 02 §064): a plain sentence becomes a BOUNDED job -- or a derived answer -- or UNKNOWN.

Only DECLARED phrasings are understood; nothing else is guessed (Umbrella is not a fourth brain). Every job names its
project, scope, authority, prohibitions, required tests and completion condition. A project whose files are not here
gets its job BLOCKED; a high-assurance project or a gated action becomes a Founder decision, never a job that runs.
"""
import re

from . import work as W
from .policy import standing_authority_allowed

HEALTH_OR_CHILD = ("HEALTHKIDZ", "CYBERKIDZ", "LION_BEAT", "LION_LAND", "HEARTAID", "MEDICAL_MERCY")
TEMPLATES = {
    "UI_REPAIR": {"work_class": "repair", "allowed": ["ui/*", "styles/*", "assets/css/*", "tests/ui/*"],
                  "forbidden": ["business logic", "data model", "user data", "canon"],
                  "tests": ["UI QA at 4 widths x 2 themes (contrast, overflow, names)", "the project's own gate stays green"],
                  "done": "UI QA passes and the project's own gate passes on a branch; a candidate exists; nothing deployed"},
    "REVIEW_PREP": {"work_class": "document", "gate": "distribute", "allowed": ["docs/review/*"],
                    "forbidden": ["product code", "tests", "candidate tags"],
                    "tests": ["blind Package A reproduces the candidate from a fresh unzip", "a tampered input is refused"],
                    "done": "Package A and Package B built and checked; sending awaits the Founder"},
}
REQUESTS = [  # (declared phrasing, kind, template or query)
    (re.compile(r"^fix (?P<project>.+?) (?:mobile|layout|mobile layout)\.?$", re.I), "JOB", "UI_REPAIR"),
    (re.compile(r"^prepare (?P<project>.+?) for review\.?$", re.I), "JOB", "REVIEW_PREP"),
    (re.compile(r"^publish (?P<project>.+?)\.?$", re.I), "DECISION", "publish"),
    (re.compile(r"^what'?s left on (?P<project>.+?)\??$", re.I), "QUERY", "left_on"),
    (re.compile(r"^what needs my decision\??$", re.I), "QUERY", "decisions"),
]


def _project(reg, name):
    key = re.sub(r"[^A-Z0-9]", "", name.upper())
    for m in reg.all():
        if key in (re.sub(r"[^A-Z0-9]", "", m["projectId"]), re.sub(r"[^A-Z0-9]", "", m["name"].upper())):
            return m
    return None


def translate(sentence, reg, queue, *, job_id, work_queue=None, base="UNKNOWN_UNTIL_INTAKE"):
    s = sentence.strip()
    for pat, kind, what in REQUESTS:
        m = pat.match(s)
        if not m:
            continue
        if kind == "QUERY" and what == "decisions":
            return {"request": s, "understoodAs": "QUERY decisions",
                    "answer": [i["item"] for i in (work_queue or {}).get("founder_decision", [])]}
        proj = _project(reg, m.group("project"))
        if proj is None:
            return {"request": s, "understoodAs": kind, "refusal": "no project called %r is in the registry" % m.group("project")}
        pid = proj["projectId"]
        if kind == "QUERY":
            return {"request": s, "understoodAs": "QUERY %s %s" % (what, pid),
                    "answer": [i["item"] for g in (work_queue or {}).values() for i in g if i["project"] == pid]}
        if kind == "DECISION" or not standing_authority_allowed(pid):
            return {"request": s, "understoodAs": "%s %s" % (kind, pid), "refusal": "REFUSED_NEEDS_FOUNDER: %s for %s needs "
                    "your signed decision; it becomes a decision item, not a job" % (what, pid)}
        t = TEMPLATES.get(what)
        if t is None:
            return {"request": s, "understoodAs": "%s %s" % (kind, pid), "refusal": "no job template for %r" % what}
        forbidden = list(t["forbidden"]) + (["health or safety claims", "child-data handling"] if pid in HEALTH_OR_CHILD else [])
        try:
            job = W.create_job(queue, job_id=job_id, project=pid, objective="%s (Founder request: %r)" % (what, s),
                               origin="FOUNDER_NO_TECH_REQUEST", work_class=t["work_class"], gate=t.get("gate"), base=base,
                               branch="job/%s" % job_id, allowed=t["allowed"], forbidden=forbidden, required_proof=t["tests"])
        except W.WorkRefused as e:                          # the engine's own refusal is an answer, never a crash
            return {"request": s, "understoodAs": "JOB %s %s" % (what, pid), "refusal": "REFUSED_BY_WORK_ENGINE: %s" % e}
        job["completionCondition"] = t["done"]
        if any(b.startswith("ARTIFACT_MISSING") for b in proj["blockers"]):
            W.block(queue, job, "artifact required: %s's files are not here" % pid)
        return {"request": s, "understoodAs": "JOB %s %s" % (what, pid), "job": job}
    return {"request": s, "understoodAs": "UNKNOWN", "refusal": "not a declared request; nothing was guessed",
            "understood": ["fix <project> mobile", "prepare <project> for review", "publish <project>",
                           "what's left on <project>?", "what needs my decision?"]}
