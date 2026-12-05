#!/usr/bin/env python3
"""One command: check the raw data against MANIFEST.json, regenerate every derived number from data/, two ways,
compare them, run the tests, the linter and the leak scan.

    python3 reproduce.py               offline, no network, about 8 minutes
    python3 reproduce.py --write-manifest   (author only) rewrite MANIFEST.json after a deliberate change

Steps
  1. MANIFEST check of the raw inputs (pre-registration, stake snapshot, studionet transactions, blobs, reads).
  2. Offline simulation (Python, pqvrf) streamed into the independent JavaScript verifier (@noble/hashes):
     480,000 proofs re-verified, 10,000 + 10,000 committees recomputed, chi-square recomputed.
  3. C2 statistics (scipy, numpy controls) and C4 withholding (exact integration and real-protocol Monte Carlo).
  4. The on-chain run re-verified by JavaScript (js/verify.mjs live) and by Python (scripts/analyze.py).
  5. Headline numbers compared two ways -> data/headline_crosscheck.json.
  6. pytest (includes genvm-lint), leak scan, and MANIFEST check of every regenerated file (byte-identical).
Needs: python3 with numpy, scipy, pycryptodome, pytest (+ genlayer-test for the contract tests); node >= 18.
"""
import json, os, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
RAW_PREFIXES = ("data/prereg.json", "data/sources/", "data/live/")


def sh(args, **kw):
    print("$", " ".join(args), flush=True)
    return subprocess.run(args, cwd=ROOT, **kw).returncode


def manifest_raw_check():
    import hashlib
    m = json.load(open(os.path.join(ROOT, "MANIFEST.json")))["files"]
    bad = [p for p in m if p.startswith(RAW_PREFIXES) and (not os.path.exists(os.path.join(ROOT, p)) or
           hashlib.sha256(open(os.path.join(ROOT, p), "rb").read()).hexdigest() != m[p])]
    n = sum(1 for p in m if p.startswith(RAW_PREFIXES))
    print("raw inputs vs MANIFEST: %d files, %d differ %s" % (n, len(bad), bad[:5]))
    return 1 if bad else 0


