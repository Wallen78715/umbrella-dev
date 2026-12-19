"""UMBRELLA LANGUAGE (§154): one action vocabulary; aliases normalize; nothing outside it is an action."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab import vocabulary as V  # noqa: E402
from umbrella.lab.microkernel.kernel import MISSION_TYPES  # noqa: E402


class Vocabulary(unittest.TestCase):
    def test_v01_every_mission_type_action_is_in_the_vocabulary_and_aliases_normalize(self):
        for t, spec in MISSION_TYPES.items():
            self.assertTrue(spec["actions"] <= set(V.ACTIONS), t)
        self.assertEqual(V.normalize("mutate"), "write")
        self.assertEqual(V.normalize("read"), "read")
        self.assertNotIn("mutate", V.ACTIONS)


if __name__ == "__main__":
    unittest.main()
