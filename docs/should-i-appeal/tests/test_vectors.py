"""S1: the Python calculator against the 75 pre-registered vectors."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..")]
import calc  # noqa: E402
import vectorcheck  # noqa: E402


class TestVectors(unittest.TestCase):
    def test_all_vectors(self):
        res = vectorcheck.check_all(lambda L: [calc.run(f, i) for f, i in L])
        self.assertEqual(len(res), 75)
        bad = [r for r in res if r[2]]
        self.assertEqual(bad, [], bad)


if __name__ == "__main__":
    unittest.main()
