#!/usr/bin/env python3
"""Check every number in README.md against the snapshots in data/.

Standard library only.

    python3 verify.py                      # all checks
    python3 verify.py --docs DIR           # also re-check the pinned GenLayer docs quotes
                                           # (DIR = genlayerlabs/genlayer-docs checkout at the pinned commit)

Checks:
  * each claim: its exact text is in README.md and the value matches the snapshot or quote it cites
  * each claim about something that can change has "as of 5 December 2026" in the same block
    (or in the block just before it, e.g. the heading or caption above a table)
  * each row of every data table in README.md matches the snapshot
  * the first-hand observation section (section 14) is present and labelled as observation
  * no number in README.md is left unchecked
  * MANIFEST.sha256 matches the files
Prints "N/N checks passed". Exit code 0 only if everything passes.
"""
import argparse
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATE = "2026-12-05"
ASOF = "as of 5 december 2026"


def load(name):
    with open(os.path.join(HERE, "data", f"{name}-{DATE}.json"), encoding="utf-8") as f:
        return json.load(f)


README = open(os.path.join(HERE, "README.md"), encoding="utf-8").read()
CT = load("contribution-types")
TYPES = {r["id"]: r for r in CT["results"]}
EV = {e["name"]: e for e in CT["evidence_url_types"]}
MIS = {m["name"]: m for m in load("missions")["results"]}
ST = {t["name"]: t for t in load("social-tasks")["results"]}
WG = {w["name"]: w for w in load("working-groups")["results"]}
LB = load("leaderboard-types")["results"]
STW = load("stewards-summary")
SRC = {q["id"]: q for q in load("sources")["quotes"]}

results = []      # (name, ok, detail)
covered = []      # (start, end) spans of README already checked


def record(name, ok, detail=""):
    results.append((name, bool(ok), detail))


def q(i):
    return SRC[i]["quote"]


def t(i):
    return TYPES[i]


def mult(i):
    m = TYPES[i]["current_multiplier"]
    return int(m) if m == int(m) else m


# ---------------------------------------------------------------- blocks
def blocks_of(text):
    """Return list of (start, end) for blocks separated by blank lines."""
    out, start = [], 0
    for m in re.finditer(r"\n[ \t]*\n", text):
        out.append((start, m.start()))
        start = m.end()
    out.append((start, len(text)))
    return out


BLOCKS = blocks_of(README)


def asof_near(pos):
    for k, (a, b) in enumerate(BLOCKS):
        if a <= pos <= b:
            here = README[a:b].lower()
            prev = README[BLOCKS[k - 1][0]:BLOCKS[k - 1][1]].lower() if k else ""
            return ASOF in here or ASOF in prev
    return False


