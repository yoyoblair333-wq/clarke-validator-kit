"""Step 1: run the frozen detectors and the lexical second method over the corpus.

Writes (committed, no addresses or source text; `scan_corpus.py a1` writes only data/findings_a1.csv):
  data/sources.csv     label, key, parses, runner, runner_group, lex_rules
  data/findings.csv    label, rule, line, func, note
  data/addresses.csv   address label, source label, deployer label  (A/D labels in sorted-address order)
"""
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import lexical  # noqa: E402

# argv[1] == "a1": the amendment-1 detectors, written to data/findings_a1.csv; sources.csv is not rewritten
A1 = len(sys.argv) > 1 and sys.argv[1] == "a1"
if A1:
    import detectors_a1 as detectors  # noqa: E402
else:
    import detectors  # noqa: E402

RAW = os.path.join(ROOT, "data", "raw")


def runner_group(r):
    if r is None:
        return "none"
    if r.startswith("py-genlayer:1jb45aa8"):
        return "1jb45aa8"
    tag = r.split(":", 1)[-1]
    if tag in ("latest", "test"):
        return "tag:" + tag
    return "other-pinned"


def main():
    keys = sorted(f[:-3] for f in os.listdir(os.path.join(RAW, "sources")))
    label = {k: f"S{i + 1:04d}" for i, k in enumerate(keys)}
    srows, frows = [], []
    for k in keys:
        src = open(os.path.join(RAW, "sources", k + ".py"), encoding="utf-8", errors="replace").read()
        try:
            res = detectors.scan(src)
            ok = 1
        except (SyntaxError, ValueError, RecursionError):
            res, ok = {"findings": [], "runner": detectors.runner_of(src)}, 0
        lex = sorted(lexical.lex_rules(src)) if ok else []
        srows.append([label[k], k, ok, res["runner"] or "", runner_group(res["runner"]), " ".join(lex)])
        for f in sorted(res["findings"], key=lambda x: (x["rule"], x["line"], x["func"], x["note"])):
            frows.append([label[k], f["rule"], f["line"], f["func"], f["note"]])
    if A1:
        with open(os.path.join(ROOT, "data", "findings_a1.csv"), "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["label", "rule", "line", "func", "note"])
            w.writerows(frows)
        print(f"a1: findings {len(frows)}")
        return
    with open(os.path.join(ROOT, "data", "sources.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["label", "key", "parses", "runner", "runner_group", "lex_rules"])
        w.writerows(srows)
    with open(os.path.join(ROOT, "data", "findings.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["label", "rule", "line", "func", "note"])
        w.writerows(frows)
    contracts = json.load(open(os.path.join(RAW, "contracts.json")))
    deps = sorted({c["deployer"] or "" for c in contracts.values()} - {""})
    dlab = {d: f"D{i + 1:04d}" for i, d in enumerate(deps)}
    with open(os.path.join(ROOT, "data", "addresses.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["address", "source", "deployer"])
        for i, a in enumerate(sorted(contracts)):
            c = contracts[a]
            w.writerow([f"A{i + 1:04d}", label[c["key"]], dlab.get(c["deployer"] or "", "")])
    print(f"sources {len(keys)} parsed {sum(r[2] for r in srows)} findings {len(frows)}")


if __name__ == "__main__":
    main()
