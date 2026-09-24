"""LAB X-03 worker: the REAL Captain Mind code from its frozen read-only checkout, in a THROWAWAY state directory
created per call and deleted afterwards. Captain's production state and frozen code are never touched."""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, __file__.rsplit("/umbrella/", 1)[0])
from umbrella.workers import host_common as H  # noqa: E402

sys.path.insert(0, os.environ["UMBRELLA_CAPTAIN_ROOT"])
from captain_mind.kernel import CaptainMind  # noqa: E402

IDENTITY = H.git_identity(os.environ["UMBRELLA_CAPTAIN_ROOT"])


def hello():
    return {"system": "CAPTAIN_MIND_LAB", **IDENTITY}


def explain_packet(claims):
    scratch = tempfile.mkdtemp(prefix="captain-lab-")
    try:
        cm = CaptainMind(scratch)
        out = {}
        for c in claims:
            eids = []
            if c["evidence"]:
                eids.append(cm.world.add_evidence(c["evidence"]["class"], c["evidence"]["reference"],
                                                  description=c["evidence"]["description"])["evidence_id"])
            cid = cm.world.add_claim(c["subject"], c["predicate"], c["value"], c["claim_type"], c["source_type"],
                                     c["source_reference"], evidence_ids=tuple(eids))["claim_id"]
            e = cm.world.explain(cid)
            out[c["key"]] = {k: e[k] for k in ("strength", "currentness", "am_i_sure", "what_would_change",
                                                "source_type")} | {"claim_type": e["claim"]["claim_type"]}
        return {"explanations": out, "unknowns": len(cm.world.unknowns()), "scratchRemoved": True,
                "captain": IDENTITY["commit"]}
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


H.serve({"hello": hello, "explain_packet": explain_packet})
