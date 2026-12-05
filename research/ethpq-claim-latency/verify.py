"""Independent re-derivation of every headline number in this folder, offline, standard library only.

    python3 -I verify.py           # all checks (about a minute)

It shares no code with scripts/: it re-reads data/raw/*/snapshots.jsonl.gz, data/raw/*/research_moves.tsv
and data/crosscheck/*.json, recomputes each number its own way, and compares with data/results.json.
It also checks the pre-registration hash, the manifest, the cited source excerpts and the patch test log.
Prints one line per check and a final N/N.
"""
import collections
import datetime
import gzip
import hashlib
import json
import math
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPOS = ["post-quantum-signatures", "pq-evm-blueprints", "verified-ethereum", "keccak-proving"]
CUT = datetime.datetime(2026, 12, 5, 17, 16, 20, tzinfo=datetime.timezone.utc).timestamp()
RESULTS = json.load(open(os.path.join(HERE, "data", "results.json")))
checks = []


def check(name, ok, detail=""):
    checks.append((name, bool(ok)))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))


def iso(s):
    return None if s is None else datetime.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def rank(xs, q):
    xs = sorted(xs)
    return xs[max(0, math.ceil(q * len(xs)) - 1)] if xs else None


# Frozen error classes (PREREGISTRATION.md section 6), written out again here.
CLASSES = [
    ("RATE_LIMIT", r"-32029|(?i:rate limit)"),
    ("AMBIGUOUS", r"^Ambiguous broadcast for journal stage"),
    ("AWAIT_WALLET", r"Awaiting the contributor wallet"),
    ("BASE_MOVED", r"PR changed|Canonical PR changed|Stale PR expired|rebase and sign"),
    ("VERIFIER", r"Proof verifier rejected|Isolated verifier rejected|reached its limit tracing"),
    ("CONSENSUS", r"UNDETERMINED|CANCELED|LEADER_TIMEOUT|VALIDATORS_TIMEOUT|Finalized execution failed|Finality timeout|"
                  r"Challenge blocks merge|awaits a resolved contract decision"),
    ("NETWORK", r"fetch failed|Network unavailable|GitHub (408|429|5\d\d)|Studio history HTTP|ECONNRESET|ETIMEDOUT|"
                r"(?i:timed? ?out)|aborted"),
]
CLASSES = [(n, re.compile(x)) for n, x in CLASSES]


def cls(s):
    e = s.get("error")
    if not e:
        return "REGISTRATION_REJECTED" if s.get("registrationRejection") else None
    for n, rx in CLASSES:
        if rx.search(e):
            return n
    return "OTHER"


def is_terminal(s):
    return bool(s.get("completedAt")) or s["status"] in ("invalid", "expired") or (
        s["status"] == "rejected" and bool(s.get("registrationRejection")))


# ---------- load
snaps = []
for repo in REPOS:
    with gzip.open(os.path.join(HERE, "data", "raw", repo, "snapshots.jsonl.gz"), "rt") as fh:
        for i, line in enumerate(fh):
            d = json.loads(line)
            d["_i"] = i
            snaps.append(d)
claims = collections.defaultdict(list)
for s in snaps:
    claims[(s["repo"], s["id"])].append(s)
for v in claims.values():
    v.sort(key=lambda s: (s["ct"], s["_i"]))
moves = {}
for repo in REPOS:
    with open(os.path.join(HERE, "data", "raw", repo, "research_moves.tsv")) as fh:
        moves[repo] = [int(l.split("\t")[0]) for l in list(fh)[1:] if l.strip()]

# ---------- 1. integrity
pre = open(os.path.join(HERE, "PREREGISTRATION.md"), "rb").read()
want = open(os.path.join(HERE, "PREREGISTRATION.sha256")).read().split()[0]
check("pre-registration sha256 unchanged", hashlib.sha256(pre).hexdigest() == want, want[:16])
bad = []
mf = os.path.join(HERE, "MANIFEST.sha256")
if os.path.exists(mf):
    for line in open(mf):
        h, p = line.rstrip("\n").split("  ", 1)
        fp = os.path.join(HERE, p)
        if not os.path.exists(fp) or hashlib.sha256(open(fp, "rb").read()).hexdigest() != h:
            bad.append(p)
    n_manifest = sum(1 for _ in open(mf))
else:
    bad, n_manifest = ["MANIFEST.sha256 missing"], 0
check("manifest: every listed file matches", not bad, f"{n_manifest} files" if not bad else ",".join(bad[:3]))

# ---------- 2. population
check("claims = 225, snapshots = 6430", len(claims) == RESULTS["claims"] == 225 and len(snaps) == RESULTS["snapshots"] == 6430)
per = collections.Counter(k[0] for k in claims)
check("claims per repo", dict(per) == RESULTS["claims_by_repo"], json.dumps(dict(per)))

