#!/usr/bin/env python3
"""Copy the measured inputs this study uses into data/inputs/, with the SHA-256 of each source.

Inputs (all from other folders of this repository, nothing fetched):
  1. appeal-window/data/stats.json -- Bradbury filing delays (decision block to appeal block, seconds).
  2. gas-simulator-scenarios/data/raw/*.json -- studionet records; the two that carry
     timestamp_appeal give a decision-to-appeal latency, and every record gives the window
     (appealDeadline - timestamp_awaiting_finalization) for transactions that were not appealed.
  3. appeal-games-real-bonds/results/primary.json -- per-rung slot-holder willingness `a`
     (share of drawn appellant types that appeal when they hold the slot), k = 5 cells.

Usage: python3 scripts/extract_inputs.py
"""
import glob, hashlib, json, os, shutil

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.dirname(HERE)
OUT = os.path.join(HERE, "data", "inputs")


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def rel(p):
    return os.path.relpath(p, RES)


def main():
    os.makedirs(OUT, exist_ok=True)
    sources = {}

    # 1. Bradbury filing delays (copied byte for byte)
    src = os.path.join(RES, "appeal-window", "data", "stats.json")
    shutil.copyfile(src, os.path.join(OUT, "appeal_window_stats.json"))
    sources["appeal_window_stats.json"] = {"source": rel(src), "sha256": sha(src)}

    # 2. studionet latencies and windows
    lat, windows, raw_hashes = [], [], {}
    for p in sorted(glob.glob(os.path.join(RES, "gas-simulator-scenarios", "data", "raw", "*.json"))):
        d = json.load(open(p))
        raw_hashes[rel(p)] = sha(p)
        ta = d.get("timestamp_awaiting_finalization")
        tp = d.get("timestamp_appeal")
        dl = ((d.get("consensus_history") or {}).get("latestDecision") or {}).get("appealDeadline")
        name = os.path.basename(p)[:-5]
        if ta and tp:
            lat.append({"record": name, "decision_ts": ta, "appeal_ts": tp, "latency_s": tp - ta})
        elif ta and dl:
            windows.append({"record": name, "window_s": dl - ta})
    json.dump({"note": "studionet (chain 61999) records from gas-simulator-scenarios/data/raw. latency_s = "
                       "timestamp_appeal - timestamp_awaiting_finalization for the records that carry both; "
                       "window_s = latestDecision.appealDeadline - timestamp_awaiting_finalization for records "
                       "with no appeal.",
               "latencies": lat, "windows": windows},
              open(os.path.join(OUT, "studionet_timing.json"), "w"), indent=1)
    sources["studionet_timing.json"] = {"derived_from": raw_hashes}

    # 3. willingness a per rung at k = 5
    src = os.path.join(RES, "appeal-games-real-bonds", "results", "primary.json")
    prim = json.load(open(src))
    rows = []
    for c in prim["cells"]:
        if c["k"] == 5:
            rows.append({"bond_W": c["B"], "a": c["slots"]["a"], "missed_full_fallback": c["slots"]["missed"],
                         "missed_F0": c["slots_F"]["0"], "race_missed": c["race"]["missed"],
                         "race_redundant": c["race"]["redundant"]})
    json.dump({"note": "k = 5 cells of appeal-games-real-bonds/results/primary.json. a = share of drawn types "
                       "that appeal when they hold the slot (myopic slots arm); missed_full_fallback = (1-a)^5.",
               "rows": rows}, open(os.path.join(OUT, "willingness_k5.json"), "w"), indent=1)
    sources["willingness_k5.json"] = {"source": rel(src), "sha256": sha(src)}

    json.dump(sources, open(os.path.join(OUT, "SOURCES.json"), "w"), indent=1, sort_keys=True)
    print("latencies", [x["latency_s"] for x in lat], "windows", sorted({w["window_s"] for w in windows}))


if __name__ == "__main__":
    main()
