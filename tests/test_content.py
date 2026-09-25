"""CONTENT, RIGHTS AND PROVENANCE (Order 02 §088-§091): AI creation is not approval; nothing is published without
cleared rights, a human approval and a receipt; brands do not borrow each other's content; nothing becomes canon."""
import json
import os
import unittest

import harness  # noqa: F401
from umbrella.portfolio import content as C

AI = {"kind": "AI", "tool": "Claude Opus 5.5 (builder)", "date": "2026-09-24"}
RECEIPT = {"connector": "Artifact tool", "response": "Published at https://claude.ai/artifact/x", "verifiedBy": "read back"}


def item(project="LION_BEAT"):
    return C.new_item("C-T", project=project, title="t", kind="copy", source_idea="idea", generator=AI)


class Content(unittest.TestCase):
    def test_ct01_ai_creation_is_not_approval_and_nothing_skips(self):
        with self.assertRaises(C.ContentRefused):
            C.new_item("C-X", project="P", title="t", kind="k", source_idea="i", generator={"kind": "AI"})   # no provenance
        i = item()
        self.assertTrue(i["aiGenerated"])
        with self.assertRaises(C.ContentRefused):
            C.publish(i, "LION_BEAT", RECEIPT)                                   # a draft is not published
        with self.assertRaises(C.ContentRefused):
            C.clear_rights(i, "")                                               # rights need evidence
        C.clear_rights(i, "own work")
        for bad in ({"kind": "AI_APPROVAL", "ref": "model said yes"}, {"kind": "FOUNDER_RULING"}, None):
            trial = C.clear_rights(item(), "own work")                          # each attempt on its own item
            with self.subTest(bad=bad), self.assertRaises(C.ContentRefused):
                C.approve(trial, bad)                                           # §091
        C.approve(i, {"kind": "FOUNDER_RULING", "ref": "R-02-002"})
        with self.assertRaises(C.ContentRefused):
            C.publish(i, "LION_BEAT", {"connector": "etsy"})                     # §084: no receipt, no publication
        self.assertEqual(C.publish(i, "LION_BEAT", RECEIPT)["rightsState"], "PUBLISHED")
        self.assertIs(i["canon"], False)                                        # publication never makes canon

    def test_ct02_brands_do_not_borrow_content(self):
        i = item("HEALTHKIDZ")
        C.clear_rights(i, "own work")
        C.approve(i, {"kind": "FOUNDER_RULING", "ref": "R-X"})
        with self.assertRaises(C.ContentRefused):
            C.publish(dict(i, history=list(i["history"])), "CYBERKIDZ", RECEIPT)    # §089
        lic = [{"from": "HEALTHKIDZ", "to": "CYBERKIDZ", "itemId": "C-T"}]
        self.assertEqual(C.publish(i, "CYBERKIDZ", RECEIPT, lic)["destination"], "CYBERKIDZ")

    def test_ct03_the_register_holds_the_real_pages_truthfully(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "docs", "portfolio", "CONTENT-REGISTER.json")) as f:
            items = {x["itemId"]: x for x in json.load(f)["items"]}
        self.assertEqual(items["CONTENT-0001"]["history"], ["DRAFT", "RIGHTS_CLEARED", "APPROVED", "PUBLISHED"])
        self.assertEqual(items["CONTENT-0001"]["approval"]["kind"], "FOUNDER_RULING")
        c2 = items["CONTENT-0002"]                                                   # approved by R-03-001, then published
        self.assertEqual(c2["history"], ["DRAFT", "RIGHTS_CLEARED", "APPROVED", "PUBLISHED"])
        self.assertEqual((c2["approval"]["kind"], c2["approval"]["ref"]), ("FOUNDER_RULING", "R-03-001"))
        self.assertIn("sha256 identical", c2["receipt"]["verifiedBy"])
        self.assertTrue(all(x["aiGenerated"] and x["generator"]["tool"] for x in items.values()))


if __name__ == "__main__":
    unittest.main()
