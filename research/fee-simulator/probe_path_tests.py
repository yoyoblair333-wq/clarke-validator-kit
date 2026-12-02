"""Shows two silent gaps in tests/round_labeling/test_all_paths_comprehensive.py.
Run from the simulator repo root:  python probe_path_tests.py
"""
import sys
sys.path.insert(0, '.')
import tests.round_labeling.test_all_paths_comprehensive as T

g = T.PathGenerator()
real = sum(1 for _ in T.generate_all_paths(T.TRANSACTION_GRAPH, g.constraints))
print("hardcoded get_total_path_count():", g.get_total_path_count())
print("actual paths for the default constraints:", real)
print("paths actually checked by test_last_500:",
      len(g.generate_paths_batch(g.get_total_path_count() - 500, 500)))
for r in (7, 8, 9, 10):
    p = next(g.generate_paths_by_rounds(r, r))
    print(f"generate_paths_by_rounds({r},{r}) -> path with {len(p) - 2} rounds")
