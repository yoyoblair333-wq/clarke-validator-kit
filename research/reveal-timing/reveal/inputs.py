"""Paths to the saved datasets this study reuses. No network access here."""
from __future__ import annotations

import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
RESEARCH = HERE.parent
SEED = 20261204

SRC = {
    "consensus_timing": RESEARCH / "consensus-timing" / "data" / "stats.json",
    "full_history": RESEARCH / "full-history" / "data" / "stats.json",
    "vote_independence": RESEARCH / "vote-independence" / "data" / "stats.json",
    "within_bradbury": RESEARCH / "speed-vs-dissent" / "data" / "within_bradbury.csv",
    "reliability": RESEARCH / "validator-reliability" / "data" / "bradbury.json",
    "slashes": RESEARCH / "slash-enforcement" / "data" / "slashes.csv",
    "validators_csv": RESEARCH / "quantum-exposure" / "data" / "validators.csv",
    "jury_summary": RESEARCH / "jury-fairness" / "data" / "summary.json",
    "studionet": HERE / "data" / "studionet_rounds.jsonl.gz",
}


def load_json(key):
    with open(SRC[key]) as f:
        return json.load(f)


def load_csv(key):
    with open(SRC[key]) as f:
        return list(csv.DictReader(f))


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=False)
        f.write("\n")


def write_csv(path, header, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