# ---------------------------------------------------------------- claims
# (name, exact README text, check, can_change)
CLAIMS = [
    ("T&C age 18", "You must be at least 18 (or the local age of majority).",
     lambda: "at least 18" in q("tc-age"), True),
    ("Link account rewards",
     "**Link X Account** is worth 500 points, **Link Discord Account** is worth 500 points, and **Link GitHub Account** is worth 25 points.",
     lambda: t(43)["max_points"] * mult(43) == 500 and t(44)["max_points"] * mult(44) == 500
     and t(49)["max_points"] * mult(49) == 25, True),
    ("Notes length", "**Description / notes** (optional, up to 1,000 characters)",
     lambda: "up to 1,000 characters" in q("pts-form-notes"), True),
    ("reCAPTCHA expiry (form)", "The token expires after 2 minutes",
     lambda: "(2 minutes)" in q("pts-recaptcha-expiry"), True),
    ("No other weekly caps",
     "No other contribution type shows a weekly cap in the API as of 5 December 2026.",
     lambda: sorted(i for i, r in TYPES.items() if r["max_submissions_per_user_per_week"]) == [41, 47, 52], True),
    ("Projects requires repo", "**Projects** (Builder) requires a GitHub Repository link.",
     lambda: t(41)["required_evidence_url_types"] == ["github-repo"], True),
    ("Special Quests evidence",
     "**Special Quests** (Community) accepts only X, Telegram, Youtube Short, CoinMarketCap and Other links, lists X, Telegram, Youtube Short and CoinMarketCap as its required evidence types, and needs X and Discord connected.",
     lambda: t(45)["accepted_evidence_url_types"] == ["telegram-message", "youtube-short", "x-post", "coinmarketcap-post", "other"]
     and t(45)["required_evidence_url_types"] == ["telegram-message", "youtube-short", "x-post", "coinmarketcap-post"]
     and t(45)["required_social_accounts"] == ["twitter", "discord"], True),
    ("Worked example", "So a submission worth 10 base points on a type with a 50× multiplier is worth 500 GLP.",
     lambda: 10 * 50 == 500, False),
    ("Referral 10%", "You receive 10% of your referrals' eligible Builder and Validator contribution points, with no cap.",
     lambda: "10% of eligible builder and validator contribution points" in q("referral-percent")
     and "no cap" in q("referral-percent"), True),
    ("Faucet",
     "gives 100 GEN per claim, once every 7 days, and requires 0.1 ETH on Ethereum, L2s or Sepolia in the wallet. It serves Clarke and Bradbury Phase 3, which run on the same chain (chain ID 4221). (As of 5 December 2026.)",
     lambda: q("faucet-amount") == "100 GEN per claim" and q("faucet-cooldown") == "once every 7 days"
     and "0.1 ETH on Ethereum, L2s or Sepolia" in q("faucet-eth") and "(ID 4221)" in q("faucet-chain")
     and "Clarke and Bradbury Phase 3" in q("docs-networks-l2") and "**4221**" in q("docs-networks-chainid"), True),
    ("Validator default minimum (step 4)",
     "The protocol default minimum self-stake for a validator is 42,000 GEN on testnet (as of 5 December 2026). In epoch 0 that minimum is not enforced",
     lambda: "**42,000 GEN** on testnet" in q("docs-epoch0-minimums") and "In epoch 0 these minimums are **not enforced**" in q("docs-epoch0-minimums")
     and "42,000 GEN" in q("staking-validator-min"), True),
    ("At epoch 2 only >= minimum", "at epoch 2, only validators at or above the minimum are selected",
     lambda: "at or above the minimum stake are included" in q("docs-epoch2-selection"), True),
    ("42,000 is a default", "42,000 GEN is a protocol default, not a guaranteed current network setting",
     lambda: "42,000 GEN is a protocol default, not a guaranteed current network setting" in q("docs-setup-default"), True),
    ("Epoch 0 top-ups immediate", "In epoch 0, top-ups take effect immediately.",
     lambda: "takes effect immediately" in q("docs-epoch0-topup"), True),
    ("Top up before epoch 2", "Reach the minimum before epoch 2",
     lambda: "before epoch 2" in q("docs-epoch2-topup-before"), True),
    ("Activation and unbonding",
     "deposits activate after the epoch +2 rule, and stake you withdraw is locked for 7 epochs before you can claim it (as of 5 December 2026)",
     lambda: "activate 2 epochs after joining" in q("staking-activation") and "locked for 7 epochs" in q("staking-unbonding"), True),
    ("Steward review time", "they aim to review within 24–48 hours when possible",
     lambda: "24-48 hours" in q("pts-steward-time"), True),
    ("Stewards count and roles",
     "shows 16 entries, with roles named Reviewer, Senior Reviewer, Staff and Admin",
     lambda: STW["entry_count"] == 16 and sorted(STW["roles_seen"]) == sorted(["Reviewer", "Senior Reviewer", "Staff", "Admin"]), True),
    ("Working groups use Discord roles", "the API lists every group's membership mode as `discord_role`",
     lambda: all(w["membership_mode"] == "discord_role" for w in WG.values()), False),
    ("FAQ validator minimum", "The minimum self-stake is 42,000 GEN (as of 5 December 2026;",
     lambda: "42,000 GEN" in q("staking-validator-min") and "governance can change" in q("staking-defaults"), True),
    ("FAQ question 42,000", "**Can I register with less than 42,000 GEN?**",
     lambda: "**42,000 GEN**" in q("docs-epoch0-minimums"), True),
    ("FAQ epoch 0 not enforced", "Yes, in epoch 0, because the minimum isn't enforced then.",
     lambda: "In epoch 0 these minimums are **not enforced**" in q("docs-epoch0-minimums"), True),
    ("FAQ active at 42,000",
     "It only joins the active set once its self-stake is at or above 42,000 GEN (as of 5 December 2026). Top up before epoch 2 to be in the first live set.",
     lambda: "at or above the minimum stake" in q("docs-epoch2-selection") and "before epoch 2" in q("docs-epoch2-topup-before")
     and "registered but inactive" in q("staking-below-min"), True),
    ("FAQ delegator minimum",
     "42 GEN per validator, counted as your total delegation to that validator (as of 5 December 2026). Delegations made in epoch 0 aren't checked against that minimum.",
     lambda: "42 GEN per validator (your total delegation to that validator)" in q("staking-delegator-min")
     and "not rechecked against the 42 GEN minimum" in q("staking-epoch0-delegations"), True),
    ("FAQ faucet",
     "Once every 7 days, 100 GEN per claim, and the wallet needs 0.1 ETH on Ethereum, L2s or Sepolia (as of 5 December 2026).",
     lambda: q("faucet-cooldown") == "once every 7 days" and q("faucet-amount") == "100 GEN per claim"
     and "0.1 ETH on Ethereum, L2s or Sepolia" in q("faucet-eth"), True),
    ("FAQ steward time", "Stewards aim for 24–48 hours when possible (as of 5 December 2026)",
     lambda: "24-48 hours" in q("pts-steward-time"), True),
    ("FAQ reCAPTCHA", "The token lasts 2 minutes (as of 5 December 2026).",
     lambda: "(2 minutes)" in q("pts-recaptcha-expiry"), True),
    ("Leaderboard list",
     "- **Validator**, ranked by total points\n- **Builder**, ranked by total points\n- **Validator Waitlist**, ranked by total points\n- **Validator Waitlist Graduation**, ranked by graduation date",
     lambda: [(x["name"], x["ranking_order"]) for x in LB] == [("Validator", "-total_points"), ("Builder", "-total_points"),
                                                               ("Validator Waitlist", "-total_points"),
                                                               ("Validator Waitlist Graduation", "-graduation_date")], True),
    ("Builders WG mission", "the Internet Court: Partner Demo Lab mission in section 6 is a Builders Working Group mission",
     lambda: "Builders Working Group mission" in q("mission-101-wg"), False),
]

