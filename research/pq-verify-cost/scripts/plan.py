"""The live plan: which cells, how many repetitions, in what order.

Cells
    noop                     baseline write (one counter increment)                    n = 6
    hash_sha256 / hash_shake256   20,000 hash calls on 64-byte inputs (calibration)    n = 3 each
    <payload>|r1             verify once (valid signature)                              n = 3
    <payload>|r8             verify the same input 8 times (amplifies execution time)  n = 3
    <payload>|bad            verify once, signature with one flipped byte (must be False) n = 1

11 payloads x 7 + 6 + 6 = 89 transactions, + 1 deploy = 90 (budget: 100).
Order: rep by rep, shuffled with a fixed seed within each rep, so every cell is spread over the
whole run (drift shows up as noise, not as a cell effect).
"""
import json
import os
import random

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAYLOADS = os.path.join(ROOT, "data", "payloads.json")
SEED = 20261204
HASH_N = 20000
REPS_HEAVY = 8
BUDGET = 100


def payload_ids():
    return [p["id"] for p in json.load(open(PAYLOADS))["cases"]]


def cells():
    out = {"noop": {"method": "noop", "n": 6}}
    out["hash_sha256"] = {"method": "hash_loop", "kind": "sha256", "n": 3}
    out["hash_shake256"] = {"method": "hash_loop", "kind": "shake256", "n": 3}
    for pid in payload_ids():
        out[pid + "|r1"] = {"method": "verify", "payload": pid, "reps": 1, "tampered": False, "n": 3}
        out[pid + "|r8"] = {"method": "verify", "payload": pid, "reps": REPS_HEAVY, "tampered": False, "n": 3}
        out[pid + "|bad"] = {"method": "verify", "payload": pid, "reps": 1, "tampered": True, "n": 1}
    return out


def jobs():
    cs = cells()
    nmax = max(c["n"] for c in cs.values())
    rnd = random.Random(SEED)
    out = []
    for rep in range(nmax):
        batch = [{"job": f"{name}#{rep}", "cell": name, "rep": rep} for name, c in sorted(cs.items()) if rep < c["n"]]
        rnd.shuffle(batch)
        out += batch
    return out


if __name__ == "__main__":
    j = jobs()
    print(len(j), "jobs +1 deploy; budget", BUDGET)
