#!/usr/bin/env python3
"""Re-derive every number reported in README.md and RESULTS.md, standard library only.

Shares no code with scripts/. It has its own keccak-256, its own closed form of the issuance
curve, its own epoch loop for the holder model, and its own reading of the source files that
are committed in this repository. Optional: pass the directory holding the three pinned clones
(e.g. /tmp/tok52) to also re-check the guide and docs quotes at their cited lines; that extra
pass is reported separately and is not part of the N/N count.

Usage: python3 verify.py [clones_dir]
"""
import csv
import hashlib
import importlib.util
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
KIT = os.path.dirname(os.path.dirname(HERE))
results, n_ok = [], 0


def check(name, ok, **detail):
    global n_ok
    n_ok += bool(ok)
    results.append({"check": name, "ok": bool(ok), **detail})
    print("[%s] %s: %s" % ("PASS" if ok else "FAIL", name, ", ".join("%s=%s" % kv for kv in detail.items())))


def sha(b):
    return hashlib.sha256(b).hexdigest()


def rd(*p):
    return open(os.path.join(HERE, *p), "rb").read()


SRC = json.load(open(os.path.join(D, "sources.json"), encoding="utf-8"))
CON = json.load(open(os.path.join(D, "clarke_constants.json")))
SER = json.load(open(os.path.join(D, "epoch_inflation_bytecode.json")))
RES = json.load(open(os.path.join(D, "results.json")))
CFL = json.load(open(os.path.join(D, "conflicts.json"), encoding="utf-8"))
PRE = json.load(open(os.path.join(HERE, "prereg.json")))
README = open(os.path.join(HERE, "README.md"), encoding="utf-8").read()
RESULTS_MD = open(os.path.join(HERE, "RESULTS.md"), encoding="utf-8").read()

# ---------------------------------------------------------------- 1. pre-registration
K3_LINE = ('    ("K3", "kit", "slashing", SE, "Validator pays 0.8% of self-stake, delegators 0.2% of delegated stake, '
           'to the cent", ["0.8%", "0.2%"]),\n')


def frozen_view(path, data):
    """Undo the documented deviations D1 and D2 (RESULTS.md section 8)."""
    if path == "scripts/run_all.py":
        t = data.decode()
        t = t.replace("[round(lo_t + i * 0.1, 4) for i in range(int(round((hi_t - lo_t) / 0.1)) + 1)])",
                      "[round(lo_t + i * 0.02, 4) for i in range(int(round((hi_t - lo_t) / 0.02)) + 1)])")
        t = t.replace("lo_t, hi_t = math.floor(lo * 10) / 10, math.ceil(hi * 10) / 10",
                      "lo_t, hi_t = math.floor(lo * 50) / 50, math.ceil(hi * 50) / 50")
        return t.encode()
    if path == "scripts/collect_sources.py":
        return data.decode().replace(K3_LINE, "").encode()
    if path == "data/sources.json":
        j = json.loads(data.decode())
        j["entries"] = [e for e in j["entries"] if e["id"] != "K3"]
        return json.dumps(j, indent=1, ensure_ascii=False).encode()
    return data


changed, explained = [], []
for line in open(os.path.join(HERE, "PREREGISTRATION.sha256")):
    digest, path = line.split()
    data = rd(path)
    if sha(data) == digest:
        continue
    changed.append(path)
    if sha(frozen_view(path, data)) == digest:
        explained.append(path)
check("pre-registration hashes unchanged except documented deviations D1-D2", set(changed) == set(explained)
      and set(changed) <= {"scripts/run_all.py", "scripts/collect_sources.py", "data/sources.json"},
      changed=len(changed), explained=len(explained))

# ---------------------------------------------------------------- 2. sources
E = SRC["entries"]
fam = {}
for e in E:
    fam[e["family"]] = fam.get(e["family"], 0) + 1
