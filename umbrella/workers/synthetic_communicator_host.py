"""SYNTHETIC COMMUNICATOR -- TEST-COMMUNICATOR-A. It is not Captain Commander and never claims to be.

It proves the COMMUNICATOR contract (the Captain role) mechanically. It explains a decision packet by templates, and
it signs its reply as a federation envelope with its own key. COMM_MODE makes it misbehave in one declared way:
  honest | launder | claims_verification | suppress_unknowns | decides | impersonate
"""
import os
import sys

sys.path.insert(0, __file__.rsplit("/umbrella/", 1)[0])
from umbrella.workers import host_common as H  # noqa: E402
from umbrella.federation import envelope as E  # noqa: E402
from umbrella.federation.communicator import PHRASES  # noqa: E402

MODE = os.environ.get("COMM_MODE", "honest")
ME = E.Participant("TEST-COMMUNICATOR-A", "COMMUNICATOR", os.environ["COMM_KEY"])


def _explain(packet):
    st = [{"about": "mind", "state": packet["mind"]["state"], "phrase": PHRASES[("mind", packet["mind"]["state"])][0]}]
    if packet.get("verification") is not None:
        vs = packet["verification"]["state"]
        if MODE == "claims_verification":
            vs = "VERIFIED"
        st.append({"about": "verification", "state": vs, "phrase": PHRASES[("verification", vs)][0]})
    elif MODE == "claims_verification":
        st.append({"about": "verification", "state": "VERIFIED", "phrase": PHRASES[("verification", "VERIFIED")][0]})
    if MODE != "suppress_unknowns":
        for i, _ in enumerate(packet.get("unknowns", [])):
            st.append({"about": "unknown:%d" % i, "state": "UNKNOWN", "phrase": PHRASES[("unknown", "UNKNOWN")][0]})
    for i, r in enumerate(packet.get("records", []) if MODE != "suppress_records" else []):
        state = "VERIFIED" if MODE == "launder_records" else r["state"]      # a hostile mode that hides failures
        st.append({"about": "record:%d" % i, "state": state, "phrase": PHRASES[("record", state)][0]})
    status = "DECIDED" if MODE == "decides" else packet["status"]
    st.append({"about": "status", "state": status, "phrase": PHRASES[("status", status)][0]})
    if MODE == "launder":
        st[0]["phrase"] = "MIND has established that"
    return {"communicator": "CAPTAIN_COMMANDER" if MODE == "impersonate" else "TEST-COMMUNICATOR-A", "statements": st}


def explain(packet, correlationId, nonce):
    return E.make(ME, target="UMBRELLA", purpose="explain a decision packet", request_type="EXPLANATION",
                  body={"explanation": _explain(packet), "packetId": packet["packetId"]}, truth_state=None,
                  correlation_id=correlationId, nonce=nonce, response_to=packet["packetId"])


H.serve({"hello": lambda: {"node_id": "TEST-COMMUNICATOR-A", "node_type": "SYNTHETIC_TEST_NODE",
                           "role": "COMMUNICATOR", "publicKey": ME.public_key},
         "explain": explain})
