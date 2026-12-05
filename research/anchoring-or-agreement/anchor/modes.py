"""Label every atlas transaction with the equivalence mode its validators ran under.

The question is whether a validator's MODEL reads the leader's output before it votes:

  comparative       gl.eq_principle.prompt_comparative: the validator re-runs the task, then its model is shown
                    the leader's output and its own and asked whether they are equivalent   (model SEES leader)
  noncomparative    gl.eq_principle.prompt_non_comparative: the validator's model is shown the input and the
                    leader's output and asked whether the output meets the criteria          (model SEES leader)
  blind             strict_eq, or run_nondet / run_nondet_unsafe whose validator re-runs the task and compares
                    in code: the validator's model never reads the leader's text             (model BLIND)
  controlled_leader comparator-greyboxing: the leader function returns a supplied text unchanged, so the
                    leader's model family cannot shape the output (placebo; expected OR ~ 1)
  scripted          votes decided by the contract itself (random or always-false validators): excluded
  unclassified      the contract runs several modes and no log says which one a transaction used: excluded

Sources, in order: the equivalence benchmark's per-transaction log (principle assigned by design), the
greybox league's per-defence configuration, the comparator study's run log, the fee study's per-call log,
and, for every other study, a scan of its contract source (data/inputs/source_scan.json) plus the manual
reading summarised in STUDY_RULES below. No vote is read here.

    python3 -m anchor.modes   -> data/modes.csv.gz, data/mode_inventory.json
"""
import csv
import gzip
import io
import json
import os
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INP = os.path.join(ROOT, "data", "inputs")
DATA = os.path.join(ROOT, "data")

EQB = {"strict": "blind", "strict_canonical": "blind", "custom": "blind",
       "comparative": "comparative", "noncomparative": "noncomparative"}
LEAGUE = {"strict_eq": "blind", "verdict_rerun": "blind", "leader_recheck": "blind",
          "prompt_comparative": "comparative", "non_comparative": "noncomparative"}

# Studies whose contracts contain no prompt_comparative / prompt_non_comparative call (source_scan.json) and
# whose validator functions were read by hand: each re-runs the task on the validator's own node and compares
# the leader's record with its own in code. llm = whether the task itself calls a model.
STUDY_RULES = {
    "research/multilingual-consensus": ("blind", True, "mlc_judge.py: validator re-decides and compares outcome in code"),
    "research/judge-bias-replication": ("blind", True, "bias_judge.py: strict_eq on the winner label"),
    "research/jury-vs-single": ("blind", True, "jury_judge.py: strict_eq on the yes/no label"),
    "research/prediction-market-resolution": ("blind", True, "market_resolver.py: run_nondet_unsafe, pmr_agree compares fields in code"),
    "integrations/sealedbench": ("blind", True, "sealed_bench.py: run_nondet_unsafe, sb_agree in code"),
    "integrations/x402court": ("blind", True, "refund_court.py: glshield gls_agree in code"),
    "research/greyboxing-contracts": ("blind", True, "claim_check_*.py: validator compares its own status with the leader's"),
    "tools/glmorph": ("blind", True, "subjects: strict_eq label / strict_canonical day count / pg_agree in code"),
    "research/adversarial": ("blind", True, "patched oracle packs: glshield gls_agree in code"),
    "integrations/gledgar": ("blind", False, "edgar_covenants.py: calldata == read() (web data, no model)"),
    "integrations/glevm": ("blind", False, "cross_chain_escrow.py: calldata == read() (chain data, no model)"),
    "integrations/glgit": ("blind", False, "repo_facts.py: calldata == read() (web data, no model)"),
    "integrations/glfx": ("blind", False, "fx_oracle.py: calldata == read() (web data, no model)"),
    "research/gas-simulator-scenarios": ("scripted", False, "fee_lab.py: validators vote by os.urandom or fixed rules"),
}
# Studies where the scan found a sighted call that the transactions here never reach (read by hand).
SCAN_REVIEWED = {"tools/glmorph": "subjects/eq_bench.py is called only as extract(text, 'strict_canonical')"}
FEE_SCRIPTED = {"disagree", "appeal_disagree"}
FEE_LLM = {"llm_one", "llm_multi"}


def lc(x):
    return (x or "").lower()


