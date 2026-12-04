#!/usr/bin/env python3
"""Render docs/live/run.json (written by scripts/live_run.py) as docs/LIVE_EVIDENCE.md."""
import hashlib, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = json.load(open(os.path.join(ROOT, "docs", "live", "run.json")))
EX = "https://explorer-studio.genlayer.com"

WHAT = {
    "deploy_reserve_covenant": "Deploy `contracts/reserve_covenant.py`",
    "watch_tether_1to1_120d": "Tether USDT: reserves >= liabilities (10000 bps), report <= 120 days old",
    "refresh_tether_1to1_120d": "Read Tether's current quarterly figures and judge rule 1 (expected: ok)",
    "watch_tether_105pct_120d": "Tether USDT: a stricter rule, 10500 bps",
    "refresh_tether_105pct_120d": "Same report, judged against 10500 bps (expected: under_collateralised)",
    "watch_tether_1to1_60d": "Tether USDT: 10000 bps, report <= 60 days old",
    "refresh_tether_1to1_60d": "Same report, judged on age (expected: stale, 30 Sep is 65 days back)",
    "index_tether_attestations": "Store Tether's own index of signed attestation reports",
    "audit_tether_2026q3": "Audit the 30 Sep 2026 quarter by date (it is the quarter on the page)",
    "audit_tether_2026q2_pdf_only": "Audit the 30 Jun 2026 quarter (figures exist only in an encrypted PDF: expected to revert, nothing stored)",
    "watch_ustb_1to1_3d": "Superstate USTB: AUM >= shares x NAV, row <= 3 days old",
    "refresh_ustb_1to1_3d": "Read the newest settled daily NAV row (expected: ok)",
    "audit_ustb_2026_11_30": "Audit USTB's 30 Nov 2026 row (4 days old: stale under this 3-day rule)",
    "audit_ustb_2025_12_31": "Audit USTB's 31 Dec 2025 row (a year back: expected stale under the 3-day rule)",
    "watch_uscc_1to1_7d": "Superstate USCC: AUM >= shares x NAV, row <= 7 days old",
    "refresh_uscc_1to1_7d": "Read USCC's newest settled row (expected: ok)",
    "watch_usyc_99_9pct_3d": "Hashnote USYC: balance >= 99.9% of supply x price, round <= 3 days old",
    "refresh_usyc_99_9pct_3d": "Read the newest settled round (expected: ok)",
    "audit_usyc_2026_11_16": "Audit USYC's round of 16 Nov 2026 (18 days old: stale under this 3-day rule)",
    "audit_usyc_2026_11_26_holiday": "Audit 26 Nov 2026, US Thanksgiving: no round was published (expected: found False, not stored)",
    "audit_usyc_2026_09_01_aged_out": "Audit 1 Sep 2026, older than the feed's rolling window (expected to revert: unknown, never 'no report')",
    "watch_tusd_1to1_1d": "TrueUSD live attestation: reserves >= supply, snapshot <= 1 day old",
    "refresh_tusd_1to1_1d": "Read the live snapshot (expected: ok)",
    "watch_tusd_102pct_1d": "TrueUSD: a stricter rule, 10200 bps",
    "refresh_tusd_102pct_1d": "Same feed against 10200 bps (expected: under_collateralised)",
}


NOTES = [
    "* **Pass, fail and stale on one attested report.** The same Tether figures (30 Sep 2026: assets 191,451,091,374 USD, liabilities 183,496,460,904 USD, 10,434 bps) were judged `ok` under 10000 bps / 120 days, `under_collateralised` under 10500 bps and `stale` under a 60-day limit (the report is 65 days old). Other contracts read the three verdicts as `is_healthy` true, false, false.",
    "* **The figures match the signed report.** BDO's 30 Sep 2026 PDF, fetched through GenVM in a separate probe (`docs/live/pdf_probe.json`) and decrypted offline, states reserves of US$ 191,451,091,374 and liabilities of US$ 183,496,460,904.",
    "* **The fund figures match the captured feeds.** USTB's agreed 2 Dec 2026 row (AUM 659,362,543.44 USD) and USYC's round 565 (balance 2,233,211,844.692611 USD) are the values in the payloads captured earlier the same day through GenVM (`tests/fixtures/`).",
    "* **Unknown is never \"no\".** Asking for Tether's 30 Jun 2026 quarter (PDF-only) and for USYC on 1 Sep 2026 (out of the feed's 45-round window) both rolled back, with every validator agreeing, and nothing was stored. US Thanksgiving (26 Nov 2026), a day inside the window with no round, came back as a real `found: false`.",
    "* **Live feed, moving timestamp.** TrueUSD's feed rewrites `updatedAt` every couple of minutes; the two TrueUSD refreshes, about a minute apart, both agreed on the same totals (501,928,900.88 USD of reserves for 494,515,082.75 TUSD, 10,150 bps).",
    "* **Not shown live:** a half-updated or inconsistent issuer page, a bot wall during a refresh, and validators that see different totals. No source misbehaved during the run, so those paths are covered by the unit tests only (`tests/test_glrwa.py`, with real payloads edited by one figure).",
    "* Earlier in the day, two probe transactions captured the payloads used by the tests ([live/probe.json](live/probe.json), results without bodies in [live/probe_results.json](live/probe_results.json)), and one PDF probe transaction fetched two Tether reports ([live/pdf_probe.json](live/pdf_probe.json)).",
    "* Studionet is a test network run by GenLayer. This is not a mainnet or Bradbury/Asimov testnet deployment. Figures are reported as each issuer published them; nothing here is investment advice.",
]


