#!/usr/bin/env python3
"""Offline: 10,000 epochs of the hash-only draw on the Bradbury-like snapshot (48 validators, k = 5).

    python3 scripts/simulate.py                 writes data/offline/*  (about 1-2 min)
    python3 scripts/simulate.py --stream        also writes every epoch's reveal blob to stdout (binary),
                                                for the JavaScript verifier:  ... --stream | node js/verify.mjs offline

Keys: pqvrf.keys.sim_sk(i), public by design (the on-chain run uses secret keys). Every proof is verified
with the same code the contract runs (pqvrf.core.run_epoch) before its output is used. The same outputs and
beacons are also drawn with LINEAR stake weights (power control). Deterministic: re-running reproduces
every file byte for byte (the hashes are in data/offline/sim_summary.json).
"""
import hashlib, json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from pqvrf import core, snapshot  # noqa: E402
from pqvrf.keys import sim_sk  # noqa: E402

OUT = os.path.join(ROOT, "data", "offline")
EPOCHS, DEPTH, K, FIRST = 10000, 16, 5, 1
ENTROPY = b"offline-sim-v1"


def main():
    stream = "--stream" in sys.argv
    os.makedirs(OUT, exist_ok=True)
    meta, stakes, w_sqrt, w_lin = snapshot.load()
    ids = sorted(stakes)
    t0 = time.time()
    trees = {i: core.Tree(sim_sk(i), FIRST, DEPTH) for i in ids}
    roots = {i: trees[i].root for i in ids}
    firsts = {i: FIRST for i in ids}
    t_tree = time.time() - t0
    beacon = core.pq_genesis_beacon([roots[i] for i in ids], ENTROPY)
    setup = {"depth": DEPTH, "k": K, "epochs": EPOCHS, "first_epoch": FIRST, "genesis_entropy_hex": ENTROPY.hex(),
             "ids": ids, "roots": {str(i): roots[i].hex() for i in ids},
             "weights_sqrt": {str(i): str(w_sqrt[i]) for i in ids}, "weights_linear": {str(i): str(w_lin[i]) for i in ids},
             "stake_wei": {str(i): str(stakes[i]) for i in ids}, "genesis_beacon": beacon.hex(),
             "keys": "sim_sk(i) = sha256('GLPQVRF/sim/v1/sk\\0' || u16(i)), public by design"}
    json.dump(setup, open(os.path.join(OUT, "setup.json"), "w"), indent=1)
    hs, hb = hashlib.sha256(), hashlib.sha256()
    out = sys.stdout.buffer
    rows_s, rows_l = [], []
    t1 = time.time()
    for e in range(FIRST, FIRST + EPOCHS):
        items = [(i, trees[i].proof(e)) for i in ids]
        blob = core.encode_batch(items)
        hs.update(blob)
        if stream:
            out.write(blob)
        com, nxt, rev = core.run_epoch(e, beacon, core.decode_batch(blob, DEPTH), roots, firsts, w_sqrt, DEPTH, K)
        lin = core.pq_draw(rev, w_lin, beacon, K)
        rows_s.append(",".join(map(str, [e] + com)))
        rows_l.append(",".join(map(str, [e] + lin)))
        hb.update(beacon)
        beacon = nxt
    if stream:
        out.flush()
    t_run = time.time() - t1
    for name, rows in (("committees_sqrt.csv", rows_s), ("committees_linear.csv", rows_l)):
        with open(os.path.join(OUT, name), "w") as f:
            f.write("epoch,seat1,seat2,seat3,seat4,seat5\n" + "\n".join(rows) + "\n")
    summ = {"epochs": EPOCHS, "validators": len(ids), "k": K, "depth": DEPTH,
            "proofs_verified": EPOCHS * len(ids), "proof_bytes": core.pq_proof_len(DEPTH),
            "proof_stream_sha256": hs.hexdigest(), "beacon_chain_sha256": hb.hexdigest(), "final_beacon": beacon.hex(),
            "committees_sqrt_sha256": hashlib.sha256(open(os.path.join(OUT, "committees_sqrt.csv"), "rb").read()).hexdigest(),
            "committees_linear_sha256": hashlib.sha256(open(os.path.join(OUT, "committees_linear.csv"), "rb").read()).hexdigest()}
    json.dump(summ, open(os.path.join(OUT, "sim_summary.json"), "w"), indent=1)
    json.dump({"build_48_trees_s": round(t_tree, 1), "10000_epochs_verify_and_draw_s": round(t_run, 1),
               "note": "wall clock of the last run; varies, so not in MANIFEST.json"},
              open(os.path.join(OUT, "sim_timing.json"), "w"), indent=1)
    print(json.dumps(summ), file=sys.stderr)


if __name__ == "__main__":
    main()
