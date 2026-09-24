"""DATA CLASSIFICATION AND CROSS-PROJECT PERMISSIONS (Order 02 §049-§052). Default: minimum sharing.

A request to reach data is (requester, owner, data class, purpose). It is ALLOWED only if:
  - the requester owns the data, or
  - the class is PUBLIC, or INTERNAL/PRODUCT with a contract naming exactly this requester, owner, class and purpose,
  - for protected classes (USER, CHILD, HEALTH, SECURITY_SENSITIVE, SECRET, CANON_RESTRICTED): a contract naming exactly
    this (requester, owner, class, purpose) AND, for CHILD_DATA and HEALTH_DATA, a signed Founder decision for it.
UMBRELLA itself holds portfolio METADATA; it is never the owner of, or a default reader of, any product's records.
"""
DATA_CLASSES = ("PUBLIC", "INTERNAL", "PRODUCT", "USER_DATA", "CHILD_DATA", "HEALTH_DATA", "SECURITY_SENSITIVE",
                "SECRET", "CANON_RESTRICTED")
PROTECTED = ("USER_DATA", "CHILD_DATA", "HEALTH_DATA", "SECURITY_SENSITIVE", "SECRET", "CANON_RESTRICTED")
NEEDS_FOUNDER = ("CHILD_DATA", "HEALTH_DATA")
HIGH_ASSURANCE = ("HEARTAID",)            # §049: emergency/medical claims -- stricter ceilings, no standing authority


class PolicyError(ValueError):
    pass


def access(requester, owner, data_class, purpose, contracts=(), founder_decisions=(), founder_public_key=None):
    """(decision, reason). decision is ALLOW or DENY; every DENY names its rule."""
    if data_class not in DATA_CLASSES:
        raise PolicyError("undeclared data class %r" % data_class)
    if requester == owner:
        return "ALLOW", "the owner reads its own data"
    if data_class == "PUBLIC":
        return "ALLOW", "public data"
    exact = [c for c in contracts if (c.get("requester"), c.get("owner"), c.get("dataClass"), c.get("purpose"))
             == (requester, owner, data_class, purpose)]
    if not exact:
        return "DENY", "no bridge contract names %s -> %s for %s / %r (minimum sharing)" % (requester, owner, data_class, purpose)
    if data_class in NEEDS_FOUNDER:
        from ..federation.decision import verify_decision        # SIGNED, in scope, unexpired -- not a dict that says so
        want = {"requester": requester, "owner": owner, "dataClass": data_class, "purpose": purpose}
        if not founder_public_key or not any(verify_decision(d, founder_public_key, want) == [] for d in founder_decisions):
            return "DENY", "%s additionally needs a signed Founder decision for exactly this access" % data_class
    return "ALLOW", "contract %s" % exact[0].get("id", "?")


def standing_authority_allowed(project_id):
    """§049: work on a high-assurance project always needs the Founder -- never standing build authority."""
    return project_id not in HIGH_ASSURANCE
