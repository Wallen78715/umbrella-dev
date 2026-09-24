"""CONTENT, RIGHTS AND PROVENANCE (Order 02 §088-§091).

Every produced item records: source idea, project (brand), generator (and, for AI, tool and date), assets, rights
state, approval and destination. Rights states move only forward along legal transitions:
  DRAFT -> RIGHTS_UNKNOWN | RIGHTS_CLEARED;  RIGHTS_UNKNOWN -> RIGHTS_CLEARED;  RIGHTS_CLEARED -> APPROVED
  APPROVED -> PUBLISHED;  any -> RETIRED
AI creation is never approval (§091): APPROVED needs a human record (a Founder ruling or a signed decision).
PUBLISHED needs RIGHTS_CLEARED, APPROVED and a connector receipt (§084). An item made for one brand is never
published to another without an explicit cross-brand licence (§089). Nothing becomes CANON by any of these steps.
"""
RIGHTS_STATES = ("DRAFT", "RIGHTS_UNKNOWN", "RIGHTS_CLEARED", "APPROVED", "PUBLISHED", "RETIRED")
NEXT = {"DRAFT": {"RIGHTS_UNKNOWN", "RIGHTS_CLEARED", "RETIRED"}, "RIGHTS_UNKNOWN": {"RIGHTS_CLEARED", "RETIRED"},
        "RIGHTS_CLEARED": {"APPROVED", "RETIRED"}, "APPROVED": {"PUBLISHED", "RETIRED"}, "PUBLISHED": {"RETIRED"},
        "RETIRED": set()}
HUMAN_APPROVALS = ("FOUNDER_RULING", "FOUNDER_DECISION")


class ContentRefused(ValueError):
    pass


def new_item(item_id, *, project, title, kind, source_idea, generator, assets=()):
    if generator.get("kind") not in ("AI", "HUMAN"):
        raise ContentRefused("a generator is AI or HUMAN")
    if generator["kind"] == "AI" and not (generator.get("tool") and generator.get("date")):
        raise ContentRefused("AI-generated content must carry its tool and date (§091)")
    return {"itemId": item_id, "project": project, "title": title, "kind": kind, "sourceIdea": source_idea,
            "generator": dict(generator), "aiGenerated": generator["kind"] == "AI", "assets": list(assets),
            "rightsState": "DRAFT", "rightsEvidence": None, "approval": None, "destination": None, "receipt": None,
            "canon": False, "history": ["DRAFT"]}


def _to(item, new):
    if new not in NEXT[item["rightsState"]]:
        raise ContentRefused("illegal rights transition %s -> %s" % (item["rightsState"], new))
    item["rightsState"] = new
    item["history"].append(new)
    return item


def clear_rights(item, evidence):
    if not evidence:
        raise ContentRefused("rights are cleared only with evidence (licence, own work, permission)")
    item["rightsEvidence"] = evidence
    return _to(item, "RIGHTS_CLEARED")


def approve(item, approval):
    """§091: AI creation is not approval -- only a human record approves."""
    if not isinstance(approval, dict) or approval.get("kind") not in HUMAN_APPROVALS or not approval.get("ref"):
        raise ContentRefused("approval needs a Founder ruling or a signed Founder decision, named by reference")
    item["approval"] = dict(approval)
    return _to(item, "APPROVED")


def publish(item, destination_project, receipt, licences=()):
    if destination_project != item["project"] and not any(
            (l.get("from"), l.get("to"), l.get("itemId")) == (item["project"], destination_project, item["itemId"])
            for l in licences):
        raise ContentRefused("%s content is not published under %s without a cross-brand licence (§089)"
                             % (item["project"], destination_project))
    if not isinstance(receipt, dict) or not receipt.get("connector") or not receipt.get("response") or not receipt.get("verifiedBy"):
        raise ContentRefused("not published without a connector receipt (§084)")
    item["destination"], item["receipt"] = destination_project, dict(receipt)
    return _to(item, "PUBLISHED")
