"""Step 4a: draw the hand-label sample (PREREGISTRATION.md section 7) and write the labelling sheet.

Items are the distinct findings (label, rule, line, func, note) of the frozen and the amended detectors.
Writes data/label_items.csv (item id, membership in each version, sample/topup) and
data/raw/label_sheet.txt (source excerpts for reading; git-ignored). Labels are entered in data/labels.csv.
Amendment A3 adds 10 amended-R14 findings (draw "a1-topup").
"""
import ast
import csv
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, "data", "raw")
RULES = ["R01", "R02", "R03", "R04", "R05", "R06", "R07", "R08", "R09", "R10",
         "R12", "R13", "R14", "R16", "R18", "R19", "R20", "R21", "RX"]
WHOLE_FN = {"R01", "R03", "R04", "R09", "R10", "R14", "R18", "R19", "RX"}


def items():
    by = {}
    for ver, fn in (("v1", "findings.csv"), ("a1", "findings_a1.csv")):
        for f in csv.DictReader(open(os.path.join(ROOT, "data", fn))):
            k = (f["label"], f["rule"], int(f["line"]), f["func"], f["note"])
            by.setdefault(k, set()).add(ver)
    return by


def main():
    S = [r for r in csv.DictReader(open(os.path.join(ROOT, "data", "sources.csv"))) if r["parses"] == "1"]
    keyof = {r["label"]: r["key"] for r in S}
    sample = set(random.Random(4401).sample(sorted(keyof), 150))
    by = items()
    chosen = []
    for rule in RULES:
        ins = sorted(k for k in by if k[1] == rule and k[0] in sample)
        if len(ins) > 30:
            ins = sorted(random.Random(4401).sample(ins, 30))
        tag = {k: "sample" for k in ins}
        if len(ins) < 10:
            rest = sorted(k for k in by if k[1] == rule and k[0] not in sample)
            top = sorted(random.Random(4401).sample(rest, min(10 - len(ins), len(rest))))
            tag.update({k: "topup" for k in top})
            ins += top
        chosen += [(k, tag[k]) for k in ins]
    # Amendment A3: the amended R14 has 1 finding in the sample; 10 more amended R14 findings are drawn
    have = {k for k, _ in chosen}
    rest = sorted(k for k in by if k[1] == "R14" and "a1" in by[k] and k not in have)
    chosen += [(k, "a1-topup") for k in sorted(random.Random(4401).sample(rest, min(10, len(rest))))]
    with open(os.path.join(ROOT, "data", "label_items.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["item", "label", "rule", "line", "func", "note", "in_v1", "in_a1", "draw"])
        for i, (k, tag) in enumerate(chosen):
            w.writerow([f"L{i + 1:03d}", *k, int("v1" in by[k]), int("a1" in by[k]), tag])
    with open(os.path.join(RAW, "label_sheet.txt"), "w") as out:
        for i, (k, tag) in enumerate(chosen):
            lab, rule, line, func, note = k
            src = open(os.path.join(RAW, "sources", keyof[lab] + ".py"), encoding="utf-8", errors="replace").read()
            L = src.splitlines()
            lo, hi = max(0, line - 6), min(len(L), line + 4)
            if rule in WHOLE_FN:
                for n in ast.walk(ast.parse(src)):
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.lineno <= line <= n.end_lineno:
                        if n.end_lineno - n.lineno < 90:
                            lo, hi = n.lineno - 1 - len(n.decorator_list), n.end_lineno
                        break
            out.write(f"\n##### L{i + 1:03d} {rule} {lab} line {line} func {func} | {note} | {tag}\n")
            for j in range(lo, hi):
                out.write(f"{j + 1:5d}{'>' if j + 1 == line else ' '} {L[j][:160]}\n")
    print("sampled sources", len(sample), "items", len(chosen))
    import collections
    print(collections.Counter((k[1], t) for k, t in chosen))


if __name__ == "__main__":
    main()
