"""Step 5: every number in RESULTS.md, from the committed data files only. Writes data/results.json.

Inputs (all committed): data/sources.csv, findings.csv, findings_a1.csv, addresses.csv, calls_by_method.csv,
label_items.csv, labels.csv, live.csv, shuffle.json, requests.log, and the external
../determinism-replay/data/static_scan_by_source.csv with data/raw-free key list data/corpus_keys_all.txt.
"""
import collections
import csv
import json
import math
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
D = os.path.join(ROOT, "data")
RULES = ["R01", "R02", "R03", "R04", "R05", "R06", "R07", "R08", "R09", "R10",
         "R12", "R13", "R14", "R16", "R18", "R19", "R20", "R21"]
LEX = ["R02", "R06", "R07", "R12", "R13", "R16", "R20", "R21"]
VERS = {"v1": "findings.csv", "a1": "findings_a1.csv"}


def rd(name):
    return list(csv.DictReader(open(os.path.join(D, name))))


def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return [None, None]
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [round(max(0.0, c - h), 6), round(min(1.0, c + h), 6)]


def kappa(a, b, universe):
    n = len(universe)
    both = len(a & b & universe)
    only_a = len((a - b) & universe)
    only_b = len((b - a) & universe)
    neither = n - both - only_a - only_b
    po = (both + neither) / n
    pa, pb = (both + only_a) / n, (both + only_b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return round(po, 6), (round((po - pe) / (1 - pe), 6) if pe < 1 else None), only_a, only_b


def sub_r06(f):
    return f["note"] == "hash()" or f["note"] == "import random" or f["note"].startswith("random.")


def main():
    S = rd("sources.csv")
    P = sorted(s["label"] for s in S if s["parses"] == "1")
    Pset = set(P)
    N = len(P)
    A = rd("addresses.csv")
    out = {"corpus": {"sources": len(S), "parsed": N, "addresses": len(A),
                      "addresses_parsed": sum(1 for a in A if a["source"] in Pset),
                      "deployers": len({a["deployer"] for a in A if a["deployer"]}),
                      "addresses_without_deployer": sum(1 for a in A if not a["deployer"])}}
    rg = collections.Counter(s["runner_group"] for s in S if s["parses"] == "1")
    out["corpus"]["runner_groups"] = dict(sorted(rg.items()))
    group_of = {s["label"]: s["runner_group"] for s in S}

    flags, finds = {}, {}
    for v, fn in VERS.items():
        F = rd(fn)
        finds[v] = F
        by = collections.defaultdict(set)
        sites = collections.Counter()
        for f in F:
            by[f["rule"]].add(f["label"])
            sites[f["rule"]] += 1
        flags[v] = by
        anyr = set().union(*[by[r] for r in RULES])
        rules = {}
        for r in RULES + ["RX"]:
            k = len(by[r])
            rules[r] = {"sources": k, "share": round(k / N, 6), "ci95": wilson(k, N), "sites": sites[r]}
        ranking = sorted(RULES, key=lambda r: (-len(by[r]), r))
        core = set().union(*[by[r] for r in RULES if r not in ("R13", "R16", "R21")])
        out[v] = {"any18": {"sources": len(anyr), "share": round(len(anyr) / N, 6), "ci95": wilson(len(anyr), N)},
                  "any_excluding_R13_R16_R21": {"sources": len(core), "share": round(len(core) / N, 6), "ci95": wilson(len(core), N)},
                  "rules": rules, "ranking": ranking[:5],
                  "H1_supported": len(anyr) / N >= 0.10, "H1_robust": wilson(len(anyr), N)[0] >= 0.10,
                  "H2_supported": set(ranking[:2]) == {"R01", "R03"},
                  "rank_R01": ranking.index("R01") + 1, "rank_R03": ranking.index("R03") + 1}
        # without the three header/nondet rules that dominate (descriptive)
        by_group = {}
        for g in sorted(rg):
            members = {s for s in P if group_of[s] == g}
            k = len(anyr & members)
            by_group[g] = {"sources": len(members), "exposed": k, "share": round(k / len(members), 6) if members else None}
        out[v]["by_runner_group"] = by_group
        # address-weighted, with a deployer-cluster bootstrap
        addr = [a for a in A if a["source"] in Pset]
        ex = [1 if a["source"] in anyr else 0 for a in addr]
        clusters = collections.defaultdict(list)
        for a, e in zip(addr, ex):
            clusters[a["deployer"] or ("nodep:" + a["address"])].append(e)
        keys = sorted(clusters)
        rnd = random.Random(44)
        reps = []
        for _ in range(2000):
            tot = cnt = 0
            for _k in range(len(keys)):
                c = clusters[keys[rnd.randrange(len(keys))]]
                tot += sum(c)
                cnt += len(c)
            reps.append(tot / cnt)
        reps.sort()
        out[v]["address_weighted"] = {"addresses": len(addr), "exposed": sum(ex), "share": round(sum(ex) / len(addr), 6),
                                      "ci95_cluster_bootstrap": [round(reps[49], 6), round(reps[1949], 6)],
                                      "clusters": len(keys)}
        # per deployer
        dep_src = collections.defaultdict(set)
        for a in addr:
            if a["deployer"]:
                dep_src[a["deployer"]].add(a["source"])
        dep_exposed = sum(1 for d, ss in dep_src.items() if ss & anyr)
        nd = len(dep_src)
        size = collections.Counter(a["deployer"] for a in addr if a["deployer"])
        top10 = [d for d, _ in sorted(size.items(), key=lambda x: (-x[1], x[0]))[:10]]
        rest_src = {a["source"] for a in addr if a["deployer"] not in top10}
        out[v]["deployers"] = {"deployers": nd, "with_exposed_source": dep_exposed, "share": round(dep_exposed / nd, 6),
                               "ci95": wilson(dep_exposed, nd),
                               "top10_address_share": round(sum(size[d] for d in top10) / len(addr), 6),
                               "top10_sizes": [size[d] for d in top10],
                               "sources_excluding_top10": len(rest_src),
                               "share_excluding_top10": round(len(rest_src & anyr) / len(rest_src), 6),
                               "ci95_excluding_top10": wilson(len(rest_src & anyr), len(rest_src))}
        # per-rule deployer concentration: largest single deployer's share of a rule's flagged addresses
        conc = {}
        for r in RULES:
            fa = [a for a in addr if a["source"] in by[r]]
            if fa:
                c = collections.Counter(a["deployer"] for a in fa)
                conc[r] = {"addresses": len(fa), "deployers": len(c), "largest_deployer_share": round(max(c.values()) / len(fa), 6)}
        out[v]["rule_concentration"] = conc

    # second method
    lexflag = collections.defaultdict(set)
    for s in S:
        for r in s["lex_rules"].split():
            lexflag[r].add(s["label"])
    sm = {}
    for v in VERS:
        sm[v] = {}
        for r in LEX:
            ast_set = {f["label"] for f in finds[v] if f["rule"] == r and (r != "R06" or sub_r06(f))}
            po, k, oa, ob = kappa(ast_set, lexflag[r], Pset)
            sm[v][r] = {"ast": len(ast_set), "lexical": len(lexflag[r] & Pset), "agreement": po, "kappa": k,
                        "ast_only": sorted(ast_set - lexflag[r]), "lexical_only": sorted((lexflag[r] - ast_set) & Pset)}
    out["second_method"] = sm

    # external cross-check against determinism-replay's scanner
    ext = {}
    keys_all = [l.strip() for l in open(os.path.join(D, "corpus_keys_all.txt")) if l.strip()]
    dr_label = {f"S{i + 1:03d}": k for i, k in enumerate(sorted(keys_all))}
    key_of = {s["label"]: s["key"] for s in S}
    my_by_key = {key_of[l]: l for l in P}
    dr = list(csv.DictReader(open(os.path.join(ROOT, "..", "determinism-replay", "data", "static_scan_by_source.csv"))))
    dr_rows = {dr_label[r["source"]]: r for r in dr if r["source"] in dr_label}
    common = [k for k in my_by_key if k in dr_rows]
    for col, test in (("BUILTIN_HASH", lambda f: f["note"] == "hash()"),
                      ("RANDOM", lambda f: f["note"] == "import random" or f["note"].startswith("random."))):
        mine = {f["label"] for f in finds["v1"] if f["rule"] == "R06" and test(f)}
        theirs = {my_by_key[k] for k in common if int(dr_rows[k][col]) > 0}
        po, k, oa, ob = kappa(mine, theirs, {my_by_key[k] for k in common})
        ext[col] = {"common_sources": len(common), "this_study": len(mine), "determinism_replay": len(theirs),
                    "agreement": po, "kappa": k, "this_only": sorted(mine - theirs), "theirs_only": sorted(theirs - mine)}
    out["external_check"] = ext

    # controls NC2 / NC3
    sh = json.load(open(os.path.join(D, "shuffle.json")))
    nc = {"methods_pooled": sh["n_methods"]}
    for v, mod in (("v1", "detectors"), ("a1", "detectors_a1")):
        nc3_ok, nc2 = [], {}
        for r in RULES + ["RX"]:
            orig = flags[v][r] & Pset
            n3 = set(sh["nc3"][mod].get(r, []))
            n2 = set(sh["nc2"][mod].get(r, []))
            if r != "R21":
                nc3_ok.append(r) if n3 == orig else None
            nc2[r] = {"original": len(orig), "shuffled": len(n2), "changed": n2 != orig,
                      "jaccard": round(len(orig & n2) / len(orig | n2), 6) if orig | n2 else None,
                      "roundtrip_identical": n3 == orig}
        elig = [r for r in RULES if r != "R21" and len(flags[v][r]) >= 10]
        nc[v] = {"rules": nc2, "nc3_identical": sorted(nc3_ok), "nc3_all_identical": len(nc3_ok) == len(RULES),  # 17 rules without R21, plus RX
                 "nc2_eligible": elig, "nc2_changed": [r for r in elig if nc2[r]["changed"]],
                 "nc2_unchanged": [r for r in elig if not nc2[r]["changed"]]}
    out["controls"] = nc

    # hand labels
    items = {r["item"]: r for r in rd("label_items.csv")}
    lab = {r["item"]: r for r in rd("labels.csv")}
    prec = {}
    for v, col in (("v1", "in_v1"), ("a1", "in_a1")):
        prec[v] = {}
        for r in RULES + ["RX"]:
            # the frozen version is scored only on items drawn under the pre-registration (not the A3 top-up)
            its = [i for i, x in items.items() if x["rule"] == r and x[col] == "1" and (v == "a1" or x["draw"] != "a1-topup")]
            tp = sum(1 for i in its if lab[i]["rater1"] == "TP")
            n = len(its)
            p = tp / n if n else None
            prec[v][r] = {"labelled": n, "tp": tp, "precision": round(p, 6) if n else None, "ci95": wilson(tp, n),
                          "proposed": bool(n and p >= 0.80),
                          "adjusted_share": round(p * len(flags[v][r]) / N, 6) if n else None}
    r2 = [i for i in lab if lab[i]["rater2"] in ("TP", "FP")]
    out["labels"] = {"items": len(items), "sample_sources": 150,
                     "draws": dict(collections.Counter(x["draw"] for x in items.values())),
                     "fp_items": sum(1 for x in lab.values() if x["rater1"] == "FP"),
                     "rater2_items": len(r2), "precision": prec}

    # on-chain record
    C = rd("calls_by_method.csv")
    calls = {(c["source"], c["method"]): c for c in C}
    called_methods = collections.defaultdict(set)
    for c in C:
        if not c["method"].startswith("<"):
            called_methods[c["source"]].add(c["method"])
    oc = {}
    for v in VERS:
        oc[v] = {}
        for r in ["R03", "R14", "R18", "R19"]:
            pairs = {(f["label"], f["func"]) for f in finds[v] if f["rule"] == r}
            fl = [calls[p] for p in pairs if p in calls]
            srcs = {p[0] for p in pairs}
            un = [calls[(s, m)] for s in srcs for m in called_methods[s] if (s, m) not in pairs]
            n_f = sum(int(c["n"]) for c in fl)
            e_f = sum(int(c["error"]) for c in fl)
            s_f = sum(int(c["success"]) for c in fl)
            n_u = sum(int(c["n"]) for c in un)
            e_u = sum(int(c["error"]) for c in un)
            s_u = sum(int(c["success"]) for c in un)
            oc[v][r] = {"flagged_pairs": len(pairs), "flagged_pairs_called": len(fl), "flagged_calls": n_f,
                        "flagged_error": e_f, "flagged_success": s_f,
                        "flagged_error_share": round(e_f / (e_f + s_f), 6) if e_f + s_f else None,
                        "flagged_ci95": wilson(e_f, e_f + s_f),
                        "unflagged_calls": n_u, "unflagged_error": e_u, "unflagged_success": s_u,
                        "unflagged_error_share": round(e_u / (e_u + s_u), 6) if e_u + s_u else None}
        p14 = oc[v]["R14"]
        p19 = oc[v]["R19"]
        e, s_ = p14["flagged_error"] + p19["flagged_error"], p14["flagged_success"] + p19["flagged_success"]
        oc[v]["P3_R14_R19_pooled_error_share"] = round(e / (e + s_), 6) if e + s_ else None
        oc[v]["P3_R14_R19_supported"] = bool(e + s_ and e / (e + s_) >= 0.90)
        r3 = oc[v]["R03"]
        oc[v]["P3_R03_supported"] = bool(r3["flagged_error_share"] is not None and r3["unflagged_error_share"] is not None
                                         and r3["flagged_error_share"] > r3["unflagged_error_share"])
    # R21 sources on chain: did their deployments and calls run?
    r21 = flags["v1"]["R21"]
    dep = [calls[(s, "<deploy>")] for s in r21 if (s, "<deploy>") in calls]
    cl = [c for c in C if c["source"] in r21 and not c["method"].startswith("<")]
    oc["R21_sources"] = {"sources": len(r21), "deploy_records": sum(int(c["n"]) for c in dep),
                         "deploy_success": sum(int(c["success"]) for c in dep),
                         "call_records": sum(int(c["n"]) for c in cl), "call_success": sum(int(c["success"]) for c in cl)}
    out["onchain"] = oc

    # live reads
    L = rd("live.csv")
    live = {"sampled": len(L), "code_fetched": sum(1 for r in L if r["code_fetched"] == "1"),
            "same_hash": sum(1 for r in L if r["same_hash"] == "1"),
            "fires_frozen": sum(1 for r in L if r["fires_frozen"] == "1"),
            "fires_a1": sum(1 for r in L if r["fires_a1"] == "1"),
            "rules": sorted({r["rule"] for r in L})}
    sch = {}
    for r in L:
        if not r["schema"]:
            continue
        d = sch.setdefault(r["rule"], {"reads": 0, "errors": 0, "methods": 0, "absent": 0, "readonly_true": 0,
                                       "payable_true": 0, "payable_not_true": 0})
        d["reads"] += 1
        if r["schema"].startswith("error"):
            d["errors"] += 1
            continue
        for part in r["schema"].split("; "):
            d["methods"] += 1
            if part.endswith(":absent"):
                d["absent"] += 1
                continue
            if "readonly=True" in part:
                d["readonly_true"] += 1
            if "payable=True" in part:
                d["payable_true"] += 1
            else:
                d["payable_not_true"] += 1
    live["schema"] = sch
    p4 = {"code": live["code_fetched"] == live["sampled"] and live["same_hash"] == live["sampled"] and live["fires_frozen"] == live["sampled"]}
    if "R08" in sch:
        p4["R08_absent"] = sch["R08"]["absent"] == sch["R08"]["methods"] and sch["R08"]["methods"] > 0
    if "R10" in sch:
        p4["R10_readonly"] = sch["R10"]["readonly_true"] == sch["R10"]["methods"] and sch["R10"]["methods"] > 0
    if "R09" in sch:
        p4["R09_not_payable"] = sch["R09"]["payable_not_true"] == sch["R09"]["methods"] - sch["R09"]["absent"] and sch["R09"]["methods"] > 0
    live["P4"] = p4
    out["live"] = live
    req = [l.split("\t") for l in open(os.path.join(D, "requests.log")) if l.strip()]
    out["requests"] = {"total": len(req), "budget": 150, "by_method": dict(collections.Counter(r[2].split(":")[0] for r in req)),
                       "http_status": dict(collections.Counter(r[3] for r in req)), "transactions": 0,
                       "first": req[0][0], "last": req[-1][0]}
    json.dump(out, open(os.path.join(D, "results.json"), "w"), indent=1, sort_keys=True)
    print(json.dumps({k: out[k] for k in ("corpus",)}, indent=0))
    for v in VERS:
        print(v, out[v]["any18"], out[v]["ranking"], "H1", out[v]["H1_supported"], "H2", out[v]["H2_supported"])


if __name__ == "__main__":
    main()
