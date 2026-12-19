"""Negative tests are classified by what they assert: a refusal-asserting test with an innocent name is negative, a
positive-only test with a refusal-sounding name is not."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab.assurance import negatives as N  # noqa: E402

SRC = """
class T:
    def test_innocent_name(self):
        self.assertEqual(r["state"], "REFUSED")
    def test_refuses_everything_by_name_only(self):
        self.assertEqual(r["state"], "RESULT")
    def test_context_manager(self):
        with self.assertRaises(ValueError):
            f()
    def test_assert_false(self):
        self.assertFalse(v["permitted"])
    def test_prefix_code(self):
        self.assertTrue(r["why"].startswith("AUTHORITY_DENIED"))
    def test_signature_code(self):
        self.assertEqual(verify(rec), (False, "UNSIGNED"))
    def test_plain(self):
        self.assertEqual(1, 1)
"""


class Negatives(unittest.TestCase):
    def test_n01_classification_follows_assertions_not_names(self):
        c = N.classify_source(SRC)
        self.assertEqual(c, {"T.test_innocent_name": True, "T.test_refuses_everything_by_name_only": False, "T.test_context_manager": True, "T.test_assert_false": True, "T.test_prefix_code": True, "T.test_signature_code": True, "T.test_plain": False})


if __name__ == "__main__":
    unittest.main()
