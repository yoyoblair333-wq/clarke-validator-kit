"""Generate the single-point mutants of Labs' EndogenousEvaluatorAttraction.tla.

Stdlib only. Usage:
    python3 gen_mutants.py PATH/TO/EndogenousEvaluatorAttraction.tla

Writes mutants/census.json (every applicable single-point mutant in the
transition system: TaskSpread .. Spec) and mutants/sample.json (the 20 graded
mutants, drawn by a stratified random sample with SEED, plus the identity
mutant). Each entry gives the 1-based line, the exact original line and the
mutated line, so any mutant can be rebuilt by hand.
"""
import hashlib
import json
import random
import re
import sys
from pathlib import Path

SEED = 47
QUOTA = {"FAIR": 2, "GUARD": 3, "BRANCH": 3, "SIGN": 4, "OBO": 4, "REL": 4}
HERE = Path(__file__).resolve().parent

REL = [
    (r"(?<![<>=\\/-])<(?![=><])", "<="),   # a < b   -> a <= b
    (r"<=", "<"),                          # a <= b  -> a < b
    (r">=", ">"),                          # a >= b  -> a > b
    (r"(?<![-=<>])>(?![=>])", ">="),          # a > b   -> a >= b
]
OBO = [
    (r"\+ 1\b", "+ 2"),
    (r"\+ 1\b", "+ 0"),
    (r"- 1\b", "- 0"),
    (r"THEN 1\b", "THEN 0"),
    (r"= 0$", "= 1"),
]
SIGN = [
    (r"(?<=\S) - (?=[A-Za-z(])", " + "),
    (r"(?<=\S) \+ (?=[A-Za-z(])", " - "),
    (r"-PreservationSpread", "PreservationSpread"),
]
BRANCH = [(r"IF (.+?) THEN", None)]
GUARD_LINES = [
    "    /\\ epoch < MaxEpochs",
    "    /\\ slot < EpochLength",
    "       /\\ preservationDeficit + correctionDeficit <= remainingSlots",
    "    /\\ slot = EpochLength",
]
FAIR_LINES = ["    /\\ WF_vars(SomeTask)", "    /\\ WF_vars(AdvanceEpoch)"]


def census(lines):
    start = next(i for i, l in enumerate(lines) if l.startswith("TaskSpread(kind) =="))
    end = next(i for i, l in enumerate(lines) if l.strip() == "/\\ WF_vars(AdvanceEpoch)")
    out = []

    def add(cat, i, new, note):
        if new != lines[i]:
            out.append({"category": cat, "line": i + 1, "original": lines[i],
                        "mutated": new, "note": note})

    for i in range(start, end + 1):
        line = lines[i]
        for cat, ops in (("REL", REL), ("OBO", OBO), ("SIGN", SIGN)):
            for pat, rep in ops:
                for m in re.finditer(pat, line):
                    add(cat, i, line[:m.start()] + rep + line[m.end():],
                        f"{m.group(0)!r} -> {rep!r} at col {m.start() + 1}")
        for m in re.finditer(BRANCH[0][0], line):
            add("BRANCH", i, line[:m.start()] + f"IF ~({m.group(1)}) THEN" + line[m.end():],
                f"negate IF condition {m.group(1)!r}")
        if line in GUARD_LINES:
            add("GUARD", i, "    /\\ TRUE" if line.startswith("    /") else "       /\\ TRUE",
                "drop conjunct " + line.strip())
        if line in FAIR_LINES:
            add("FAIR", i, "    /\\ TRUE", "drop fairness " + line.strip())
    for n, e in enumerate(out):
        e["id"] = f"C{n + 1:03d}"
    return out


def main():
    src = Path(sys.argv[1])
    text = src.read_text()
    lines = text.split("\n")
    allm = census(lines)
    rng = random.Random(SEED)
    sample = []
    for cat in sorted(QUOTA):
        pool = [m for m in allm if m["category"] == cat]
        k = min(QUOTA[cat], len(pool))
        sample.extend(rng.sample(pool, k))
    sample.sort(key=lambda m: m["id"])
    for n, m in enumerate(sample):
        m = dict(m)
        sample[n] = dict(m, graded_id=f"M{n + 1:02d}")
    ident_line = len(lines) - 1
    identity = {"graded_id": "M00", "id": "IDENTITY", "category": "IDENTITY",
                "line": ident_line + 1, "original": lines[ident_line],
                "mutated": lines[ident_line] + "   ", "note": "trailing whitespace only"}
    meta = {"source": str(src.name), "source_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "seed": SEED, "quota": QUOTA}
    (HERE / "mutants").mkdir(exist_ok=True)
    (HERE / "mutants" / "census.json").write_text(json.dumps({"meta": meta, "mutants": allm}, indent=1) + "\n")
    (HERE / "mutants" / "sample.json").write_text(
        json.dumps({"meta": meta, "identity": identity, "mutants": sample}, indent=1) + "\n")
    by = {}
    for m in allm:
        by[m["category"]] = by.get(m["category"], 0) + 1
    print("census", len(allm), by, "sample", len(sample))


if __name__ == "__main__":
    main()