def main():
    if not shutil.which("node"):
        sys.exit("node is required for the JavaScript cross-check")
    if not os.path.isdir(os.path.join(ROOT, "js", "node_modules", "@noble", "hashes")):
        sh(["npm", "ci", "--no-fund", "--no-audit"], cwd=os.path.join(ROOT, "js"))
    rc = 0 if "--write-manifest" in sys.argv else manifest_raw_check()
    # 2: Python simulation streamed into the JavaScript verifier
    print("$ scripts/simulate.py --stream | node js/verify.mjs offline", flush=True)
    sim = subprocess.Popen([PY, "scripts/simulate.py", "--stream"], cwd=ROOT, stdout=subprocess.PIPE)
    js = subprocess.run(["node", "--max-old-space-size=4096", "js/verify.mjs", "offline"], cwd=ROOT, stdin=sim.stdout)
    sim.stdout.close()
    rc |= sim.wait() | js.returncode
    rc |= sh([PY, "scripts/stats.py"])
    rc |= sh([PY, "scripts/withholding.py"])
    rc |= sh(["node", "js/verify.mjs", "live"])
    rc |= sh([PY, "scripts/analyze.py"])

    S = json.load(open(os.path.join(ROOT, "data", "summary.json")))
    c2 = json.load(open(os.path.join(ROOT, "data", "c2_stats.json")))
    c4 = json.load(open(os.path.join(ROOT, "data", "c4_withholding.json")))
    jso = json.load(open(os.path.join(ROOT, "data", "crosscheck_js_offline.json")))
    jsl = json.load(open(os.path.join(ROOT, "data", "crosscheck_js_live.json")))
    sim_s = json.load(open(os.path.join(ROOT, "data", "offline", "sim_summary.json")))
    A = S["python_live_replay"]
    close = lambda a, b, tol: abs(a - b) <= tol
    rows = [
        ("offline proofs verified (Python / JavaScript)", sim_s["proofs_verified"], jso["proofs_verified"], None),
        ("offline proof stream SHA-256 (Python / JavaScript)", sim_s["proof_stream_sha256"], jso["stream_sha256"], None),
        ("offline final beacon (Python / JavaScript)", sim_s["final_beacon"], jso["final_beacon"], None),
        ("offline sqrt committees matching (JavaScript vs Python file)", "10000 of 10000", jso["committees_sqrt_match"], None),
        ("offline linear committees matching (JavaScript vs Python file)", "10000 of 10000", jso["committees_linear_match"], None),
        ("primary chi-square (scipy / JavaScript)", c2["primary_first_seat"]["x2_scipy"], jso["chi2_first_seat_sqrt_vs_sqrt"]["x2"], 1e-3),
        ("primary p (scipy / by hand)", c2["primary_first_seat"]["p_scipy"], c2["primary_first_seat"]["p_by_hand_chi2_sf"], 1e-12),
        ("primary p (scipy / JavaScript)", c2["primary_first_seat"]["p_scipy"], jso["chi2_first_seat_sqrt_vs_sqrt"]["p"], 1e-6),
        ("linear control chi-square (scipy / JavaScript)", c2["power_control_linear_hash_draw"]["x2"], jso["chi2_first_seat_linear_vs_sqrt"]["x2"], 1e-2),
        ("inclusion probabilities, max |exact - 4M Monte Carlo|", 0.0, c2["exact_vs_mc_inclusion_max_abs_diff"], 1e-3),
        ("on-chain committees matching (Python / JavaScript)", A["committees_match"], jsl["committees_match"], None),
        ("on-chain beacons matching (Python / JavaScript)", A["beacons_match"], jsl["beacons_match"], None),
        ("on-chain proofs re-verified (Python / JavaScript)", A["proofs_verified"], jsl["proofs_verified"], None),
        ("tampers rejected offline (Python / JavaScript)", A["tampers_rejected_as_planned"], jsl["tampers_rejected_as_planned"], None),
        ("tampers rejected on chain / offline", S["c1_tampers_rejected_on_chain_with_planned_code"], A["tampers_rejected_as_planned"], None),
        ("onion baseline committees (Python / JavaScript)", A["onion_epochs_match"], jsl["onion_epochs_match"], None),
        ("epoch fee median wei (raw transactions / tx_table.csv)", S["c3_fees"]["epoch_reveal_48_proofs"]["median_gen"] * 1e18,
         S["c3_fees"]["csv_crosscheck_epoch_median_wei"], 1e3),
        ("onion fee median wei (raw transactions / tx_table.csv)", S["c3_fees"]["onion_keccak_epoch_48_reveals"]["median_gen"] * 1e18,
         S["c3_fees"]["csv_crosscheck_onion_median_wei"], 1e3),
        ("proof bytes (formula / measured in the blobs)", S["c3_proof_bytes_depth16"], S["c3_proof_bytes_measured_in_blob"], None),
        ("C4 smallest validator k=5 ratio (exact / real-protocol MC)", c4["exact_by_k"]["5"]["max_ratio"],
         next(r["ratio_mc"] for r in c4["monte_carlo_real_protocol"] if r["k"] == 5), 0.1),
    ]
    table = []
    for name, a, b, tol in rows:
        ok = (a == b) if tol is None else close(float(a), float(b), tol)
        rc |= 0 if ok else 1
        table.append({"number": name, "way_1": a, "way_2": b, "tolerance": tol, "agree": ok})
        print("%-66s %s" % (name, "AGREE" if ok else "DISAGREE %r %r" % (a, b)))
    json.dump({"headline": table, "all_claims_pass": S["all_claims_pass"]},
              open(os.path.join(ROOT, "data", "headline_crosscheck.json"), "w"), indent=1, default=str)
    rc |= sh([PY, "-m", "pytest"])
    rc |= sh([PY, "scripts/leak_scan.py"])
    if "--write-manifest" in sys.argv:
        rc |= sh([PY, "scripts/manifest.py"])
    else:
        rc |= sh([PY, "scripts/manifest.py", "--check"])
    print("REPRODUCE:", "ALL AGREE" if rc == 0 else "FAILED")
    return 1 if rc else 0


if __name__ == "__main__":
    sys.exit(main())
