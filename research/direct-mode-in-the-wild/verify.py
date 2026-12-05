#!/usr/bin/env python3
"""Independent check of every number in data/results.json (and so in RESULTS.md and README.md).

Standard library only. Re-derives each figure from the committed data files with code written apart from
scripts/analyze.py, compares it with data/results.json, checks the pre-registration and frozen-file hashes,
the manifest, the request log, and runs the frozen unit tests. Prints one line per check and "N/N checks agree".

    python3 verify.py           # everything that needs only committed files
    python3 verify.py --full    # also re-runs both detector versions on data/raw/sources (not in the
                                # public repository) and compares with findings.csv / findings_a1.csv
"""
import collections
import csv
import hashlib
import io
import json
import math
import os
import random
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(ROOT, "data")
RULES = ["R01", "R02", "R03", "R04", "R05", "R06", "R07", "R08", "R09", "R10",
         "R12", "R13", "R14", "R16", "R18", "R19", "R20", "R21"]
checks = []


def check(name, ok, detail=""):
    checks.append((name, bool(ok)))
    print(f"[{'ok' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def rows(name):
    with open(os.path.join(D, name), newline="") as f:
        return list(csv.DictReader(f))


def wil(k, n):
    if not n:
        return [None, None]
    z = 1.959963984540054
    p = k / n
    a = p + z * z / (2 * n)
    b = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    d = 1 + z * z / n
    return [round(max(0.0, (a - b) / d), 6), round(min(1.0, (a + b) / d), 6)]


def close(a, b):
    if a is None or b is None:
        return a is b
    if isinstance(a, list):
        return len(a) == len(b) and all(close(x, y) for x, y in zip(a, b))
    return abs(a - b) < 1e-6


def main():
    full = "--full" in sys.argv
    R = json.load(open(os.path.join(D, "results.json")))

    # ---------------------------------------------------------------- hashes
    pre = open(os.path.join(ROOT, "PREREGISTRATION.sha256")).read().split()[0]
    check("PREREGISTRATION.md matches PREREGISTRATION.sha256", sha(os.path.join(ROOT, "PREREGISTRATION.md")) == pre)
    frozen = re.findall(r"^\s+([0-9a-f]{64})  (\S+)$", open(os.path.join(ROOT, "PREREGISTRATION.md")).read(), re.M)
    bad = [p for h, p in frozen if p != "scripts/net.py" and sha(os.path.join(ROOT, p)) != h]
    check(f"{len(frozen) - 1} frozen files unchanged since the freeze (net.py changed only by amendment A2)",
          len(frozen) >= 20 and not bad, ", ".join(bad))
    man = [l.split("  ", 1) for l in open(os.path.join(ROOT, "MANIFEST.sha256")).read().splitlines() if l.strip()]
    mbad = [p for h, p in man if not os.path.exists(os.path.join(ROOT, p)) or sha(os.path.join(ROOT, p)) != h]
    check(f"MANIFEST.sha256: {len(man)} files match", man and not mbad, ", ".join(mbad[:5]))

    # ---------------------------------------------------------------- unit tests (frozen and amended)
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    for mod in ("test_detectors", "test_detectors_a1"):
        suite = unittest.defaultTestLoader.loadTestsFromName(mod)
        res = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
        check(f"unit tests {mod}: {res.testsRun} run, all pass", res.wasSuccessful() and res.testsRun >= 4)

    # ---------------------------------------------------------------- corpus
    S = rows("sources.csv")
    parsed = {s["label"] for s in S if s["parses"] == "1"}
    N = len(parsed)
    check("corpus: 2,736 sources, 2,717 parse", len(S) == 2736 and N == 2717 == R["corpus"]["parsed"])
    hl = [l for l in open(os.path.join(D, "corpus_sha256.txt")).read().splitlines() if l.strip()]
    check("corpus_sha256.txt lists every source key", sorted(l.split()[1][:-3] for l in hl) == sorted(s["key"] for s in S))
    A = rows("addresses.csv")
    check("3,652 addresses, deployer count", len(A) == 3652 == R["corpus"]["addresses"]
          and len({a["deployer"] for a in A if a["deployer"]}) == R["corpus"]["deployers"])
    rg = collections.Counter(s["runner_group"] for s in S if s["parses"] == "1")
    check("runner groups", dict(rg) == R["corpus"]["runner_groups"], str(dict(rg)))

    # ---------------------------------------------------------------- prevalence, both versions
    flagged = {}
    for v, fn in (("v1", "findings.csv"), ("a1", "findings_a1.csv")):
        F = rows(fn)
        fl = collections.defaultdict(set)
        st = collections.Counter()
        for f in F:
            fl[f["rule"]].add(f["label"])
            st[f["rule"]] += 1
        flagged[v] = (fl, F)
        ok = all(len(fl[r]) == R[v]["rules"][r]["sources"] and st[r] == R[v]["rules"][r]["sites"]
                 and close(wil(len(fl[r]), N), R[v]["rules"][r]["ci95"]) for r in RULES + ["RX"])
        check(f"{v}: per-rule flagged sources, sites and Wilson intervals (19 rules)", ok)
        anyr = set()
        for r in RULES:
            anyr |= fl[r]
        check(f"{v}: any of 18 = {len(anyr)}/{N} = {len(anyr) / N:.4f}, CI {wil(len(anyr), N)}",
              len(anyr) == R[v]["any18"]["sources"] and close(wil(len(anyr), N), R[v]["any18"]["ci95"]))
        core = set()
        for r in RULES:
            if r not in ("R13", "R16", "R21"):
                core |= fl[r]
        check(f"{v}: without the two mock rules and R21: {len(core)}/{N}",
              len(core) == R[v]["any_excluding_R13_R16_R21"]["sources"]
              and close(wil(len(core), N), R[v]["any_excluding_R13_R16_R21"]["ci95"]))
        order = sorted(RULES, key=lambda r: (-len(fl[r]), r))
        h1 = len(anyr) / N >= 0.10
        h2 = set(order[:2]) == {"R01", "R03"}
        check(f"{v}: H1 {'supported' if h1 else 'not supported'}, H2 {'supported' if h2 else 'not supported'} "
              f"(top rules {order[:3]}; R01 rank {order.index('R01') + 1}, R03 rank {order.index('R03') + 1})",
              h1 == R[v]["H1_supported"] and h2 == R[v]["H2_supported"] and order[:5] == R[v]["ranking"])
        grp = {s["label"]: s["runner_group"] for s in S}
        okg = all(R[v]["by_runner_group"][g]["exposed"] == len({x for x in anyr if grp[x] == g}) for g in rg)
        check(f"{v}: exposure by runner group", okg)
        # address weighted + bootstrap
        addr = [a for a in A if a["source"] in parsed]
        ex = [int(a["source"] in anyr) for a in addr]
        cl = collections.defaultdict(list)
        for a, e in zip(addr, ex):
            cl[a["deployer"] or ("nodep:" + a["address"])].append(e)
        ks = sorted(cl)
        rnd = random.Random(44)
        reps = []
        for _ in range(2000):
            t = c = 0
            for _k in ks:
                g = cl[ks[rnd.randrange(len(ks))]]
                t += sum(g)
                c += len(g)
            reps.append(t / c)
        reps.sort()
        aw = R[v]["address_weighted"]
        check(f"{v}: address-weighted {sum(ex)}/{len(addr)}, deployer-cluster bootstrap CI",
              aw["exposed"] == sum(ex) and aw["addresses"] == len(addr)
              and close([round(reps[49], 6), round(reps[1949], 6)], aw["ci95_cluster_bootstrap"]))
        ds = collections.defaultdict(set)
        for a in addr:
            if a["deployer"]:
                ds[a["deployer"]].add(a["source"])
        de = sum(1 for s_ in ds.values() if s_ & anyr)
        size = collections.Counter(a["deployer"] for a in addr if a["deployer"])
        top = [d for d, _ in sorted(size.items(), key=lambda x: (-x[1], x[0]))[:10]]
        rest = {a["source"] for a in addr if a["deployer"] not in top}
        dd = R[v]["deployers"]
        check(f"{v}: deployers {de}/{len(ds)} exposed; without top 10: {len(rest & anyr)}/{len(rest)}",
              dd["with_exposed_source"] == de and dd["deployers"] == len(ds)
              and close(dd["share_excluding_top10"], round(len(rest & anyr) / len(rest), 6))
              and close(dd["top10_address_share"], round(sum(size[d] for d in top) / len(addr), 6)))

    # ---------------------------------------------------------------- second method and external check
    lex = collections.defaultdict(set)
    for s in S:
        for r in s["lex_rules"].split():
            lex[r].add(s["label"])
    for v in ("v1", "a1"):
        fl, F = flagged[v]
        good = True
        for r in ["R02", "R06", "R07", "R12", "R13", "R16", "R20", "R21"]:
            a = {f["label"] for f in F if f["rule"] == r and (r != "R06" or f["note"] in ("hash()", "import random")
                                                               or f["note"].startswith("random."))}
            b = lex[r] & parsed
            agree = (N - len(a ^ b)) / N
            e = R["second_method"][v][r]
            good &= close(agree, e["agreement"]) and sorted(a - b) == e["ast_only"] and sorted(b - a) == e["lexical_only"]
        check(f"{v}: second method agreement and disagreement lists, 8 rules", good)
    keys = [l.strip() for l in open(os.path.join(D, "corpus_keys_all.txt")) if l.strip()]
    lab = {f"S{i + 1:03d}": k for i, k in enumerate(sorted(keys))}
    mine = {s["key"]: s["label"] for s in S if s["parses"] == "1"}
    dr = {lab[r["source"]]: r for r in csv.DictReader(open(os.path.join(ROOT, "..", "determinism-replay", "data", "static_scan_by_source.csv")))}
    common = {mine[k] for k in mine if k in dr}
    by_label = {mine[k]: dr[k] for k in mine if k in dr}
    F = flagged["v1"][1]
    for col, tst in (("BUILTIN_HASH", lambda n: n == "hash()"), ("RANDOM", lambda n: n == "import random" or n.startswith("random."))):
        a = {f["label"] for f in F if f["rule"] == "R06" and tst(f["note"])}
        b = {l for l in common if int(by_label[l][col]) > 0}
        e = R["external_check"][col]
        check(f"external check vs determinism-replay {col}: {len(a)} vs {len(b)} sources, "
              f"agreement {(len(common) - len(a ^ b)) / len(common):.4f}",
              e["this_study"] == len(a) and e["determinism_replay"] == len(b) and e["common_sources"] == len(common)
              and close((len(common) - len(a ^ b)) / len(common), e["agreement"]))

    # ---------------------------------------------------------------- controls
    sh = json.load(open(os.path.join(D, "shuffle.json")))
    for v, mod in (("v1", "detectors"), ("a1", "detectors_a1")):
        fl = flagged[v][0]
        same3 = [r for r in RULES + ["RX"] if r != "R21" and set(sh["nc3"][mod].get(r, [])) == fl[r] & parsed]
        elig = [r for r in RULES if r != "R21" and len(fl[r]) >= 10]
        changed = [r for r in elig if set(sh["nc2"][mod].get(r, [])) != fl[r] & parsed]
        c = R["controls"][v]
        check(f"{v}: NC3 round trip identical for {len(same3)}/18 rules; NC2 changed {len(changed)}/{len(elig)} eligible "
              f"(unchanged: {sorted(set(elig) - set(changed))})",
              sorted(same3) == c["nc3_identical"] and changed == c["nc2_changed"])

    # ---------------------------------------------------------------- labels
    items = {r["item"]: r for r in rows("label_items.csv")}
    labels = {r["item"]: r for r in rows("labels.csv")}
    check(f"labels: {len(items)} items, every item labelled once", set(items) == set(labels)
          and all(labels[i]["rater1"] in ("TP", "FP") for i in labels))
    for v, col in (("v1", "in_v1"), ("a1", "in_a1")):
        good = True
        for r in RULES + ["RX"]:
            its = [i for i in items if items[i]["rule"] == r and items[i][col] == "1"
                   and (v == "a1" or items[i]["draw"] != "a1-topup")]
            tp = sum(labels[i]["rater1"] == "TP" for i in its)
            e = R["labels"]["precision"][v][r]
            good &= e["labelled"] == len(its) and e["tp"] == tp and close(wil(tp, len(its)), e["ci95"])
            good &= e["proposed"] == bool(its and tp / len(its) >= 0.8)
        check(f"{v}: precision per rule from hand labels (19 rules)", good)
    r2 = [i for i in labels if labels[i]["rater2"] in ("TP", "FP")]
    if r2:
        po = sum(labels[i]["rater1"] == labels[i]["rater2"] for i in r2) / len(r2)
        p1 = sum(labels[i]["rater1"] == "TP" for i in r2) / len(r2)
        p2 = sum(labels[i]["rater2"] == "TP" for i in r2) / len(r2)
        pe = p1 * p2 + (1 - p1) * (1 - p2)
        print(f"  second rater present on {len(r2)} items: Cohen's kappa = {(po - pe) / (1 - pe) if pe < 1 else float('nan'):.3f}")
    else:
        print("  second rater column empty: Cohen's kappa not computable (deviation D2)")

    # ---------------------------------------------------------------- on-chain record
    C = rows("calls_by_method.csv")
    calls = {(c["source"], c["method"]): c for c in C}
    meth = collections.defaultdict(set)
    for c in C:
        if not c["method"].startswith("<"):
            meth[c["source"]].add(c["method"])
    check("calls_by_method.csv covers 38,604 crawled records", sum(int(c["n"]) for c in C) == 38604)
    for v in ("v1", "a1"):
        F = flagged[v][1]
        good = True
        tot_e = tot_s = 0
        for r in ["R03", "R14", "R18", "R19"]:
            pairs = {(f["label"], f["func"]) for f in F if f["rule"] == r}
            fe = sum(int(calls[p]["error"]) for p in pairs if p in calls)
            fs = sum(int(calls[p]["success"]) for p in pairs if p in calls)
            ue = sum(int(calls[(s, m)]["error"]) for s in {p[0] for p in pairs} for m in meth[s] if (s, m) not in pairs)
            us = sum(int(calls[(s, m)]["success"]) for s in {p[0] for p in pairs} for m in meth[s] if (s, m) not in pairs)
            e = R["onchain"][v][r]
            good &= (e["flagged_error"], e["flagged_success"], e["unflagged_error"], e["unflagged_success"]) == (fe, fs, ue, us)
            if r in ("R14", "R19"):
                tot_e += fe
                tot_s += fs
        p3 = bool(tot_e + tot_s and tot_e / (tot_e + tot_s) >= 0.9)
        check(f"{v}: on-chain record for R03/R14/R18/R19; P3 (R14+R19 error share {tot_e}/{tot_e + tot_s}) "
              f"{'supported' if p3 else 'not supported'}", good and p3 == R["onchain"][v]["P3_R14_R19_supported"])

    # ---------------------------------------------------------------- live reads and request budget
    L = rows("live.csv")
    n_ok = sum(r["code_fetched"] == "1" and r["same_hash"] == "1" for r in L)
    check(f"live reads: {len(L)} sampled sources, {n_ok} re-fetched with the cached hash, "
          f"{sum(r['fires_frozen'] == '1' for r in L)} still fire (frozen)",
          len(L) == R["live"]["sampled"] and n_ok == R["live"]["same_hash"]
          and sum(r["fires_frozen"] == "1" for r in L) == R["live"]["fires_frozen"])
    req = [l.split("\t") for l in open(os.path.join(D, "requests.log")) if l.strip()]
    meths = {x[2].split(":")[0] for x in req}
    check(f"studionet requests: {len(req)} <= 150, read methods only ({sorted(meths)}), zero transactions",
          len(req) == R["requests"]["total"] and len(req) <= 150
          and meths <= {"gen_getContractCode", "gen_getContractSchema"})
    addr_like = [x for x in req[1:] if re.search(r"0x[0-9a-fA-F]{40}", x[2])]
    check("request log names no third-party address after the pilot", not addr_like)

    # ---------------------------------------------------------------- optional full re-run
    if full:
        import detectors
        import detectors_a1
        src_dir = os.path.join(D, "raw", "sources")
        hs = {l.split()[1]: l.split()[0] for l in hl}
        okh = all(sha(os.path.join(src_dir, f)) == h for f, h in hs.items())
        check("--full: every raw source matches corpus_sha256.txt", okh)
        for v, mod, fn in (("v1", detectors, "findings.csv"), ("a1", detectors_a1, "findings_a1.csv")):
            got = []
            for s in S:
                if s["parses"] != "1":
                    continue
                src = open(os.path.join(src_dir, s["key"] + ".py"), encoding="utf-8", errors="replace").read()
                for f in mod.scan(src)["findings"]:
                    got.append((s["label"], f["rule"], str(f["line"]), f["func"], f["note"]))
            want = [(f["label"], f["rule"], f["line"], f["func"], f["note"]) for f in rows(fn)]
            check(f"--full: {v} detectors reproduce {fn} ({len(want)} findings)", sorted(got) == sorted(want))

    n_ok = sum(ok for _, ok in checks)
    print(f"\n{n_ok}/{len(checks)} checks agree")
    return 0 if n_ok == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
