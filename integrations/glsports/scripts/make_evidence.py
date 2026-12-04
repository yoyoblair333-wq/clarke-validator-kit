#!/usr/bin/env python3
"""Render docs/LIVE_EVIDENCE.md from docs/live/run.json (the live run) and tests/captured.json (the probes)."""
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = json.load(open(os.path.join(ROOT, "docs", "live", "run.json")))
CAP = json.load(open(os.path.join(ROOT, "tests", "captured.json")))
EX = "https://explorer-studio.genlayer.com"
GEN = 10 ** 18

WHAT = {
    "deploy_fan_pool": "Deploy `contracts/fan_pool.py`",
    "create_pool_wc_final": "World Cup final 2022 (Argentina v France): sponsor opens a free pool, locks 1 GEN",
    "pick_wc_final_fan1": "fan 1 picks Argentina (`home`)",
    "pick_wc_final_fan2": "fan 2 picks France (`away`)",
    "create_pool_belgium_2024": "F1 Belgian GP 2024: sponsor opens a free pool, locks 1 GEN",
    "pick_belgium_2024_fan1": "fan 1 picks car 63 (Russell, first across the line)",
    "pick_belgium_2024_fan2": "fan 2 picks car 44 (Hamilton)",
    "create_pool_mlb_postponed": "MLB Brewers at Mets (rained out 28 Mar 2024, played 29 Mar): free pool, play by 31 Mar",
    "pick_mlb_postponed_fan1": "fan 1 picks the Brewers (`away`)",
    "pick_mlb_postponed_fan2": "fan 2 picks the Mets (`home`)",
    "create_pool_nhl_overtime": "NHL Arizona at Vancouver, 10 Apr 2024: free pool",
    "pick_nhl_overtime_fan1": "fan 1 picks Vancouver (`home`)",
    "create_pool_dota_ti2023": "Dota 2, TI 2023 grand final game: free pool, `min_sources` 1 (one source)",
    "pick_dota_ti2023_fan2": "fan 2 picks Team Spirit (team id 7119388)",
    "create_pool_wc_wrong_id": "World Cup final with a WRONG TheSportsDB id (another match's): free pool",
    "create_bonus_nhl_shootout": "Sponsorship bonus: 1 GEN to the athlete account if the Rangers win (NYI at NYR, 13 Apr 2024)",
    "settle_nhl_shootout": "Settle the Rangers bonus",
    "create_bonus_las_vegas_2025": "Sponsorship bonus: 1 GEN to the athlete account if car 4 (Norris) wins Las Vegas 2025",
    "settle_las_vegas_2025": "Settle the Norris bonus",
    "create_bonus_mlb_played_too_late": "Sponsorship bonus on the Brewers, but the game must be played by 28 Mar 2024",
    "settle_mlb_played_too_late": "Settle it (the game was played on 29 Mar)",
    "record_result_f1_too_early_refused": "Read Las Vegas 2025 again, claiming a start 1 h ago. Meant as a refusal, but the result was already stored as final (#19), so it is served from storage: no web request, no margin check (see #31 for the refusal)",
    "record_result_nhl_too_early_refused": "Read an NHL game that was never read (Canadiens at Senators, 13 Apr 2024), claiming a start 1 h ago. Must be refused before any request",
    "settle_wc_final": "Settle the World Cup final pool",
    "settle_belgium_2024": "Settle the Belgian GP pool",
    "settle_mlb_postponed": "Settle the Brewers at Mets pool",
    "settle_nhl_overtime": "Settle the Arizona at Vancouver pool",
    "settle_dota_ti2023": "Settle the TI 2023 pool",
    "settle_wc_wrong_id": "Settle the wrong-id pool. Must be refused: the sources disagree",
    "settle_wc_final_again_refused": "Settle the World Cup pool again. Must be refused",
    "void_wc_wrong_id": "Void the unsettleable wrong-id pool after `void_after`: bonus back to the sponsor",
}
ROLE = {"glsports_sponsor": "sponsor", "glsports_fan1": "fan 1", "glsports_fan2": "fan 2"}


