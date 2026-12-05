"""Byte-copy the inputs from sibling kit studies into data/inputs/ and record SHA-256 + origin in SOURCES.json.

Read-only for the sibling studies. Re-running it is safe: if a source changed, its new hash shows up here."""
import hashlib
import json
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.dirname(ROOT)
INP = os.path.join(ROOT, "data", "inputs")

FILES = {
    "daf_rounds.csv": "difficulty-aware-finality/data/rounds.csv",          # 365 gold-labelled rounds (DAF)
    "daf_summary.json": "difficulty-aware-finality/data/summary.json",      # DAF headline numbers we compare against
    "jvs_items.jsonl": "jury-vs-single/data/items.jsonl",                   # the 88 LegalBench items (question, text, gold)
    "jvs_contract.py": "jury-vs-single/contracts/jury_judge.py",            # the default-no prompt, verbatim
    "pmr_results.csv": "prediction-market-resolution/data/results.csv",     # fetch outcomes for the pmr UNKNOWN caveat
    "pps_items.csv": "peer-prediction-scoring/data/items.csv",              # gold labels per round (pmr caveat)
}


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def main():
    os.makedirs(INP, exist_ok=True)
    src = {}
    for dst, rel in FILES.items():
        shutil.copyfile(os.path.join(KIT, rel), os.path.join(INP, dst))
        src[dst] = {"from": "research/" + rel, "sha256": sha(os.path.join(INP, dst))}
    json.dump(dict(sorted(src.items())), open(os.path.join(INP, "SOURCES.json"), "w"), indent=1)
    print(len(src), "inputs copied")


if __name__ == "__main__":
    main()
