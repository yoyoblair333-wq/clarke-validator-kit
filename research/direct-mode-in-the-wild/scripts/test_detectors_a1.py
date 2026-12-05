"""Unit tests for the amendment-1 detectors: the frozen U1-U3 plus one regression test per fixed bug."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import detectors_a1 as detectors  # noqa: E402
import test_detectors  # noqa: E402



class FireA1(test_detectors.Fire):
    """U1-U3 run against the amended detectors."""

    def setUp(self):
        self._frozen = test_detectors.detectors
        test_detectors.detectors = detectors

    def tearDown(self):
        test_detectors.detectors = self._frozen


del test_detectors.Fire


def hits(name):
    with open(os.path.join(ROOT, "fixtures", "regression", name)) as f:
        return detectors.rules_hit(f.read())


class Regression(unittest.TestCase):
    def test_b1_nested_defs_not_own_code(self):
        h = hits("B1_nested_def.py")
        for r in ("R14", "R03", "R01", "RX"):
            self.assertNotIn(r, h)

    def test_b1_frozen_version_did_fire(self):
        import detectors as frozen
        with open(os.path.join(ROOT, "fixtures", "regression", "B1_nested_def.py")) as f:
            self.assertIn("R14", frozen.rules_hit(f.read()))

    def test_b2_platform_parameter(self):
        self.assertNotIn("R20", hits("B2_platform_param.py"))

    def test_b3_multiline_header(self):
        self.assertNotIn("R21", hits("B3_multiline_header.py"))


if __name__ == "__main__":
    unittest.main()
