"""The benchmark design: one cell per workload level, n runs each.

A cell is (method, args, n, lane-group, what it varies). `noop` is the shared baseline every
other cell is compared with. Kept free of network imports so tests and analysis can use it.
"""
import random

KB = 1024

# cell id -> spec. "group" says which knob the cell belongs to (for tables and charts);
# "x" is the numeric level of that knob, "lane" is "main" (the four shared contracts) or "fat".
CELLS = {
    "base":          {"method": "noop", "args": [], "n": 10, "group": "baseline", "x": 0},
    # storage
    "blob_64k":      {"method": "store_blob", "args": [64 * KB], "n": 5, "group": "storage", "x": 64 * KB},
    "tm_put_10":     {"method": "tm_put", "args": [10], "n": 5, "group": "storage", "x": 10},
    "tm_put_200":    {"method": "tm_put", "args": [200], "n": 5, "group": "storage", "x": 200},
    "arr_push_200":  {"method": "arr_push", "args": [200], "n": 5, "group": "storage", "x": 200},
    # state size: the same calls on a contract pre-filled with 2,000 entries and a 256 KB blob
    "fat_noop":      {"method": "noop", "args": [], "n": 5, "group": "state", "x": 0, "lane": "fat"},
    "fat_scan":      {"method": "tm_scan", "args": [], "n": 5, "group": "state", "x": 2000, "lane": "fat"},
    # calldata
    "calldata_1k":   {"method": "echo", "args": ["@1024"], "n": 5, "group": "calldata", "x": 1 * KB},
    "calldata_16k":  {"method": "echo", "args": ["@16384"], "n": 5, "group": "calldata", "x": 16 * KB},
    "calldata_64k":  {"method": "echo", "args": ["@65536"], "n": 5, "group": "calldata", "x": 64 * KB},
    # deterministic compute
    "burn_100k":     {"method": "burn", "args": [100_000], "n": 5, "group": "compute", "x": 100_000},
    "burn_1m":       {"method": "burn", "args": [1_000_000], "n": 5, "group": "compute", "x": 1_000_000},
    # non-deterministic blocks per call (0 = base)
    "web_1":         {"method": "nd", "args": [1, "web", 0], "n": 10, "group": "nondet_k", "x": 1},
    "web_2":         {"method": "nd", "args": [2, "web", 0], "n": 10, "group": "nondet_k", "x": 2},
    "web_3":         {"method": "nd", "args": [3, "web", 0], "n": 10, "group": "nondet_k", "x": 3},
    # kind of non-determinism, one block
    "llm_1":         {"method": "nd", "args": [1, "llm", 0], "n": 10, "group": "nondet_kind", "x": 1},
    "both_1":        {"method": "nd", "args": [1, "both", 0], "n": 10, "group": "nondet_kind", "x": 1},
    # size of the agreed non-deterministic output
    "web_1_out4k":   {"method": "nd", "args": [1, "web", 4096], "n": 5, "group": "nondet_out", "x": 4096},
    # messages
    "emit_1":        {"method": "emit_self", "args": [1], "n": 3, "group": "messages", "x": 1},
    # deploy size (base deploys are the lane deployments themselves)
    "deploy_pad64k": {"method": "__deploy__", "args": [64 * KB], "n": 3, "group": "deploy", "x": 64 * KB, "lane": "fat"},
}

FAT_FILL = {"k": 2000, "n": 256 * KB}
SEED = 20261204


def expand_arg(a):
    """"@N" stands for an N-character string (kept out of the plan file and the logs)."""
    if isinstance(a, str) and a.startswith("@"):
        n = int(a[1:])
        return ("benchmark-calldata-" * (n // 19 + 1))[:n]
    return a


def jobs(cells=CELLS, seed=SEED):
    """Rep-major and shuffled within each rep, so every cell is sampled across the whole run and
    rep 0 doubles as the pilot (one transaction of every cell before any cell gets a second)."""
    rnd = random.Random(seed)
    out = []
    reps = max(c["n"] for c in cells.values())
    for rep in range(reps):
        block = [{"job": f"{cid}|{rep}", "cell": cid, "rep": rep}
                 for cid, c in cells.items() if rep < c["n"]]
        rnd.shuffle(block)
        out += block
    return out


def total_tx(cells=CELLS, main_lanes=4):
    """Transactions the plan sends: measured calls + lane deploys + fat deploy and fill."""
    return sum(c["n"] for c in cells.values()) + main_lanes + 2
