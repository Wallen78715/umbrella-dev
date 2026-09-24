"""LAB X-03 -- Captain explains a decision packet, using the REAL Captain Mind world model in a THROWAWAY instance.

Truth mapping (Order 02 §029), mechanical and tested:
  claim A  "MIND produced this answer"  OBSERVED_FACT, with WHITEBOXX's provenance verdict as its ONLY evidence
  claim B  "MIND's advice"              EXTERNAL_CLAIM, never with strong evidence -- advice is not verified truth
  each of MIND's own UNKNOWN labels     UNKNOWN (never NO, never a fact)
WHITEBOXX's verdict is about PROVENANCE, so it can only ever support A. No federation state except OBSERVED maps
to OBSERVED_FACT, and no AI state maps to a FOUNDER_* type (Captain itself refuses that without a Founder statement).
"""
FEDERATION_TO_CAPTAIN = {"OBSERVED": "OBSERVED_FACT", "ADVISORY": "EXTERNAL_CLAIM", "INFERRED": "EXTERNAL_CLAIM",
                         "DERIVED": "EXTERNAL_CLAIM", "COUNTERFACTUAL": "EXTERNAL_CLAIM", "UNKNOWN": "UNKNOWN",
                         "UNAVAILABLE": "UNKNOWN"}


def specs(packet):
    """The claims Captain is asked to hold for this packet -- a pure function, no Captain involved yet."""
    m, v = packet["mind"], packet.get("verification")
    out = []
    if m["state"] not in ("UNAVAILABLE", "BLOCKED_EXTERNAL"):
        out.append({"key": "A", "subject": "answer %s" % m["resultDigest"][:16], "predicate": "produced_by",
                    "value": "MIND %s" % m["candidate"][:7], "claim_type": "OBSERVED_FACT",
                    "source_type": "UMBRELLA_CARRIER", "source_reference": "claim carried and signed by Umbrella",
                    "evidence": ({"class": "AUDIT_EVIDENCE", "reference": "WHITEBOXX verdict on claim %s" % v["claimId"],
                                  "description": "provenance and currentness only, never truth"}
                                 if v and v["state"] == "VERIFIED" else None)})
        out.append({"key": "B", "subject": packet["question"][:80] or "question", "predicate": "mind_advice",
                    "value": "answer %s" % m["resultDigest"][:16], "claim_type": FEDERATION_TO_CAPTAIN[m["state"]],
                    "source_type": "MIND", "source_reference": "MIND %s" % m["candidate"][:7], "evidence": None})
    for i, u in enumerate(packet.get("unknowns", [])):
        out.append({"key": "U%d" % i, "subject": u["path"], "predicate": "known", "value": u["label"],
                    "claim_type": "UNKNOWN", "source_type": "MIND", "source_reference": "MIND's own label",
                    "evidence": None})
    return out