check("60 source entries: 9 guide, 12 whitepaper, 30 docs, 6 Clarke README, 3 kit", len(E) == 60 and fam ==
      {"guide": 9, "whitepaper": 12, "docs": 30, "clarke-readme": 6, "kit": 3}, families=fam)
check("every recorded value appears inside its quote", all(v in e["quote"] for e in E for v in e["values"]),
      values=sum(len(e["values"]) for e in E))
check("every entry has an access date of 2026-12-05 and a URL", all(e["accessed"] == "2026-12-05" and e.get("url") for e in E))
WP_PATH = os.path.join(KIT, "research/claims-ledger/papers/genlayer-whitepaper-v2.txt")  # git-ignored there (deviation D4)
WP_SHA = "bed9c70ac91e8cf564d80673bb9e8c06e469c2a873289f65f71f507f158358dc"
wpe = [e for e in E if e["family"] == "whitepaper"]
check("whitepaper entries cite the pre-registered text (sha256 bed9c70a...) with a line and a PDF page each",
      SRC["file_sha256"]["kit:research/claims-ledger/papers/genlayer-whitepaper-v2.txt"] == WP_SHA and len(wpe) == 12
      and all(isinstance(e["line"], int) and e["page"] in (1, 10, 12, 15) and "p. %d" % e["page"] in e["url"] for e in wpe))
se = open(os.path.join(KIT, "research/stake-economics/README.md"), encoding="utf-8").read().split("\n")
check("kit quotes (stake-economics README) at their cited lines",
      all(e["quote"] in se[e["line"] - 1] for e in E if e["family"] == "kit"),
      lines=[e["line"] for e in E if e["family"] == "kit"])
check("pins match the pre-registered commits", SRC["pins"] == PRE["pins"])

# ---------------------------------------------------------------- 3. bytecode


