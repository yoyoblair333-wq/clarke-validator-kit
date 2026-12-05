"""Frozen unit tests for detectors.py (stdlib unittest; run: python3 -m unittest scripts/test_detectors.py).

U1  each rule fires on the ../direct-mode-fidelity reproducer of its mechanism (R09: on fixtures/positive/R09.py,
    because the R09 reproducer's divergence is in the test call's value, not in the code; the detector must
    stay silent on that reproducer)
U2  each rule stays silent on its fixed twin in fixtures/twins/
U3  the 10 negative-control contracts of ../direct-mode-fidelity (CTL01-CTL10) give 0 findings of any rule
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import detectors  # noqa: E402

DMF = os.path.join(ROOT, "..", "direct-mode-fidelity")
REPRO = os.path.join(DMF, "reproducers", "contracts", "v02")
CTL = os.path.join(DMF, "contracts", "v02")


def hits(path):
    with open(path) as f:
        return detectors.rules_hit(f.read())


class Fire(unittest.TestCase):
    def test_fires_on_reproducer(self):
        for r in detectors.RULES:
            with self.subTest(rule=r):
                path = os.path.join(ROOT, "fixtures", "positive", "R09.py") if r == "R09" else os.path.join(REPRO, r + ".py")
                self.assertIn(r, hits(path))

    def test_r09_silent_on_its_reproducer(self):
        self.assertNotIn("R09", hits(os.path.join(REPRO, "R09.py")))

    def test_silent_on_twin(self):
        for r in detectors.RULES:
            with self.subTest(rule=r):
                self.assertNotIn(r, hits(os.path.join(ROOT, "fixtures", "twins", r + ".py")))

    def test_controls_clean(self):
        for i in range(1, 11):
            with self.subTest(ctl=i):
                with open(os.path.join(CTL, f"CTL{i:02d}.py")) as fh:
                    f = detectors.scan(fh.read())["findings"]
                self.assertEqual([x for x in f if x["rule"] in detectors.RULES], [])


if __name__ == "__main__":
    unittest.main()