# ---------- 3. M1 latencies (startedAt) and the second method (first evidence commit)
c2s, c2s_commit, s2i, c2t = [], [], [], []
open_n = 0
for k, v in claims.items():
    tc = iso(v[0]["commentCreatedAt"])
    tsr = iso(v[0]["startedAt"])
    c2s.append(tsr - tc)
    c2s_commit.append(v[0]["ct"] - tc)
    ti = next((s["ct"] for s in v if s["record_status"]), None)
    if ti is not None:
        s2i.append(ti - tsr)
    tt = next((s["ct"] for s in v if is_terminal(s)), None)
    if tt is None:
        open_n += 1
    else:
        c2t.append(tt - tc)
P = RESULTS["M1"]["pooled"]
ok = (abs(rank(c2s, .5) - P["comment_to_start"]["median_s"]) < 1e-6 and abs(rank(s2i, .5) - P["start_to_indexed"]["median_s"]) < 1e-6
      and rank(c2t, .5) == P["comment_to_terminal"]["median_s"] and rank(c2t, .9) == P["comment_to_terminal"]["p90_s"]
      and max(c2t) == P["comment_to_terminal"]["max_s"] and open_n == P["censored_terminal"] == 25)
check("M1 pooled: comment->terminal median 945 s, p90 2314 s, max 56813 s, 25 open", ok,
      f"median {rank(c2t,.5)/60:.1f} min, p90 {rank(c2t,.9)/60:.1f} min, max {max(c2t)/3600:.1f} h")
check("second method: comment->start from first evidence commit agrees within 60 s at the median",
      abs(rank(c2s_commit, .5) - rank(c2s, .5)) < 60, f"{rank(c2s_commit,.5):.0f} s vs {rank(c2s,.5):.0f} s")

# ---------- 4. cross-check against index.json and git -G
idx = {}
pick = collections.defaultdict(set)
for repo in REPOS:
    cc = json.load(open(os.path.join(HERE, "data", "crosscheck", repo + ".json")))
    for i, st in cc["index_now"].items():
        idx[(repo, i)] = st
    for c, ids in cc["pickaxe"].items():
        pick[c] |= {(repo, i) for i in ids}
final = {k: v[-1]["status"] for k, v in claims.items()}
check("final status of every claim equals head index.json", all(idx.get(k) == st for k, st in final.items()) and set(idx) == set(final),
      json.dumps(collections.Counter(final.values()), sort_keys=True))
mine = collections.defaultdict(set)
for k, v in claims.items():
    for s in v:
        c = cls(s)
        if c in ("RATE_LIMIT", "AMBIGUOUS", "BASE_MOVED"):
            mine[c].add(k)
        if s.get("error") and "daily snapshot storage budget" in s["error"]:
            mine["STORAGE_BUDGET"].add(k)
check("class claim sets equal git -G text search (rate limit 9, ambiguous 7, base moved 5, storage 18)",
      all(mine[c] == pick[c] for c in ("RATE_LIMIT", "AMBIGUOUS", "BASE_MOVED", "STORAGE_BUDGET"))
      and [len(mine[c]) for c in ("RATE_LIMIT", "AMBIGUOUS", "BASE_MOVED", "STORAGE_BUDGET")] == [9, 7, 5, 18])

# ---------- 5. M3 taxonomy counts
cnt = collections.Counter(cls(s) for s in snaps)
cl = collections.defaultdict(set)
for s in snaps:
    if cls(s):
        cl[cls(s)].add((s["repo"], s["id"]))
ok = all(RESULTS["M3"][c]["snapshots"] == cnt.get(c, 0) and RESULTS["M3"][c]["claims"] == len(cl.get(c, ())) for c in RESULTS["M3"])
check("M3 snapshots and claims per frozen class", ok, ", ".join(f"{c} {cnt[c]}/{len(cl[c])}" for c in sorted(cl)))
check("NC3 classifier: no class without error, every error classed",
      not any(not s.get("error") and cls(s) not in (None, "REGISTRATION_REJECTED") for s in snaps) and not any(s.get("error") and cls(s) is None for s in snaps))


# ---------- 6. run windows, work vs wait, executor
def windows(v, upto):
    w = {}
    for s in v:
        if s["run"] is None or s["ct"] > upto:
            continue
        a, b = w.get(s["run"], (s["ct"], s["ct"]))
        w[s["run"]] = (min(a, s["ct"]), max(b, s["ct"]))
    return w


def share(keys):
    work = wait = 0.0
    for k in keys:
        v = claims[k]
        tt = next((s["ct"] for s in v if is_terminal(s)), CUT)
        span = tt - iso(v[0]["startedAt"])
        act = min(sum(b - a for a, b in windows(v, tt).values()), span)
        work += act
        wait += span - act
    return wait / (work + wait)


