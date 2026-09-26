"""THE REAL REFERENCE TRIAD AS KERNEL PEERS (Track 2 §016-§019): the frozen systems, read-only, through the adapters
Umbrella already proved -- never modified, never simulated, and labelled so they are never mistaken for test peers.

MIND (§017)      its output travels VERBATIM; truth state ASSERTED_BY_MIND -- Umbrella never promotes MIND's words to
                 fact; a question MIND did not understand is UNKNOWN, never an answer.
WHITEBOXX (§018) its verdict travels verbatim and IS the truth state (e.g. PROVENANCE_AND_CURRENTNESS_ADJUDICATED;
                 `verified` stays False and isTrue null by WHITEBOXX's own design); the response names its SCOPE.
CAPTAIN (§019)   status only, read-only; Captain's voice is NOT connected by Captain's own truth.
"""
from .peers import reply

REAL = "REAL FROZEN SYSTEM (read-only)"
WBX_SCOPE = "SCOPE: provenance and currentness only -- WHITEBOXX never judges truth (isTrue is null)"


def _identity(system_id, role, adapter):
    return {"systemId": system_id, "role": role, "displayName": system_id, "artifact": adapter.candidate(),
            "adapter": type(adapter).__module__ + "." + type(adapter).__name__, "label": REAL}


class MindPeer:
    def __init__(self, adapter):
        self.adapter, self.calls = adapter, 0
        self.identity = _identity("MIND", "REASONER", adapter)
        self.capabilities = {"mind.ask": self._ask}

    def _ask(self, env, kernel):
        self.calls += 1
        result, digest = self.adapter.ask(env["payload"]["question"])
        if not result["output"].get("understood"):
            r = reply(env, "UNKNOWN", truth="UNKNOWN")
            r["uncertainty"] = "MIND did not understand the question"
        else:
            r = reply(env, "RESULT", result, truth="ASSERTED_BY_MIND")
        r["provenance"] = ["MIND %s (%s)" % (result["candidate"][:7], REAL)]
        r["evidenceRefs"] = ["resultDigest:" + digest]                     # metadata ABOUT MIND's words, not MIND's words
        return r


class WhiteboxPeer:
    def __init__(self, adapter):
        self.adapter, self.calls = adapter, 0
        self.identity = _identity("WHITEBOXX", "VERIFIER", adapter)
        self.capabilities = {"verify.claim": self._verify}

    def _verify(self, env, kernel):
        self.calls += 1
        verdict, _ = self.adapter.verify_claim(env["payload"]["claim"])
        r = reply(env, "RESULT", verdict, truth=str(verdict.get("verdict")))    # WHITEBOXX's own word, verbatim (D-T2-016)
        r["warnings"] = [WBX_SCOPE]
        r["provenance"] = ["WHITEBOXX %s (%s)" % (str(verdict.get("candidate"))[:7], REAL)]
        return r


class CaptainPeer:
    def __init__(self, adapter):
        self.adapter, self.calls = adapter, 0
        self.identity = _identity("CAPTAIN", "COMMUNICATOR", adapter)
        self.capabilities = {"captain.status": self._status}

    def _status(self, env, kernel):
        self.calls += 1
        r = reply(env, "RESULT", {"status": self.adapter.status(), "communication": self.adapter.communication()},
                  truth="ASSERTED_BY_CAPTAIN")
        r["provenance"] = ["CAPTAIN (%s)" % REAL]
        return r