for name, text, check, volatile in CLAIMS:
    pos = README.find(text)
    if pos < 0:
        record("claim: " + name, False, "text not found in README.md")
        continue
    try:
        ok = check()
    except Exception as e:  # noqa: BLE001
        ok, why = False, repr(e)
    else:
        why = "" if ok else "value does not match the snapshot/quote"
    if ok and volatile and not asof_near(pos):
        ok, why = False, "missing 'as of 5 December 2026' next to it"
    record("claim: " + name, ok, why)
    for m in re.finditer(re.escape(text), README):
        covered.append((m.start(), m.end()))


# ---------------------------------------------------------------- tables
def section(title):
    a = README.find(title)
    if a < 0:
        return None, None
    b = README.find("\n#", a + len(title))
    return a, (b if b >= 0 else len(README))


def rows(title, header_start):
    a, b = section(title)
    if a is None:
        return []
    out = []
    lines_pos = a
    for line in README[a:b].split("\n"):
        start = lines_pos
        lines_pos += len(line) + 1
        if not line.startswith("|") or line.startswith("|---") or line.startswith(header_start):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        out.append((cells, start, start + len(line)))
    return out


def table_check(label, title, header_start, fn, can_change=True):
    rs = rows(title, header_start)
    if not rs:
        record(f"table: {label}", False, "table not found")
        return []
    seen = []
    for cells, s, e in rs:
        try:
            ok, key = fn(cells)
        except Exception as ex:  # noqa: BLE001
            ok, key = False, repr(ex)
        if ok and can_change and not asof_near(s):
            ok, key = False, "missing 'as of 5 December 2026' before table"
        record(f"row: {label}: {cells[0]}", ok, "" if ok else str(key))
        covered.append((s, e))
        seen.append(key)
    return seen