err_keys = [k for k, v in claims.items() if any(cls(s) for s in v)]
noerr = [k for k in claims if k not in set(err_keys)]
we, wn = share(err_keys), share(noerr)
check("M2/NC1 wait share: 0.92 with errors (79 claims) vs 0.38 without (146)",
      abs(we - RESULTS["M2"]["with_error"]["wait_share"]) < 1e-9 and abs(wn - RESULTS["M2"]["no_error"]["wait_share"]) < 1e-9
      and len(err_keys) == 79, f"{we:.3f} vs {wn:.3f}")
overl, cross, allw = 0, 0, []
for repo in REPOS:
    w = {}
    for s in snaps:
        if s["repo"] == repo and s["run"]:
            a, b = w.get(s["run"], (s["ct"], s["ct"]))
            w[s["run"]] = (min(a, s["ct"]), max(b, s["ct"]))
    ws = sorted(w.values())
    overl += sum(1 for x, y in zip(ws, ws[1:]) if y[0] < x[1])
    allw += [(a, b, repo) for a, b in ws]
allw.sort()
for i, (a, b, r) in enumerate(allw):
    for a2, b2, r2 in allw[i + 1:]:
        if a2 >= b:
            break
        cross += r2 != r
check("NC4/H5 run windows: 0 overlaps within a repo, 209 cross-repo overlapping pairs, 282 runs",
      overl == 0 and cross == RESULTS["M8"]["cross_repo_overlapping_pairs"] == 209 and len(allw) == 282)
prov = []
for k, v in claims.items():
    for run, (a, b) in windows(v, float("inf")).items():
        st = {s["status"] for s in v if s["run"] == run}
        if "provisional" in st and st & {"approved", "credited"}:
            prov.append(b - a)
check("H6 runs that wait out the challenge window: 151 of 152 last >= 300 s, median 721 s",
      len(prov) == 152 and sum(1 for x in prov if x >= 300) == 151 and rank(prov, .5) == 721)

# ---------- 7. rate limits (M5) and ambiguous broadcasts (M6)
rl = [s for s in snaps if cls(s) == "RATE_LIMIT"]
ra = [int(m.group(1)) for s in rl for m in [re.search(r"Retry after (\d+) seconds", s["error"])] if m]
unatt = sum(1 for s in rl if not s["attested"] and not s["tx"])
now_verifying = sum(1 for v in claims.values() if cls(v[-1]) == "RATE_LIMIT" and v[-1]["status"] == "verifying")
check("M5 rate limit: 40 snapshots, 34 with no saved attestation and no transaction, 6 claims verifying at cutoff",
      len(rl) == RESULTS["M5"]["rate_limit_snapshots"] == 40 and unatt == 34 and now_verifying == 6,
      f"retry-after values {min(ra)}..{max(ra)} s over {len(ra)} snapshots")


def episodes(v):
    out, i = [], 0
    while i < len(v):
        c = cls(v[i])
        if c is None:
            i += 1
            continue
        j = i
        while j + 1 < len(v) and cls(v[j + 1]) == c:
            j += 1
        nxt = v[j + 1] if j + 1 < len(v) else None
        out.append((c, v[i], nxt, j - i + 1, {s["run"] for s in v[i:j + 1]}))
        i = j + 1
    return out


eps = [e for v in claims.values() for e in episodes(v)]
rle = [e for e in eps if e[0] == "RATE_LIMIT"]
rl_same = sum(1 for e in rle if e[2] is not None and e[2]["run"] == e[1]["run"])
check("H2 rate-limit episodes: 9, of which 6 end in a later run (> 50%)", len(rle) == 9 and rl_same == 3 and RESULTS["hypotheses"]["H2"])
amb = [e for e in eps if e[0] == "AMBIGUOUS"]
amb_same = sum(1 for e in amb if e[2] is not None and e[2]["run"] == e[1]["run"])
dur = sorted(e[2]["ct"] - e[1]["ct"] for e in amb if e[2] is not None)
check("H3 ambiguous broadcast: 7 episodes, 2 resolve in the same run (prediction of 0 fails), median 126 s",
      len(amb) == 7 and amb_same == 2 and rank(dur, .5) == 126 and RESULTS["hypotheses"]["H3"] is False)

# ---------- 8. base moves (M7) and placebo (NC2)


def moved(mv, a, b):
    return any(a < t <= b for t in mv)


t0 = min(iso(v[0]["commentCreatedAt"]) for v in claims.values())
win = {r: [t for t in moves[r] if t >= t0 - 86400] for r in REPOS}


