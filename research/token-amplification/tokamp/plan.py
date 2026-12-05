"""The pre-registered plan: cells, sizes, repetitions and order (fixed seed).

Sizes are evidence lengths in characters, chosen so that the whole clear prompt is about 1k, 8k,
32k and 100k o200k_base tokens (data/token_counts.json holds the exact counts).
"""
import random

SIZES = {"1k": 3700, "8k": 31700, "32k": 127000, "100k": 397000}
SEED = 20261205

# cell -> (method, args, reps)
CELLS = {
    "base":       ("noop", [], 3),
    "det_1k":     ("det", [SIZES["1k"], "clear"], 1),
    "det_8k":     ("det", [SIZES["8k"], "clear"], 1),
    "det_32k":    ("det", [SIZES["32k"], "clear"], 1),
    "det_100k":   ("det", [SIZES["100k"], "clear"], 1),
    "clear_1k":   ("ask", [SIZES["1k"], "clear"], 5),
    "clear_8k":   ("ask", [SIZES["8k"], "clear"], 5),
    "clear_32k":  ("ask", [SIZES["32k"], "clear"], 5),
    "clear_100k": ("ask", [SIZES["100k"], "clear"], 4),
    "amb_8k":     ("ask", [SIZES["8k"], "ambiguous"], 4),
}
# Used only if clear_100k does not decide with token bills (pre-registered cap bracket).
RESERVE = {"clear_64k": ("ask", [254000, "clear"], 2)}
TX_CAP = 40          # hard budget, including the deploy and any reserve or retry
LLM_SIZE_CELLS = ["clear_1k", "clear_8k", "clear_32k", "clear_100k"]
DET_CELLS = ["det_1k", "det_8k", "det_32k", "det_100k"]


def jobs():
    """Shuffled rep by rep, so rep 0 is one of every cell (it doubles as the pilot)."""
    rng = random.Random(SEED)
    out = []
    maxrep = max(c[2] for c in CELLS.values())
    for rep in range(maxrep):
        cells = [c for c, v in CELLS.items() if v[2] > rep]
        rng.shuffle(cells)
        for c in cells:
            out.append({"job": f"{c}|{rep}", "cell": c, "rep": rep})
    return out


def planned_tx():
    return 1 + sum(v[2] for v in CELLS.values())
