"""Checks listed in Part 2 §S3: solved planner values and stopping pattern,
finite-population means and inequalities."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from companion import part2_hetero as H  # noqa: E402
from companion import part2_planner as PL  # noqa: E402


class Planner(unittest.TestCase):
    def test_table(self):
        t = PL.table()
        self.assertEqual([round(x, 4) for x in (t["stop5"][0], t["stop5"][2])], [5.0, 22.0094])
        self.assertEqual(round(t["stop5"][1], 5), 0.17009)
        self.assertEqual([round(t["bellman"][0], 4), round(t["bellman"][1], 5), round(t["bellman"][2], 4)], [8.7067, 0.09496, 18.2029])
        self.assertEqual([round(t["buyall"][0], 4), round(t["buyall"][1], 5), round(t["buyall"][2], 4)], [36.0, 0.10127, 46.1273])
        self.assertEqual(t["continue_set"], [2, 3])


class Hetero(unittest.TestCase):
    def test_population_mean(self):
        self.assertAlmostEqual((100 * 0.51 + 99 * H.P_HIGH) / 199, 0.70, places=14)

    def test_bounds_dominate_exact(self):
        for n in H.SIZES:
            e = H.exact_error(n)
            self.assertLessEqual(e, H.optimized_bound(n) + 1e-15)
            self.assertLessEqual(H.optimized_bound(n), H.coarse_bound(n) + 1e-15)
            self.assertLessEqual(H.exact_committee_tail(n), H.serfling(n, H.GAMMA / 2) + 1e-15)


if __name__ == "__main__":
    unittest.main()
