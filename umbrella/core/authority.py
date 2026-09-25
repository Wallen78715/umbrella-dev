"""AUTHORITY ENGINE (Track 2 §008-§009, §041, §047). Authority is EXPLICIT, EXACT and NON-TRANSITIVE.

A grant is (principal, action, target, capability, purpose). decide() allows only an exact grant. It never infers
authority from connection, possession of data, model confidence, a role's name or earlier success -- it does not
even look at such context. There is no closure over grants: A->B and B->C never yields A->C. Advising is not
executing and verifying is not authorizing; AUTHORIZE can be granted only to a human principal.
"""
ACTIONS = ("ask", "answer", "advise", "verify", "mutate", "authorize", "execute")
HUMAN_PRINCIPALS = ("FOUNDER",)
FIELDS = ("principal", "action", "target", "capability", "purpose")


class AuthorityError(ValueError):
    pass


class Authority:
    def __init__(self, grants):
        self._grants = set()
        for g in grants:
            if set(g) != set(FIELDS) or any(not isinstance(g[k], str) or not g[k] or g[k] == "*" for k in FIELDS):
                raise AuthorityError("a grant names exactly %s, no wildcard: %r" % (FIELDS, g))
            if g["action"] not in ACTIONS:
                raise AuthorityError("undeclared action %r" % g["action"])
            if g["action"] == "authorize" and g["principal"] not in HUMAN_PRINCIPALS:
                raise AuthorityError("only a human may authorize; refused grant to %r" % g["principal"])
            self._grants.add(tuple(g[k] for k in FIELDS))

    def decide(self, principal, action, target, capability, purpose, context=None):
        """(ALLOW|DENY, reason). `context` is accepted and deliberately ignored: nothing in it can grant authority."""
        if action not in ACTIONS:
            return "DENY", "UNDECLARED_ACTION: %s" % action
        if (principal, action, target, capability, purpose) in self._grants:
            return "ALLOW", "explicit grant"
        near = [g for g in self._grants if g[:4] == (principal, action, target, capability)]
        if near:
            return "DENY", "PURPOSE_NOT_GRANTED: %s may %s %s/%s only for %s" % (
                principal, action, target, capability, sorted(g[4] for g in near))
        return "DENY", "NO_EXPLICIT_GRANT: %s may not %s %s/%s for %r" % (principal, action, target, capability, purpose)