def preceded(mv):
    num = den = 0
    for k, v in claims.items():
        tc = iso(v[0]["commentCreatedAt"])
        if v[-1]["status"] == "expired":
            tt = next((s["ct"] for s in v if is_terminal(s)), CUT)
            den += 1
            num += moved(mv[k[0]], tc, tt)
        bm = next((s["ct"] for s in v if cls(s) == "BASE_MOVED"), None)
        if bm is not None:
            den += 1
            num += moved(mv[k[0]], tc, bm)
    return num / den


obs = preceded(win)
rng = random.Random(20261205)
sims = []
for _ in range(1000):
    sh = {r: sorted(t + rng.choice((-1, 1)) * rng.uniform(6 * 3600, 24 * 3600) for t in win[r]) for r in REPOS}
    sims.append(preceded(sh))
ge = sum(1 for x in sims if x >= obs)
check("M7/H4 8 of 10 expiries or base-moved errors follow a research move; placebo mean 0.46, 56/1000 >= observed",
      abs(obs - 0.8) < 1e-12 and ge == RESULTS["NC2"]["placebo_ge_observed"] == 56 and abs(sum(sims) / 1000 - RESULTS["NC2"]["placebo_mean"]) < 1e-12,
      f"placebo mean {sum(sims)/1000:.3f}")

# ---------- 9. storage budget (A5) and open claims (A4)
rxb = re.compile(r"exceeded the daily snapshot storage budget \((\d+) of (\d+) bytes used; this write costs (\d+)\)")
firsts = {}
for s in sorted(snaps, key=lambda s: s["ct"]):
    m = s.get("error") and rxb.search(s["error"])
    if m and s["repo"] not in firsts:
        firsts[s["repo"]] = tuple(int(x) for x in m.groups())
per_day = {r: b / c for r, (u, b, c) in firsts.items()}
wpc = rank([sum(1 for x in v[-1]["tx"].values() if x and x.get("hash")) for v in claims.values() if v[-1]["status"] == "credited"], .5)
check("A5 storage budget 268435456 bytes/contract/day; 62-98 writes/day at the first refused cost; 6 writes per credited claim",
      set(b for _, b, _ in firsts.values()) == {268435456} and round(min(per_day.values())) == 62 and round(max(per_day.values())) == 98 and wpc == 6
      and all(abs(per_day[r] - RESULTS["A5_storage_budget"]["per_contract"][r]["writes_per_day_at_first_cost"]) < 1e-9 for r in per_day),
      ", ".join(f"{r} {v:.0f}" for r, v in per_day.items()))
opened = []
for k, v in claims.items():
    if next((s for s in v if is_terminal(s)), None) is None:
        last = v[-1]
        c = cls(last)
        if c == "OTHER" and "daily snapshot storage budget" in last["error"]:
            c = "STORAGE"
        opened.append(c or "NONE")
oc = collections.Counter(opened)
check("A4 open at cutoff: 25 claims; 13 storage budget, 6 rate limit, 2 awaiting contributor retry",
      len(opened) == 25 and oc["STORAGE"] == 13 and oc["RATE_LIMIT"] == 6 and oc["CONSENSUS"] == 2, json.dumps(oc, sort_keys=True))

# ---------- 10. hypotheses, sources, patches, model
check("hypothesis verdicts: H1 yes, H2 yes, H3 no, H4 yes (at the 0.8 threshold), H5 yes, H6 no",
      RESULTS["hypotheses"] == {"H1": True, "H2": True, "H3": False, "H4": True, "H5": True, "H6": False})
cites = json.load(open(os.path.join(HERE, "data", "source_citations.json")))
check("source citations: 27 excerpts, each hash matches its text",
      len(cites) == 27 and all(hashlib.sha256(c["excerpt"].encode()).hexdigest() == c["excerpt_sha256"] for c in cites))
pdir = os.path.join(HERE, "patches")
patches = sorted(p for p in os.listdir(pdir) if p.endswith(".patch"))
pt = open(os.path.join(HERE, "data", "patch_tests_summary.txt")).read()
check("4 patches present; pnp.fun suite with all 4 applied: 639/639 pass",
      len(patches) == 4 and all(open(os.path.join(pdir, p)).read().startswith("diff --git") for p in patches)
      and "# pass 639" in pt and "# fail 0" in pt)
mr = json.load(open(os.path.join(HERE, "data", "model_results.json")))
cal = mr["results"]["post-quantum-signatures"]["baseline"]
chg = [mr["results"][r]["P1+P2"]["p90_change"] for r in REPOS]
check("model is labelled; calibrated baseline p90 within 15 min of observed pooled p90; P1+P2 p90 change -24% to -28%",
      mr["label"].startswith("MODEL") and abs(cal["p90_s"] - rank(c2t, .9)) < 900 and all(-0.29 < x < -0.23 for x in chg),
      ", ".join(f"{x:+.0%}" for x in chg))

n = sum(ok for _, ok in checks)
print(f"\n{n}/{len(checks)} checks passed")
sys.exit(0 if n == len(checks) else 1)
