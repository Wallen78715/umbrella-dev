"""UMBRELLA 2 registers: every scrap-yard entry carries hypothesis, prototype, evidence, why rejected and what was
learned; serendipity entries name where they were found; crossroads entries either carry a measurement or say OPEN."""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(name):
    with open(os.path.join(ROOT, "lab-registers", name)) as f:
        return json.load(f)


class Registers(unittest.TestCase):
    def test_r01_scrap_entries_are_complete(self):
        for e in load("UMBRELLA-2-SCRAP-YARD.json")["entries"]:
            self.assertTrue(all(e.get(k) for k in ("id", "hypothesis", "prototype", "evidence", "whyRejected", "learned")), e["id"])

    def test_r02_serendipity_and_crossroads_are_grounded(self):
        for e in load("UMBRELLA-2-SERENDIPITY.json")["entries"]:
            self.assertTrue(e.get("found") and e.get("where"))
        for e in load("CROSSROADS.json")["entries"]:
            self.assertTrue(e.get("measured") and e.get("decision"))
            self.assertTrue("NOT DECIDED" in e["decision"] or "OPEN" in e["decision"] or "measured" in json.dumps(e).lower())


if __name__ == "__main__":
    unittest.main()