def votes(s):
    v = s.get("votes") or []
    return f"{v.count('agree')} agree, {v.count('disagree')} disagree, {v.count('idle')} idle"


def outcome(s):
    if s["name"].startswith("deploy"):
        return "deployed"
    if s.get("execution") != "SUCCESS":
        e = s.get("error", "")
        i = e.find("[EXPECTED]")
        return "rolled back: `" + (e[i:].split("\\n")[0].rstrip('"}').strip() if i >= 0 else e[:160]) + "`"
    r = s.get("returned", "")
    try:
        d = json.loads(r.replace("'", '"').replace("True", "true").replace("False", "false"))
    except Exception:                       # return value cut at 1,500 chars in run.json: use the read made right after
        read = {"refresh_": "covenant_", "index_tether_attestations": "attestation_index_tether"}
        name = next((v + s["name"][len(k):] if k.endswith("_") else v for k, v in read.items() if s["name"].startswith(k)), "")
        d = next((x["value"] for x in RUN["reads"] if x["name"] == name), None)
        if d is None:
            return "returned `" + r[:200] + "`"
    if isinstance(d, dict) and "state" in d:
        ev = d.get("evidence", {})
        bits = [f"state **{d['state']}**", f"coverage {d['coverage_bps']} bps", f"report {d['report_date']}",
                f"age {d['age_days']} d"]
        if "round" in ev:
            bits.append(f"round {ev['round']}")
        if ev.get("attestor"):
            bits.append("attestor " + ev["attestor"])
        return ", ".join(bits)
    if isinstance(d, dict) and "reports" in d:
        return f"{len(d['reports'])} reports stored, {d['reports'][0]['report_date']} to {d['reports'][-1]['report_date']}"
    return "returned `" + json.dumps(d)[:200] + "`"


def main():
    steps = RUN["steps"]
    src = open(os.path.join(ROOT, "contracts", "reserve_covenant.py")).read()
    sha = hashlib.sha256(src.encode()).hexdigest()
    dep = steps[0]
    addr = dep["address"]
    ok = sum(1 for s in steps if s.get("execution") == "SUCCESS")
    agree = sum(1 for s in steps if s["result"] == "MAJORITY_AGREE")
    dis = sum(s.get("votes", []).count("disagree") for s in steps)
    L = [f"# glrwa live evidence: ReserveCovenant on GenLayer studionet", "",
         f"Network: GenLayer studionet. Contract (ReserveCovenant): [`{addr}`]({EX}/address/{addr}). Sender: `{RUN['sender']}`.",
         f"Run on {dep['at'][:10]} (UTC) with `scripts/live_run.py`, first transaction at {steps[0]['at']}, last at {steps[-1]['at']}. Raw record: [live/run.json](live/run.json).",
         f"SHA-256 of the deployed source: `{dep.get('source_sha256')}` (the current `contracts/reserve_covenant.py` hashes to `{sha}`"
         + (", identical)." if sha == dep.get("source_sha256") else "; differs, see git history)."), "",
         f"{len(steps)} transactions. {agree} were decided `MAJORITY_AGREE`; validators cast {dis} `disagree` votes in total. "
         f"{ok} executed successfully and {len(steps) - ok} rolled back; every roll-back is one the run asked for (see the table).",
         "During these transactions each validator fetched the issuers' public endpoints itself; nothing was mocked. "
         "Amounts are in the issuer's own unit (USD here) as published, x1e6 in the raw record.", "",
         "## Transactions", "", "| # | What was asked | Method and arguments | Consensus | Outcome | Transaction |", "|---|---|---|---|---|---|"]
    for i, s in enumerate(steps, 1):
        call = "deploy" if s["name"].startswith("deploy") else f"`{s['method']}({', '.join(json.dumps(a) for a in s['args'])})`"
        L.append(f"| {i} | {WHAT.get(s['name'], s['name'])} | {call} | {s['result']} ({votes(s)}) | {outcome(s)} | "
                 f"[`{s['tx'][:10]}…`]({EX}/tx/{s['tx']}) |")
    L += ["", "\"Idle\" is the vote label the network reported for the remaining validators; we read it as \"had not voted when the transaction was decided\", which is our interpretation and not something the receipt states.", "",
          "## Reads after the writes", "", "| Read | Value |", "|---|---|"]
    for r in RUN["reads"]:
        v = r["value"]
        if isinstance(v, dict) and "evidence" in v:
            ev = v["evidence"]
            v = {k: v[k] for k in ("state", "coverage_bps", "report_date", "age_days", "checked_at")}
            v.update({k: ev[k] for k in ("reserves_micro", "liabilities_micro", "supply_micro", "attestor") if k in ev})
        elif isinstance(v, dict) and "reports" in v:
            v = {"found": v["found"], "reports": len(v["reports"]), "newest": v["reports"][-1]}
        L.append(f"| `{r['method']}({', '.join(json.dumps(a) for a in r['args'])})` | `{json.dumps(v)[:400]}` |")
    L += ["", "## What this run shows, and what it does not", "", *NOTES]
    L += ["", "## Full transaction hashes", ""] + [f"{i}. `{s['tx']}`" for i, s in enumerate(steps, 1)]
    open(os.path.join(ROOT, "docs", "LIVE_EVIDENCE.md"), "w").write("\n".join(L) + "\n")
    print("wrote docs/LIVE_EVIDENCE.md", len(steps), "steps")


if __name__ == "__main__":
    main()