def votes(s):
    v = s.get("votes") or []
    return f"{v.count('agree')} agree, {v.count('disagree')} disagree, {v.count('idle')} idle"


def outcome(s):
    if s.get("execution") != "SUCCESS":
        err = s.get("error", "")
        try:
            e = json.loads(err)
            pl = e.get("payload") if isinstance(e, dict) else None
            err = pl if isinstance(pl, str) else (pl.get("message") if isinstance(pl, dict) else None) or err
        except Exception:
            pass
        i = err.find("[EXPECTED]")
        return "rolled back: `" + (err[i:] if i >= 0 else err)[:700].replace("|", "/").replace("`", "'") + "`"
    r = s.get("returned")
    if r is None:
        return "returned `null`"
    try:
        d = json.loads(r)
    except Exception:
        return f"returned `{r[:400]}`"
    if isinstance(d, dict) and "state" in d and "kind" in d:
        parts = [f"state `{d['state']}`"]
        for k in ("outcome", "paid_to", "void_reason", "winners", "share"):
            if k in d:
                parts.append(f"{k} `{json.dumps(d[k])}`")
        if "result" in d:
            parts.append("result `" + json.dumps(d["result"], sort_keys=True) + "`")
        return ", ".join(parts)
    return f"returned `{json.dumps(d)[:500]}`"


def args(s):
    if "method" not in s:
        return "deploy"
    a = ", ".join(json.dumps(x) for x in s["args"])
    v = f" with value {s['value']} ({s['value'] / GEN:g} GEN)" if s.get("value") else ""
    return f"`{s['method']}({a})`{v}"


