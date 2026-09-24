"""UMBRELLA TRUST MESH -- UMBRELLA-owned federation (Founder ruling: option (a)).

    UMBRELLA TRUST CORE   control plane: Trust Graph, Founder-gated changes, signed policy and capabilities
    UMBRELLA EDGE GATE    enforcement plane: one process per node, powered by the frozen WHITEBOXX backbone
    UMBRELLA TRUST FABRIC data plane: carries transactions Edge to Edge; the Core never sees a payload

Nothing here is WHITEBOXX CORE or WHITEBOXX EDGE: those do not exist in frozen WHITEBOXX, and no artefact may say so.
"""
from ..manifests import WHITEBOXX_MANIFEST

MESH_PROTOCOL_VERSION = "1.0.0"
POLICY_SCHEMA = "1"
POWERED_BY = "Powered by WHITEBOXX backbone %s" % WHITEBOXX_MANIFEST["candidateIdentity"]["commit"][:7]
FORBIDDEN_NAMES = ("WHITEBOXX CORE", "WHITEBOXX EDGE", "WHITEBOXX_CORE", "WHITEBOXX_EDGE")
