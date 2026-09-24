"""OBSERVATORY 2.0 is pinned to the registry: its counts are the registry's counts, and its visible text makes no
unsupported absolute claim (Order 02 §070-§073)."""
import os
import re
import sys
import unittest

import harness  # noqa: F401
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import render_cockpit as C  # noqa: E402


class Cockpit(unittest.TestCase):
    def test_ck01_the_page_says_what_the_registry_says(self):
        m = C.model()
        doc = C.page(m)
        num = lambda attr: int(re.search(r'%s="(\d+)"' % attr, doc).group(1))
        self.assertEqual(num("data-count-projects"), len(m["projects"]))
        self.assertEqual(num("data-count-here"), sum(p["source"]["class"] == "OBSERVED" for p in m["projects"]))
        self.assertEqual(num("data-count-blocked"),
                         sum(any(b.startswith("ARTIFACT_MISSING") for b in p["blockers"]) for p in m["projects"]))
        self.assertEqual(num("data-count-decisions"), len(m["queue"]["founder_decision"]))
        self.assertIn("None is running yet, so none can take work.", doc)          # modelled lions do not work

    def test_ck02_the_claim_law_reads_what_people_read(self):
        self.assertEqual(C.claim_law(C.page(C.model())), [])
        self.assertEqual(C.claim_law("<style>div{width:100%}</style><p>3 of 21</p>"), [])     # CSS is not a claim
        self.assertEqual(C.claim_law("<p>All systems secure</p>"), ["all systems"])         # an absolute is refused

    def test_ck03_the_committed_page_is_the_generated_page(self):
        with open(os.path.join(ROOT, "docs", "observatory", "portfolio.html")) as f:
            self.assertEqual(f.read(), C.page(C.model()))                          # regenerate, never edit


if __name__ == "__main__":
    unittest.main()