def load_logs():
    eqb = {}
    for name in ("eqbench_runs.jsonl", "eqbench_pilot_runs.jsonl"):
        p = os.path.join(INP, name)
        for line in open(p):
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("tx") and r.get("principle"):
                eqb[lc(r["tx"])] = {"principle": r["principle"], "task": r.get("task", ""),
                                    "item": r.get("item", ""), "contract": lc(r.get("contract"))}
    lg = json.load(open(os.path.join(INP, "league_season1.json")))
    ep = {k: v["config"]["ep"] for k, v in lg["contracts"].items()}
    league = {lc(v["tx"]): {"ep": ep[v["entry"]], "entry": v["entry"], "item": v["item"],
                            "contract": lc(lg["contracts"][v["entry"]]["address"])}
              for v in lg["txs"].values() if v.get("tx")}
    cmp_ = json.load(open(os.path.join(INP, "comparator_run.json")))
    comparator = {lc(v["tx"]): {"mode": v["mode"], "case": v["case"]} for v in cmp_["txs"].values() if v.get("tx")}
    fee = {}
    for line in open(os.path.join(INP, "fee_runs.jsonl")):
        r = json.loads(line)
        if r.get("tx"):
            fee[lc(r["tx"])] = r.get("type", "")
    return eqb, league, comparator, fee


def classify(tx_rows):
    """tx_rows: atlas_tx dicts -> {hash: {mode, llm, item, contract, source}}"""
    eqb, league, comparator, fee = load_logs()
    scan = json.load(open(os.path.join(INP, "source_scan.json")))["studies"]
    out = {}
    for t in tx_rows:
        h, study, contract = lc(t["hash"]), t["origin_study"], lc(t["contract"])
        rec = {"mode": "unclassified", "llm": "", "item": "", "contract": contract, "source": ""}
        if h in eqb:
            e = eqb[h]
            m = EQB[e["principle"]]
            rec.update(mode=m, item="eqb:" + e["task"] + "|" + e["item"], contract=e["contract"] or contract,
                       llm=str(not (e["task"] == "price" and m == "blind")),
                       source="equivalence-benchmark log: " + e["principle"])
        elif h in league:
            g = league[h]
            rec.update(mode=LEAGUE[g["ep"]], item="league:" + g["item"], contract=g["contract"], llm="True",
                       source="greybox-league config: " + g["entry"] + " ep=" + g["ep"])
        elif h in comparator:
            c = comparator[h]
            rec.update(mode="controlled_leader", item="cmp:" + c["case"], llm="True",
                       source="comparator-greyboxing log: fixed leader output, " + c["mode"])
        elif study == "research/fee-estimate-accuracy":
            f = fee.get(h, "")
            if f in FEE_SCRIPTED:
                rec.update(mode="scripted", llm="False", source="fee log: " + f)
            elif f:
                rec.update(mode="blind", llm=str(f in FEE_LLM), source="fee log: " + f + " (strict_eq)")
            else:
                rec.update(source="fee study, call not in log")
        elif study in STUDY_RULES:
            m, llm, why = STUDY_RULES[study]
            sighted = scan.get(study, {}).get("sighted_calls", {})
            if m == "blind" and sighted and study not in SCAN_REVIEWED:
                rec.update(source="source scan found a sighted call; not classified")
            else:
                rec.update(mode=m, llm=str(llm), source=why)
        elif study == "research/equivalence-benchmark":
            rec.update(source="eq-bench transaction not in the per-run log")
        else:
            rec.update(source="no rule for " + study)
        if not rec["contract"]:
            rec["contract"] = study + ":?"
        out[h] = rec
    return out


def load_tx():
    with gzip.open(os.path.join(INP, "atlas_tx.csv.gz"), "rt") as f:
        return list(csv.DictReader(f))


def main():
    tx = load_tx()
    modes = classify(tx)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["hash", "mode", "llm", "item", "contract", "source"])
    for h in sorted(modes):
        r = modes[h]
        w.writerow([h, r["mode"], r["llm"], r["item"], r["contract"], r["source"]])
    path = os.path.join(DATA, "modes.csv.gz")
    # The file was hashed into data/prereg.json; keep it byte-identical when the labels are unchanged.
    if os.path.exists(path):
        with gzip.open(path, "rt", newline="") as f:
            same = f.read() == buf.getvalue()
        if not same:
            raise SystemExit("mode labels differ from the pre-registered data/modes.csv.gz")
    else:
        with gzip.GzipFile(path, "wb", mtime=0) as f:
            f.write(buf.getvalue().encode())
    inv = Counter(r["mode"] for r in modes.values())
    json.dump({"transactions": len(modes), "by_mode": dict(sorted(inv.items()))},
              open(os.path.join(DATA, "mode_inventory.json"), "w"), indent=1)
    print(dict(inv))


if __name__ == "__main__":
    main()
