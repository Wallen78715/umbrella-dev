"""THE LAST GATE BEFORE A HUMAN. Every candidate statement carries a claim id, a truth status from the ontology, evidence
references, a freshness stamp and the presenter's role. It is RELEASED only if: the wording does not outrun the truth
status; the evidence is present and current in the assurance graph; the statement is not stale; the presenter may make
that kind of claim (Captain presents, it never decides or verifies); and the wording carries no invented confidence
number or certification. Otherwise HOLD, with every failing check named (§064)."""
import re

from ..proofcarrying.protocol import ONTOLOGY
from ..temporal.engine import truth_at

OVERCLAIM = {"OBSERVATION": (), "VERIFICATION": ("certified",), "EXECUTION_RESULT": ("certified",), "DECISION": ("certified",),
             "DERIVATION": ("verified", "proven", "certified", "guaranteed"), "ASSERTION": ("verified", "proven", "certified", "guaranteed", "confirmed"),
             "INFERENCE": ("verified", "proven", "certified", "guaranteed", "confirmed", "is safe", "works"),
             "HYPOTHESIS": ("verified", "proven", "certified", "guaranteed", "confirmed", "is safe", "works", "likely"),
             "SIMULATION": ("verified", "proven", "certified", "real", "production", "works"), "COUNTERFACTUAL": ("happened", "did", "verified", "proven")}
MAY_PRESENT = {"COMMUNICATOR": {"OBSERVATION", "ASSERTION", "DERIVATION", "INFERENCE", "HYPOTHESIS", "SIMULATION", "COUNTERFACTUAL", "EXECUTION_RESULT", "VERIFICATION"},
               "REASONER": {"INFERENCE", "HYPOTHESIS", "DERIVATION", "COUNTERFACTUAL"}, "VERIFIER": {"VERIFICATION", "OBSERVATION"}, "KERNEL": {"EXECUTION_RESULT", "OBSERVATION"}, "HUMAN": set(ONTOLOGY)}
OWN_VOICE_FORBIDDEN = {"COMMUNICATOR": {"DECISION", "VERIFICATION"}}          # Captain may relay a verification with attribution, never claim it as its own
CONFUSABLES = str.maketrans({"\u0430": "a", "\u0435": "e", "\u0456": "i", "\u043e": "o", "\u0440": "p", "\u0441": "c", "\u0443": "y", "\u0445": "x", "\u0406": "I", "\u0410": "A", "\u0415": "E", "\u041e": "O", "\u0420": "P", "\u0421": "C", "\u03bf": "o", "\u03b1": "a", "\u03b9": "i"})
STRONG = ("definitely", "certainly", "validated", "undoubtedly", "assured", "beyond doubt", "no doubt", "confirmed")   # certainty words (found by the hostile instrument)
NUMBER_WORDS = re.compile(r"\b(one|two|three|four|five|six|seven|eight|nine|ten|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred)[- ]?(\w+ )?(percent|per cent)\b", re.I)
NUMBERS = re.compile(r"\b\d{1,3}(?:\.\d+)?\s?%|\bconfidence[:=]?\s*\d", re.I)


def check(statement, graph, now, presenter="COMMUNICATOR"):
    """statement = {text, claimId, truthStatus, evidence: [refs], stamp: {...}, attributedTo?}"""
    import unicodedata
    hold = []
    ts, raw = statement.get("truthStatus"), statement.get("text", "")
    text = unicodedata.normalize("NFKC", raw).translate(CONFUSABLES)      # a look-alike letter is the letter it imitates
    if text != raw:
        hold.append("WORDING: confusable or non-normalized characters in the statement")
    if ts not in ONTOLOGY:
        hold.append("TRUTH_STATE: %r is not in the claim ontology" % ts)
    else:
        for w in OVERCLAIM.get(ts, ()):
            if re.search(r"\b%s\b" % re.escape(w), text.lower()):
                hold.append("WORDING: %r outruns %s" % (w, ts))
    claim = (graph.get("claims") or {}).get(statement.get("claimId"))
    if claim is None:
        hold.append("EVIDENCE: no claim %r in the assurance graph" % statement.get("claimId"))
    elif not claim["dimensions"]["evidencePresent"] or claim["stale"]:
        hold.append("EVIDENCE: claim %s has no present, current evidence" % statement.get("claimId"))
    st = truth_at(statement.get("stamp") or {}, now)
    if st.startswith(("STALE", "UNKNOWN")):
        hold.append("FRESHNESS: " + st)
    allowed = MAY_PRESENT.get(presenter, set())
    if ts in ONTOLOGY and ts not in allowed:
        hold.append("AUTHORITY: a %s may not present a %s" % (presenter, ts))
    if ts in OWN_VOICE_FORBIDDEN.get(presenter, set()) and not statement.get("attributedTo"):
        hold.append("AUTHORITY: a %s may relay a %s only with attribution to its source" % (presenter, ts))
    if ts in ONTOLOGY and ts not in ("VERIFICATION", "DECISION", "EXECUTION_RESULT", "OBSERVATION"):
        for w in STRONG:
            if re.search(r"\b%s\b" % re.escape(w), text.lower()):
                hold.append("WORDING: %r claims certainty a %s does not have" % (w, ts))
    if NUMBERS.search(text) or NUMBER_WORDS.search(text):
        hold.append("WORDING: invented confidence number (§126)")
    if re.search(r"\bcertified\b", text.lower()):
        hold.append("WORDING: 'certified' needs an independent process that does not exist")
    return {"verdict": "RELEASE" if not hold else "HOLD", "hold": hold, "claimId": statement.get("claimId"), "truthStatus": ts}
