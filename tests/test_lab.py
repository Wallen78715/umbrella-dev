"""UMB-X LAB instruments: an instrument that measures wrongly would pass defects, so it is tested like code."""
import unittest

import harness  # noqa: F401
from umbrella.lab import ui_qa as Q


class Instruments(unittest.TestCase):
    def test_l01_wcag_contrast_is_computed_correctly(self):
        self.assertAlmostEqual(Q.contrast((0, 0, 0), (255, 255, 255)), 21.0, places=2)
        self.assertAlmostEqual(Q.contrast((255, 255, 255), (255, 255, 255)), 1.0, places=6)
        self.assertAlmostEqual(Q.contrast((118, 118, 118), (255, 255, 255)), 4.54, places=2)   # the WCAG AA edge grey
        self.assertAlmostEqual(Q.contrast((255, 255, 255), (118, 118, 118)), 4.54, places=2)   # order does not matter
        self.assertEqual(Q.blend((255, 255, 255), 0.5, (0, 0, 0)), (128, 128, 128))
        self.assertEqual(Q.parse_rgb("rgba(10, 20, 30, 0.25)"), ((10, 20, 30), 0.25))


if __name__ == "__main__":
    unittest.main()
