#!/usr/bin/env python3
"""Write the Founder-facing portfolio views from the registry: work queue, readiness, relationships, reuse and
serendipity, and the cockpit answers (§025). Every number is derived; nothing is typed in."""
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.portfolio.registry import Registry  # noqa: E402
from umbrella.portfolio import knowledge as K  # noqa: E402

OPEN_DECISIONS = [
    {"project": "UMBRELLA", "item": "may MIND answer reads while WHITEBOXX is down? (Phase 0 rule vs Phase C §012)",
     "because": "conflicting Founder rulings"},
    {"project": "UMBRELLA", "item": "send the umbrella-07 review kit to an independent reviewer (JOB-0001)",
     "because": "gated work class: distribute"},
    {"project": "UMBRELLA", "item": "create a real Founder signing key", "because": "all signed decisions so far used test keys"},
]


def main(out):
    reg = Registry(os.path.join(out, "registry"))
    with open(os.path.join(out, "CONNECTION-MATRIX.json")) as f:
        matrix = json.load(f)
    rp = os.path.join(out, "reproductions.json")
    repro = json.load(open(rp)) if os.path.exists(rp) else {}
    queue = K.work_queue(reg, OPEN_DECISIONS)
    ready = {m["projectId"]: K.readiness(m, repro) for m in reg.all()}
    views = {"WORK-QUEUE.json": queue, "READINESS.json": ready, "RELATIONSHIPS.json": K.relationships(reg),
             "SERENDIPITY.json": K.serendipity(),
             "ANSWERS.json": {q: K.ask(reg, q, matrix) for q in sorted(list(K.ANSWERS) + ["what_is_connected"])}}
    for name, obj in views.items():
        with open(os.path.join(out, name), "w") as f:
            json.dump(obj, f, indent=1, sort_keys=True)
    cockpit(out, queue, ready, views["ANSWERS.json"], views["SERENDIPITY.json"])
    counts = {g: len(v) for g, v in queue.items() if v}
    print(json.dumps({"queue": counts, "tests_ready": sorted(p for p, r in ready.items() if r["tests"] == "READY"),
                      "connected": K.connected(matrix), "relationships": len(views["RELATIONSHIPS.json"])}))


def cockpit(out, q, r, a, s):
    """§025: the Founder's questions, answered only from the derived views."""
    L = ["# PORTFOLIO COCKPIT (derived from the registry; nothing typed in)", "",
         "**What do we own?** %d registered entries." % len(r),
         "**What is verified here?** " + ", ".join(a["what_is_verified_here"]["answer"]) + ".",
         "**What is tested (own battery reproduced by intake)?** "
         + ", ".join(sorted(p for p, v in r.items() if v["tests"] == "READY")) + ".",
         "**What is connected, with proof?** " + ", ".join(a["what_is_connected"]["answer"]) + ".",
         "**What is blocked externally?** %d projects whose artefacts are not here: %s."
         % (len(a["what_is_blocked_externally"]["answer"]), ", ".join(a["what_is_blocked_externally"]["answer"])),
         "**What is waiting on you?** %d decisions:" % len(q["founder_decision"])]
    L += ["- %s: %s" % (i["project"], i["item"]) for i in q["founder_decision"]]
    L += ["", "**Work queued (nothing starts by itself):** "
          + ", ".join("%s %d" % (g, len(v)) for g, v in q.items() if v) + ".",
          "**Independently assured:** nothing. Builder testing is not independent assurance.",
          "**Opportunities the portfolio could exploit (advice, not decisions):**"]
    L += ["- %s -> %s: %s" % (o["source"].split(" (")[0], o["destination"], o["opportunity"]) for o in s]
    with open(os.path.join(out, "PORTFOLIO-REPORT.md"), "w") as f:
        f.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main(os.path.join(ROOT, "docs", "portfolio"))