def type_row(category):
    def fn(cells):
        name, i, rng, m, mx, sub = cells
        r = TYPES[int(i)]
        lo, hi = rng.split("–")
        mm = float(m.rstrip("×"))
        ok = (r["name"] == name and r["category"] == category and r["min_points"] == int(lo)
              and r["max_points"] == int(hi) and r["current_multiplier"] == mm
              and int(mx) == r["max_points"] * r["current_multiplier"]
              and r["is_submittable"] == (sub == "yes"))
        return ok, int(i)
    return fn


expected_in_tables = {i for i in TYPES if TYPES[i]["slug"] not in
                      ("clique-registration-test-builder", "clique-registration-test-community")}
listed = set()
for cat, title in (("validator", "### Validator types"), ("builder", "### Builder types"), ("community", "### Community types")):
    listed |= set(k for k in table_check(f"{cat} types", title, "| Type |", type_row(cat)) if isinstance(k, int))
record("tables cover every kept contribution type", listed == expected_in_tables,
       f"missing {sorted(expected_in_tables - listed)} extra {sorted(listed - expected_in_tables)}")


def social_row(cells):
    name, pts, cat = cells[0], cells[1], cells[2]
    r = ST[name]
    ok = r["points"] == int(pts) and r["category_slug"] == cat.lower()
    if name.startswith("Add GEN"):
        ok = ok and r["records_start"] is True
    return ok, name


seen = table_check("social tasks", "## 5. Social tasks", "| Task |", social_row)
record("social tasks table complete", sorted(seen) == sorted(ST), "")

MONTHS = {"December": 12}


def mission_row(cells):
    name, built, rng, limit, ends = cells
    m = MIS[name]
    ct = TYPES[m["contribution_type"]]
    tname, tcat = re.match(r"(.+) \((\w+)\)", built).groups()
    lo, hi = re.match(r"(\d+) to (\d+) base points", rng).groups()
    d, mon, y, hm = re.match(r"(\d+) (\w+) (\d{4}), (\d\d:\d\d)", ends).groups()
    iso = f"{y}-{MONTHS[mon]:02d}-{int(d):02d}T{hm}:00Z"
    lim = None if limit == "none set" else int(limit.split()[0])
    ok = (ct["name"] == tname and m["category"] == tcat.lower() == ct["category"] and m["min_points"] == int(lo)
          and m["max_points"] == int(hi) and m["max_submissions_per_user"] == lim and m["end_date"] == iso
          and m["is_active"])
    return ok, name


seen = table_check("missions", "## 6. Missions", "| Mission |", mission_row)
record("missions table complete", sorted(seen) == sorted(MIS), "")


def ev_row(cells):
    name, desc = cells
    e = EV[name]
    ok = True
    if "40-hex" in desc:
        ok = all("{40}" in p for p in e["url_patterns"])
    if name == "Other":
        ok = e["is_generic"] and e["url_patterns"] == []
    return ok, name


seen = table_check("evidence types", "### Evidence URL types", "| Evidence type |", ev_row)
record("evidence table complete", sorted(seen) == sorted(EV), "")

WEEKLY = {"Intelligent Contracts (Builder)": 52, "Projects (Builder)": 41, "Milestones (Builder)": 47}


def weekly_row(cells):
    i = WEEKLY[cells[0]]
    return TYPES[i]["max_submissions_per_user_per_week"] == int(cells[1]), cells[0]


table_check("weekly caps", "### Weekly caps", "| Type |", weekly_row)


def wg_row(cells):
    w = WG[cells[0]]
    return w["discord_role"]["name"] == cells[1].strip("`") and w["participant_count"] == int(cells[2]), cells[0]


