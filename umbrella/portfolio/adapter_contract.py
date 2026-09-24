"""UNIVERSAL PRODUCT ADAPTER CONTRACT 1.0.0 (§012, §031, §013).

Every product that joins declares its surfaces; this module decides whether the declaration is admissible and which
onboarding stages it can reach. It invents nothing: a field nobody knows yet is "UNKNOWN", and UNKNOWN recovery or
test instructions keep a product at REGISTERED.
"""
from ..federation.truth import MAY_EMIT
from .registry import STAGES

ADAPTER_CONTRACT = "1.0.0"
FIELDS = ("contract", "productId", "version", "capabilities", "supportedRequests", "stateOwnership",
          "writableSurfaces", "readOnlySurfaces", "prohibitedSurfaces", "authorityRequirements", "recovery", "build",
          "test", "truthStates", "externalDependencies")
AUTHORITIES = ("FOUNDER_CONFIRMATION", "PRODUCT_AUTHORITY", "WHITEBOXX_AUTHORIZATION", "SESSION", "SCOPE")


def validate_declaration(d):
    if not isinstance(d, dict) or set(d) != set(FIELDS):
        return ["declaration fields differ from contract %s" % ADAPTER_CONTRACT]
    v = []
    if d["contract"].split(".")[0] != ADAPTER_CONTRACT.split(".")[0]:
        v.append("unsupported adapter contract %s" % d["contract"])
    w, r, p = set(d["writableSurfaces"]), set(d["readOnlySurfaces"]), set(d["prohibitedSurfaces"])
    for a, b, name in ((w, p, "writable and prohibited"), (r, w, "read-only and writable"), (r, p, "read-only and prohibited")):
        if a & b:
            v.append("surfaces both %s: %s" % (name, sorted(a & b)))
    for surface in w:
        req = d["authorityRequirements"].get(surface, [])
        if not req or not set(req) <= set(AUTHORITIES):
            v.append("writable surface %r needs declared authority from %s" % (surface, AUTHORITIES))
    beyond = set(d["truthStates"]) - MAY_EMIT["PRODUCT"]
    if beyond:
        v.append("a product may originate only %s, not %s" % (sorted(MAY_EMIT["PRODUCT"]), sorted(beyond)))
    if d["stateOwnership"] != d["productId"]:
        v.append("a product owns its own state; declared owner %r" % d["stateOwnership"])
    if not set(d["supportedRequests"]) <= set(d["capabilities"]):
        v.append("requests beyond declared capabilities: %s" % sorted(set(d["supportedRequests"]) - set(d["capabilities"])))
    return v


def highest_stage(d):
    """The furthest onboarding stage this declaration can support -- before any Founder decision is even asked."""
    if validate_declaration(d):
        return "DISCOVERED"
    if "UNKNOWN" in (d["recovery"], d["test"]):
        return "REGISTERED"
    if not d["writableSurfaces"]:
        return "CONNECTED_READONLY"
    return STAGES[STAGES.index("WORK_ENABLED")]   # reachable only with a signed Founder decision (registry.enable_work)


SYNTHETIC_TEST_PRODUCT = {
    "contract": ADAPTER_CONTRACT, "productId": "TEST-PRODUCT-A", "version": "synthetic",
    "capabilities": ["PRODUCT_RECORD"], "supportedRequests": ["PRODUCT_RECORD"], "stateOwnership": "TEST-PRODUCT-A",
    "writableSurfaces": [], "readOnlySurfaces": ["records"], "prohibitedSurfaces": ["user_data", "credentials"],
    "authorityRequirements": {}, "recovery": "synthetic test node; regenerated per test", "build": "none",
    "test": "tests/test_journeys.py", "truthStates": ["OBSERVED", "UNKNOWN"], "externalDependencies": []}

TEMPLATE_FOR_REAL_PRODUCTS = {k: ("UNKNOWN" if isinstance(v, str) else type(v)())
                              for k, v in SYNTHETIC_TEST_PRODUCT.items()}
TEMPLATE_FOR_REAL_PRODUCTS.update(contract=ADAPTER_CONTRACT, productId="UNKNOWN", stateOwnership="UNKNOWN")