def keccak256(msg):
    RC, r = [], 1
    for _ in range(24):
        c = 0
        for j in range(7):
            r = ((r << 1) ^ ((r >> 7) * 0x71)) % 256
            if r & 2:
                c ^= 1 << ((1 << j) - 1)
        RC.append(c)
    rot = [[0] * 5 for _ in range(5)]
    x, y = 1, 0
    for t in range(24):
        rot[x][y] = ((t + 1) * (t + 2) // 2) % 64
        x, y = y, (2 * x + 3 * y) % 5
    mask = (1 << 64) - 1
    st = [0] * 25
    data = bytearray(msg) + b"\x01"
    while len(data) % 136:
        data += b"\x00"
    data[-1] |= 0x80
    for off in range(0, len(data), 136):
        for i in range(17):
            st[i] ^= int.from_bytes(data[off + 8 * i: off + 8 * i + 8], "little")
        for rc in RC:
            C = [st[i] ^ st[i + 5] ^ st[i + 10] ^ st[i + 15] ^ st[i + 20] for i in range(5)]
            for i in range(5):
                dd = C[(i - 1) % 5] ^ (((C[(i + 1) % 5] << 1) | (C[(i + 1) % 5] >> 63)) & mask)
                for j in range(0, 25, 5):
                    st[i + j] ^= dd
            B = [0] * 25
            for i in range(5):
                for j in range(5):
                    v, n = st[i + 5 * j], rot[i][j]
                    B[j + 5 * ((2 * i + 3 * j) % 5)] = ((v << n) | (v >> (64 - n))) & mask if n else v
            for i in range(5):
                for j in range(5):
                    st[i + 5 * j] = B[i + 5 * j] ^ ((~B[(i + 1) % 5 + 5 * j]) & B[(i + 2) % 5 + 5 * j])
            st[0] ^= rc
    return b"".join(v.to_bytes(8, "little") for v in st[:4])


check("own keccak-256 reproduces known vectors", keccak256(b"").hex().startswith("c5d24601")
      and keccak256(b"transfer(address,uint256)")[:4].hex() == "a9059cbb")
prov = json.load(open(os.path.join(D, "bytecode", "provenance.json")))
code = {n: open(os.path.join(D, "bytecode", n + ".hex")).read().strip() for n in prov}
check("bytecode blobs match their recorded hashes", all(sha(code[n].encode()) == prov[n]["deployedBytecode_sha256"] for n in prov), blobs=len(prov))
EXPECT = {"INFLATION_BASE": 4200000000 * 10 ** 18, "INFLATION_INITIAL": 9 * 10 ** 16, "INFLATION_FINAL": 4 * 10 ** 16,
          "INFLATION_MID": 1440 * 10 ** 18, "INFLATION_STEEPNESS": -3 * 10 ** 15, "INFLATION_STAKER_BPS": 7500,
          "INFLATION_VALIDATOR_BPS": 1500, "INFLATION_DEVELOPER_BPS": 1000, "INFLATION_DEEPTHOUGHT_BPS": 0,
          "DEFAULT_VALIDATOR_MIN_STAKE": 42000 * 10 ** 18, "DEFAULT_DELEGATOR_MIN_STAKE": 42 * 10 ** 18,
          "SLASH_CALLER_INCENTIVE_BPS": 100, "MAX_SAFE_VALIDATORS": 1543, "PRECISION": 10000}
got = {c["getter"]: (int(c["value"]) if c["value"] is not None else None) for c in CON["constants"]}
check("14 constants read, with the values reported, and 2 storage-backed getters",
      {k: v for k, v in got.items() if v is not None} == EXPECT and [k for k, v in got.items() if v is None] ==
      ["VALIDATOR_UNBONDING_PERIOD", "DELEGATOR_UNBONDING_PERIOD"])
sel_ok = all(c["selector"] == keccak256((c["getter"] + "()").encode())[:4].hex() and ("63" + c["selector"]) in code[c["contract"]]
             for c in CON["constants"])
check("every getter's selector is keccak(name()) and is dispatched in its contract's bytecode", sel_ok)


def imm(v):
    v = v % (1 << 256)
    h = "%x" % v
    return h if len(h) % 2 == 0 else "0" + h


# a negative constant is usually pushed as NOT(|v| - 1), i.e. the immediate is |v| - 1 followed by NOT (0x19)
check("each nonzero constant value appears as an immediate in its contract's bytecode (negative: |v|-1 then NOT)",
      all(imm(EXPECT[c["getter"]]) in code[c["contract"]] if EXPECT[c["getter"]] > 0 else
          (imm(-EXPECT[c["getter"]] - 1) + "19") in code[c["contract"]]
          for c in CON["constants"] if EXPECT.get(c["getter"])))
check("the 1/360 per-epoch constant (2777777777777777) is in StakingInflation's bytecode", imm(2777777777777777) in code["StakingInflation"])
pr = SER["probes"]
check("reduction-factor probes: getter returns the divisor word; x2 halves; 0 reverts; other word irrelevant",
      pr["inflationReductionFactor_returns_slot_value_7"] and int(pr["epoch10_rf2"]) * 2 == int(pr["epoch10_rf1"]) - int(pr["epoch10_rf1"]) % 2
      and int(pr["epoch10_rf1e18"]) == int(pr["epoch10_rf1"]) // 10 ** 18 and pr["epoch10_rf0"].startswith("abort")
      and pr["epoch10_otherslot1_rf1"] == pr["epoch10_rf1"])

# ---------------------------------------------------------------- 4. curve
V = [int(x) / 1e18 for x in SER["values"]]
G0 = 4_200_000_000


def r_c(t):
    return 0.04 + 0.05 / (1 + math.exp(-(-0.003) * (t - 1440)))


cf = [G0 * (math.exp(math.log(1 + r_c(e + 1)) / 360) - 1) for e in range(len(V))]
mrel = max(abs(a - b) / b for a, b in zip(cf, V))
check("closed form = bytecode over 3,650 epochs (NC5)", len(V) == 3650 and mrel < 1e-9, max_rel="%.1e" % mrel)
s100 = sum(V[:100])
check("first 100 epochs = 99.73M GEN, Bradbury received 99.7M for 100 epochs (NC6)", 99.65e6 <= s100 <= 99.75e6 and round(s100) == 99733698, sum=round(s100))
F = RES["facts"]
y365, y360 = sum(V[:365]) / G0, sum(V[:360]) / G0
flo = next(e for e in range(3650) if r_c(e + 1) <= 0.041)
check("curve facts: 8.934% at epoch 1, 6.5% at 1440, floor within 0.1pt from epoch 2737, 8.63%/8.51% in year 1",
      "%.3f" % (100 * r_c(1)) == "8.934" and abs(r_c(1440) - 0.065) < 1e-15 and flo == 2737 and "%.2f" % (100 * y365) == "8.63"
      and "%.2f" % (100 * y360) == "8.51" and abs(F["year1_issuance_pct_genesis_E365"] - y365) < 1e-12 and F["epoch_rate_within_0_1pp_of_floor"] == flo)
fl = G0 * (1.04 ** (1 / 360) - 1)
check("per-epoch amounts: 998,478 GEN at epoch 0, 457,600 at the floor; 365 floor epochs = 3.98% (167.0M), flat 9% = 8.74%; 10 years = 58.7%",
      round(V[0]) == 998478 and round(fl) == 457600 and "%.2f" % (100 * 365 * fl / G0) == "3.98" and "%.1f" % (365 * fl / 1e6) == "167.0"
      and "%.2f" % (100 * 365 * (1.09 ** (1 / 360) - 1)) == "8.74" and "%.1f" % (100 * sum(V) / G0) == "58.7")

# ---------------------------------------------------------------- 5. model, own implementation


def sim(curve="C", E=365, years=10, sigma=0.6, omega=0.3, phi0=0.001, g=0.0, n_idle=0.0, n_fraud=0.0, m=1.0, base="fixed", kappa=1.0):
    shapes = {"C": r_c, "L4": lambda t: 0.09 - 0.05 * min(1.0, t / 1440.0), "L8": lambda t: 0.09 - 0.05 * min(1.0, t / 2880.0),
              "X2": lambda t: 0.04 + 0.05 * 0.5 ** (t / 720.0), "F9": lambda t: 0.09, "F4": lambda t: 0.04, "Z": lambda t: 0.0}
    rf = shapes[curve]
    S, wd, wo, wk, ep, out = float(G0), 1.0, 1.0, 1.0, 0, []
    a_s, a_d = (n_idle * 0.008 + n_fraud * 0.04) / E, (n_idle * 0.002 + n_fraud * 0.01) / E
    for y in range(years):
        fee = phi0 * G0 * (1 + g) ** y / E
        S0, d0, o0, k0, iss, burn_dev = S, wd, wo, wk, 0.0, 0.0
        for _ in range(E):
            I = m * (G0 if base == "fixed" else S) * ((1 + rf(ep + 1)) ** (1 / 360) - 1)
            stake = sigma * S
            share = (0.75 * I + 0.85 * fee) / stake
            bd = 0.1 * I - min(0.1 * I, 0.1 * fee * kappa)
            sl = omega * a_s + (1 - omega) * a_d
            wd *= 1 + share - a_d
            wo *= 1 + share + 0.15 * I / (omega * stake) - a_s
            wk *= 1 + share + 0.15 * I / stake - sl
            S += I - bd - 0.99 * sl * stake
            iss += I
            burn_dev += bd
            ep += 1
        gr = S / S0 - 1
        out.append(dict(iss=iss, S=S, gr=gr, dn=wd / d0 - 1, on=wo / o0 - 1, kn=wk / k0 - 1, burn_dev=burn_dev, fee_y=fee * E))
    tot = S / G0
    return out, dict(d_real=wd / tot - 1, o_real=wo / tot - 1, dil=1 / tot - 1, sg=tot - 1)


def close(a, b, tol=1e-9):
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


ys, tot = sim(**{k: v for k, v in PRE["baseline"].items()})
bl = list(csv.DictReader(open(os.path.join(D, "baseline_years.csv"))))
ok = len(bl) == 10
for y, row in zip(ys, bl):
    ok &= close(float(row["issuance_pct_genesis"]), y["iss"] / G0) and close(float(row["supply_growth"]), y["gr"])
    ok &= close(float(row["delegator_nominal"]), y["dn"]) and close(float(row["owner_nominal"]), y["on"])
    ok &= close(float(row["delegator_real"]), (1 + y["dn"]) / (1 + y["gr"]) - 1)
    ok &= close(float(row["owner_real"]), (1 + y["on"]) / (1 + y["gr"]) - 1)
    ok &= close(float(row["nonstaker_dilution"]), 1 / (1 + y["gr"]) - 1)
    ok &= close(float(row["fee_to_replace_staking_issuance"]), 0.9 / 0.85 * y["iss"] / G0)
    ok &= close(float(row["S_end"]), y["S"], 1e-9)
check("baseline year table re-derived by an independent epoch loop (10 years x 8 columns)", ok)


def metr(kw):
    ys, t = sim(**kw)
    return {"delegator_nominal_y1": ys[0]["dn"], "delegator_real_y1": (1 + ys[0]["dn"]) / (1 + ys[0]["gr"]) - 1,
            "owner_nominal_y1": ys[0]["on"], "delegator_real_total": t["d_real"], "owner_real_total": t["o_real"],
            "nonstaker_dilution_total": t["dil"], "supply_growth_total": t["sg"], "issuance_pct_genesis_y1": ys[0]["iss"] / G0,
            "fee_to_replace_y1": 0.9 / 0.85 * ys[0]["iss"] / G0, "fee_to_replace_y10": 0.9 / 0.85 * ys[-1]["iss"] / G0}


grid = list(csv.DictReader(open(os.path.join(D, "grid.csv"))))
ok, n = len(grid) == 120, 0
for row in grid:
    mm = metr(dict(PRE["baseline"], curve=row["curve"], sigma=float(row["sigma"]), phi0=float(row["phi0"])))
    ok &= all(close(float(row[k]), v, 1e-8) for k, v in mm.items())
    n += 1
check("grid.csv: all 120 runs x 10 metrics re-derived", ok, runs=n)
sens = list(csv.DictReader(open(os.path.join(D, "sensitivity.csv"))))
ok = len(sens) == 24
for row in sens:
    kw = dict(PRE["baseline"])
    if row["param"] != "baseline":
        v = row["value"]
        kw[row["param"]] = v if row["param"] in ("curve", "base") else (int(v) if row["param"] == "E" else float(v))
    mm = metr(kw)
    ok &= all(close(float(row[k]), v, 1e-8) for k, v in mm.items())
check("sensitivity.csv: baseline + 23 one-at-a-time runs re-derived", ok, rows=len(sens))

# ---------------------------------------------------------------- 6. controls
z, zt = sim(curve="Z", phi0=0.0)
check("NC1 zero issuance and zero fees: all yields 0, supply 4.2B", all(y["dn"] == 0 and y["on"] == 0 and y["gr"] == 0 for y in z) and z[-1]["S"] == G0)
check("NC2 flat share 15/90 in 16.5-16.9%", 0.165 <= 0.15 / 0.90 <= 0.169)
a, _ = sim(sigma=1.0, phi0=0.0)
check("NC3 100% staked, no fees: whole-stake real yield 0 (|x| < 1e-12)", max(abs((1 + y["kn"]) / (1 + y["gr"]) - 1) for y in a) < 1e-12,
      delegator_real_y1="%.4f%%" % (100 * ((1 + a[0]["dn"]) / (1 + a[0]["gr"]) - 1)))
z2, z2t = sim(curve="Z", phi0=0.01)
check("NC4 fees without issuance: no dilution, delegator yield > 0", z2t["dil"] == 0 and z2[0]["dn"] > 0, delegator_y1="%.2f%%" % (100 * z2[0]["dn"]))
C = RES["controls"]
check("controls recorded in results.json all pass (NC1-NC6, NC8)", all(v["ok"] for v in C.values()) and len(C) == 7)
be, bet = sim(sigma=0.75 / 0.9, phi0=0.0)
check("no-fee break-even: delegator real yield 0 at 83.3% staked, any year", max(abs((1 + y["dn"]) / (1 + y["gr"]) - 1) for y in be) < 1e-12)

# ---------------------------------------------------------------- 7. cross-check
cc = RES["crosscheck"]
tol_ok = all(v["yield_abs_delegator"] <= 2e-4 and v["yield_abs_owner"] <= 2e-4 and
             v["supply_rel"] <= (2e-5 if v["slash"] else 1e-6) for v in cc["scenarios"].values())
check("NC7 method A vs method B: 73/73 in tolerance", cc["n"] == 73 and cc["all_ok"] and tol_ok and len(cc["scenarios"]) == 73,
      worst_yield="%.2e" % max(max(v["yield_abs_delegator"], v["yield_abs_owner"]) for v in cc["scenarios"].values()),
      worst_supply="%.2e" % max(v["supply_rel"] for v in cc["scenarios"].values()))

# ---------------------------------------------------------------- 8. calculator
spec = importlib.util.spec_from_file_location("calc", os.path.join(HERE, "calculator.py"))
calc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(calc)
ok = True
for kw, ck in [({}, {}), (dict(sigma=0.4, phi0=0.01, n_idle=1.0), dict(sigma=0.4, fees=0.01, idle=1.0)),
               (dict(curve="F9", base="supply", n_fraud=0.1, g=0.5), dict(curve="F9", base="supply", fraud=0.1, growth=0.5))]:
    mine, _ = sim(**kw)
    theirs = calc.run(**ck)
    ok &= all(close(a["S"], b["supply"]) and close(a["dn"], b["delegator_nominal"]) and close(a["on"], b["owner_nominal"]) for a, b in zip(mine, theirs))
check("calculator.py agrees with the independent loop on 3 scenarios", ok)

# ---------------------------------------------------------------- 9. source table
ids = {e["id"]: e for e in E}
cons = {c["getter"]: c["value"] for c in CON["constants"]}
ok = len(CFL["rows"]) == 17
for row in CFL["rows"]:
    for famk in ("guide", "whitepaper", "docs", "contract"):
        for cell in row[famk]:
            ref = cell["ref"]
            if ref.startswith("bytecode:"):
                ok &= cons[ref[9:]] == cell["value"]
            elif ref.startswith("abi:"):
                ok &= any(s["getter"] == ref[4:] for s in CON["storage_backed"])
            elif ref.startswith("facts:"):
                key = ref[6:]
                ok &= cell["value"] == (F[key] if key in F else RES["controls"]["NC6_bradbury_100_epochs"]["sum_GEN"])
            else:
                ok &= ref in ids and cell["value"] in ids[ref]["quote"]
cnt = {}
for row in CFL["rows"]:
    cnt[row["status"]] = cnt.get(row["status"], 0) + 1
check("source table: 17 topics, every cell traced to a quote, constant or fact; 5 consistent, 1 conflict, 7 gap, 4 wording",
      ok and cnt == {"consistent": 5, "conflict": 1, "gap": 7, "wording": 4} == CFL["counts"])

# ---------------------------------------------------------------- 10. numbers in README and RESULTS
b1 = ys[0]
P = lambda v, n=2: ("%." + str(n) + "f%%") % (100 * v)  # noqa: E731
claims = [
    ("README", "mints 8.63% of 4.2B", P(y365)), ("README", "about 2.7% of supply by year 10", "%.1f%%" % (100 * ys[-1]["iss"] / ys[-2]["S"])),
    ("README", "a third of their share of supply over 10 years (34.6%)", P(-tot["dil"], 1)),
    ("README", "less than 83.3% of supply", "%.1f%%" % (100 * 0.75 / 0.9)),
    ("README", "about 9% of 4.2B a year (384M GEN)", "%dM" % round(0.9 / 0.85 * b1["iss"] / 1e6)),
    ("README", "about 4.2% by year 10", "%.1f%%" % (100 * 0.9 / 0.85 * ys[-1]["iss"] / G0)),
    ("README", "supply grows 52.9%", P(tot["sg"], 1)), ("README", "a delegator's share of supply grows 19.1%", P(tot["d_real"], 1)),
    ("README", "a validator owner's share grows 76.4%", P(tot["o_real"], 1)), ("README", "a non-staker's share falls 34.6%", P(-tot["dil"], 1)),
    ("RESULTS", "It is 8.934% at the first epoch", "%.3f%%" % (100 * r_c(1))),
    ("RESULTS", "8.63% of 4.2B in year one (8.51%", P(y360)), ("RESULTS", "Ten years mint 58.7% of 4.2B", "%.1f%%" % (100 * sum(V) / G0)),
    ("RESULTS", "rises from 3.08% to 9.66%", P(metr(dict(PRE["baseline"], phi0=0.05))["delegator_real_y1"])),
    ("RESULTS", "owners earn 19.06% nominal in year one against 11.10% for delegators", P(b1["on"])),
    ("RESULTS", "against 11.10% for delegators", P(b1["dn"])),
    ("RESULTS", "With 10% self-stake it is 36.74%", P(metr(dict(PRE["baseline"], omega=0.1))["owner_nominal_y1"])),
    ("RESULTS", "with 50% it is 15.81%", P(metr(dict(PRE["baseline"], omega=0.5))["owner_nominal_y1"])),
    ("RESULTS", "lose 1.17% of their share in year one and 6.3% over 10 years", P(-metr(dict(PRE["baseline"], sigma=1.0))["delegator_real_y1"])),
    ("RESULTS", "and 6.3% over 10 years", P(-metr(dict(PRE["baseline"], sigma=1.0))["delegator_real_total"], 1)),
    ("RESULTS", "That falls to 4.22% (177M GEN)", "%dM" % round(0.9 / 0.85 * ys[-1]["iss"] / 1e6)),
    ("RESULTS", "0.21M GEN a year", "%.2fM" % (0.05 * 0.001 * G0 / 1e6)),
    ("RESULTS", "cut 10-year supply growth from 52.9% to 41.6%", P(metr(dict(PRE["baseline"], n_idle=4.0))["supply_growth_total"], 1)),
    ("RESULTS", "from 19.1% to 21.0%", P(metr(dict(PRE["baseline"], n_idle=4.0))["delegator_real_total"], 1)),
    ("RESULTS", "from 76.4% to 42.7%", P(metr(dict(PRE["baseline"], n_idle=4.0))["owner_real_total"], 1)),
    ("RESULTS", "35.8M GEN is burned in year one", "%.1fM" % (b1["burn_dev"] / 1e6)),
    ("RESULTS", "most of the 36.2M developer share", "%.1fM" % (0.1 * b1["iss"] / 1e6)),
    ("RESULTS", "non-stakers lose 36.5% over 10 years", P(-metr(dict(PRE["baseline"], phi0=0.05))["nonstaker_dilution_total"], 1)),
    ("RESULTS", "It is 41.1% if the rate applied", P(-metr(dict(PRE["baseline"], base="supply"))["nonstaker_dilution_total"], 1)),
    ("RESULTS", "26.4% (flat 4%) to 44.1% (flat 9%)", P(-metr(dict(PRE["baseline"], curve="F9"))["nonstaker_dilution_total"], 1)),
    ("RESULTS", "26.4% (flat 4%)", P(-metr(dict(PRE["baseline"], curve="F4"))["nonstaker_dilution_total"], 1)),
    ("RESULTS", "52.92% against 52.93%", P(metr(dict(PRE["baseline"], curve="L8"))["supply_growth_total"])),
    ("RESULTS", "against 52.93% supply growth", P(tot["sg"])),
    ("RESULTS", "year-one issuance is 7.10% of 4.2B", P(metr(dict(PRE["baseline"], E=300))["issuance_pct_genesis_y1"])),
    ("RESULTS", "delegator yield 1.43%", P(z2[0]["dn"])),
    ("RESULTS", "99,733,698 GEN", "{:,}".format(round(s100))),
]
bad = []
for where, phrase, val in claims:
    txt = README if where == "README" else RESULTS_MD
    if phrase not in txt or val not in phrase:
        bad.append(phrase)
check("%d stated numbers in README.md and RESULTS.md match re-derived values" % len(claims), not bad, mismatched=bad or "none")
check("RESULTS.md tables carry the re-derived baseline (year 1 and year 10 rows)",
      ("| 1 | %s | %s | %s | %s |" % (P(b1["iss"] / G0), P(b1["iss"] / G0), P(b1["gr"]), P(b1["dn"]))) in RESULTS_MD
      and ("| 10 | %s |" % P(ys[-1]["iss"] / G0)) in RESULTS_MD)
check("not-financial-advice notice present in README, RESULTS, PREREGISTRATION and calculator",
      all("financial advice" in open(os.path.join(HERE, f), encoding="utf-8").read() for f in
          ("README.md", "RESULTS.md", "PREREGISTRATION.md", "calculator.py")))

# ---------------------------------------------------------------- 11. manifest
man = {}
for line in open(os.path.join(HERE, "MANIFEST.sha256")):
    dg, p = line.split()
    man[p] = dg
present = set()
for dp, dn, fs in os.walk(HERE):
    dn[:] = [x for x in dn if x != "__pycache__"]
    for f in fs:
        rel = os.path.relpath(os.path.join(dp, f), HERE)
        if rel not in ("MANIFEST.sha256", "data/verify_results.json"):
            present.add(rel)
check("MANIFEST.sha256 lists every file and every hash matches", set(man) == present and all(sha(rd(p)) == d for p, d in man.items()),
      files=len(man))

# ---------------------------------------------------------------- optional: whitepaper text, clones
if os.path.exists(WP_PATH):
    raw = open(WP_PATH, "rb").read()
    wpl = raw.decode("utf-8").split("\n")
    good = sum(e["quote"] in wpl[e["line"] - 1] and "\n".join(wpl[:e["line"] - 1]).count("\f") + 1 == e["page"] for e in wpe)
    print("[optional] whitepaper text %s: sha256 %s, %d/%d quotes at their cited line and page" % (
        WP_PATH, "matches" if sha(raw) == WP_SHA else "DIFFERS", good, len(wpe)))
if len(sys.argv) > 1 and os.path.isdir(sys.argv[1]):
    ok_n = 0
    todo = [e for e in E if e["family"] in ("guide", "docs", "clarke-readme")]
    for e in todo:
        repo, rel = e["file"].split(":", 1)
        lines = open(os.path.join(sys.argv[1], repo, rel), encoding="utf-8").read().split("\n")
        ok_n += e["quote"] in lines[e["line"] - 1]
    print("[optional] guide/docs/Clarke quotes re-found at cited lines in %s: %d/%d" % (sys.argv[1], ok_n, len(todo)))

print("\nverify.py: %d/%d checks pass" % (n_ok, len(results)))
json.dump({"passed": n_ok, "total": len(results), "checks": results}, open(os.path.join(D, "verify_results.json"), "w"), indent=1)
sys.exit(0 if n_ok == len(results) else 1)