seen = table_check("working groups", "### Working groups", "| Working group |", wg_row)
record("working groups table complete", sorted(seen) == sorted(WG), "")


# ---------------------------------------------------------------- observed section
OBS_HEAD = "## 14. From a validator's own experience (observed 2–5 December 2026)"
OBS_LABEL = "> **First-hand observation, not documentation.**"
oa, ob = section(OBS_HEAD)
obs = README[oa:ob] if oa is not None else ""
record("observed section present and labelled",
       oa is not None and obs.split("\n\n")[1].startswith(OBS_LABEL)
       and all(k in obs for k in ("**Manage wallets.**", "**Evidence URLs.**", "**Appeals.**",
                                  "**The \"Running node not confirmed\" banner.**", "**Support tickets.**"))
       and README.find(OBS_HEAD) < README.find("## 15. What this guide doesn't cover yet"), "")


# ---------------------------------------------------------------- number sweep
def masked_spans(text):
    spans = []
    for pat in (r"```.*?```", r"`[^`\n]*`", r"\]\([^)]*\)", r"<https?://[^>]*>", r"https?://[^\s)>\]]+",
                r"(?i)5 December 2026", r"2–5 December 2026", r"between 2 and 5 December 2026", r"(?m)^#+ \d+\.", r"(?m)^\d+\. ", r"(?i)sections? \d+", r"\d+\. \[",
                r"N/N"):
        for m in re.finditer(pat, text, flags=re.S):
            spans.append((m.start(), m.end()))
    return spans


mask = masked_spans(README) + covered
loose = []
for m in re.finditer(r"(?<![\w.])\d+(?:,\d{3})*(?:\.\d+)?(?![\w])", README):
    if not any(a <= m.start() and m.end() <= b for a, b in mask):
        line = README.count("\n", 0, m.start()) + 1
        loose.append(f"line {line}: {m.group()}")
record("no unchecked numbers in README.md", not loose, "; ".join(loose))


# ---------------------------------------------------------------- manifest
man = os.path.join(HERE, "MANIFEST.sha256")
if os.path.exists(man):
    bad = []
    listed_files = set()
    for line in open(man, encoding="utf-8"):
        if not line.strip() or line.startswith("#"):
            continue
        h, p = line.split(None, 1)
        p = p.strip()
        listed_files.add(p)
        fp = os.path.join(HERE, p)
        if not os.path.exists(fp) or hashlib.sha256(open(fp, "rb").read()).hexdigest() != h:
            bad.append(p)
    actual = set()
    for root, dirs, files in os.walk(HERE):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for fn in files:
            rel = "./" + os.path.relpath(os.path.join(root, fn), HERE)
            if rel != "./MANIFEST.sha256":
                actual.add(rel)
    record("MANIFEST.sha256 matches", not bad and listed_files == actual,
           f"bad {bad} unlisted {sorted(actual - listed_files)} missing {sorted(listed_files - actual)}")
else:
    record("MANIFEST.sha256 matches", False, "MANIFEST.sha256 not found")


# ---------------------------------------------------------------- pinned docs (optional)
ap = argparse.ArgumentParser()
ap.add_argument("--docs", help="genlayerlabs/genlayer-docs checkout at the pinned commit")
args = ap.parse_args()
if args.docs:
    for qd in SRC.values():
        if qd["kind"] != "pinned_file":
            continue
        path = qd["source"].split(":", 1)[1]
        fp = os.path.join(args.docs, path)
        ok = os.path.exists(fp)
        if ok:
            raw = open(fp, "rb").read()
            ok = hashlib.sha256(raw).hexdigest() == qd["sha256"] and qd["quote"] in raw.decode("utf-8")
        record("pinned quote: " + qd["id"], ok, "" if ok else "hash or quote mismatch")


# ---------------------------------------------------------------- report
fails = [r for r in results if not r[1]]
for name, ok, detail in results:
    if not ok:
        print(f"FAIL  {name}  {detail}")
passed = len(results) - len(fails)
print(f"{passed}/{len(results)} checks passed")
sys.exit(0 if not fails else 1)