def main():
    st = RUN["steps"]
    dep = st[0]
    lines = ["# glsports live evidence: FanPool on GenLayer studionet", "",
             f"Network: GenLayer studionet. Contract (FanPool): [`{dep['address']}`]({EX}/address/{dep['address']}).",
             "Accounts (all throw-away): sponsor `{}`, fan 1 `{}`, fan 2 `{}`, athlete `{}` (never funded).".format(
                 RUN["glsports_sponsor"], RUN["glsports_fan1"], RUN["glsports_fan2"], RUN["glsports_athlete"]),
             f"Run on {st[0]['at'][:10]} (UTC) with `scripts/live_run.py`, first transaction at {st[0]['at']}, last at {st[-1]['at']}. "
             "Raw record: [live/run.json](live/run.json).",
             f"SHA-256 of the deployed source, equal to `contracts/fan_pool.py` in this folder: `{dep['source_sha256']}`.", ""]
    src = open(os.path.join(ROOT, "contracts", "fan_pool.py")).read()
    assert hashlib.sha256(src.encode()).hexdigest() == dep["source_sha256"], "contracts/fan_pool.py changed since the run"
    ok = [s for s in st if s.get("execution") == "SUCCESS"]
    rb = [i + 1 for i, s in enumerate(st) if s.get("execution") != "SUCCESS"]
    results = sorted({s["result"] for s in st})
    dis = sum((s.get("votes") or []).count("disagree") for s in st)
    lines += [f"**{len(st)} transactions, decided {', '.join('`' + r + '`' for r in results)}, with {dis} disagreeing vote(s) in total.** "
              f"{len(ok)} executed successfully and {len(rb)} rolled back with the contract's own `[EXPECTED]` error "
              f"(#{', #'.join(map(str, rb))}), each of them an intended refusal.",
              "During these transactions each validator fetched ESPN, TheSportsDB, NHL.com, the MLB Stats API, Jolpica, "
              "OpenF1 and OpenDota itself; nothing was mocked.", "", "## Transactions", "",
              "| # | What was asked | From | Method and arguments | Consensus | Outcome | Transaction |",
              "|---|---|---|---|---|---|---|"]
    for i, s in enumerate(st, 1):
        lines.append(f"| {i} | {WHAT.get(s['name'], s['name'])} | {ROLE.get(s['from'], s['from'])} | {args(s)} | "
                     f"{s['result']} ({votes(s)}) | {outcome(s)} | [`{s['tx'][:10]}…`]({EX}/tx/{s['tx']}) |")
    lines += ["", "\"Idle\" is the vote label the network reported for the remaining validators; we read it as \"had not voted "
              "when the transaction was decided\", which is our interpretation and not something the receipt states.",
              "The one disagreeing vote was on #19 (Las Vegas 2025): three validators agreed with the leader's reading and one did "
              "not. The receipt does not say why; a validator that could not reach a source (OpenF1 and Jolpica are rate-limited) "
              "would produce `{}` and disagree, which is the intended behaviour. The majority result equals the reading from the "
              "captured answers in `tests/` (winner 1, DSQ [4, 81]).",
              "#22 was meant as a margin refusal but was served from storage, because #19 had already stored that result as final "
              "(a stored final result is reused without a new read or a margin check); #31 is the refusal, on an event never read.", "",
              "## Results stored on chain (read back with `result(spec)`)", "", "| Spec | Stored result |", "|---|---|"]
    for r in RUN["reads"]:
        if r["method"] == "result":
            lines.append(f"| `{r['args'][0]}` | `{json.dumps(r['value'], sort_keys=True)}` |")
    lines += ["", "## The GEN moved", "", "Balances read with `genlayer-py` `get_balance`. The sponsor and the two fans were funded "
              "with 100 GEN by studionet's faucet call at the start; the athlete account was never funded. The rows up to \"end\" "
              "were read as soon as transactions were decided; payouts and fee refunds land when transactions finalize, so the "
              "last row, read after the run, is the one to reconcile: the sponsor paid out 5 GEN (to fan 1 for the World Cup and "
              "Brewers pools, to fan 2 for the Belgian GP and TI pools, 1 to the athlete for the Rangers shootout) and got back "
              "the other 4 (Norris disqualified, Brewers bonus played too late, nobody picked Arizona, wrong-id pool voided): "
              "100 - 5 = 95 GEN, less 0.0022 GEN of fees. Each fan ends at 102 GEN less pick fees; the athlete at exactly 1 GEN.", "",
              "| When | At (UTC) | Sponsor (wei) | Fan 1 (wei) | Fan 2 (wei) | Athlete (wei) |", "|---|---|---|---|---|---|"]
    for b in RUN["balances"]:
        lines.append(f"| {b['label'].replace('_', ' ')} | {b['at']} | " + " | ".join(
            f"{b[k]} ({b[k] / GEN:.6f} GEN)" if isinstance(b[k], int) else str(b[k])
            for k in ("glsports_sponsor", "glsports_fan1", "glsports_fan2", "glsports_athlete")) + " |")
    lines += ["", "## Source probes (before the run)", "",
              f"Probe contract (`docs/live/probe_contract.py`): [`{CAP['probe_contract']}`]({EX}/address/{CAP['probe_contract']}), "
              f"deployed in [`{CAP['probe_deploy_tx'][:10]}…`]({EX}/tx/{CAP['probe_deploy_tx']}). Each probe transaction made every "
              "validator fetch a list of URLs with `gl.nondet.web.get`; status, length, SHA-256 and body were stored on chain and "
              "copied to `tests/captured.json`.", "", "| Probe | Transaction | Consensus | Answers |", "|---|---|---|---|"]
    for p in CAP["probes"]:
        ks = ", ".join(f"`{k}` {CAP['answers'][k].get('status')}" for k in p["keys"])
        lines.append(f"| {p['batch']} | [`{p['tx'][:10]}…`]({EX}/tx/{p['tx']}) | {p['result']} | {ks} |")
    lines.append("")
    open(os.path.join(ROOT, "docs", "LIVE_EVIDENCE.md"), "w").write("\n".join(lines))
    print("wrote docs/LIVE_EVIDENCE.md", len(st), "steps")


if __name__ == "__main__":
    main()
