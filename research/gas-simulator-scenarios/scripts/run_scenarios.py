#!/usr/bin/env python3
"""Produce each fee-simulator scenario on GenLayer studionet with FeeLab and record it.

    python scripts/run_scenarios.py deploy   # deploy the two FeeLab instances (once)
    python scripts/run_scenarios.py fast     # agree / disagree / rotations / appeals
    python scripts/run_scenarios.py slow     # leader and validator timeouts (10 min each)
    python scripts/run_scenarios.py split    # no majority: agree / disagree / timeout mix (10 min each)

`fast` and `slow` use separate contract instances because studionet processes one contract's
transactions in order: a stalled transaction would hold up every later one on the same contract.
Resumable: a scenario whose data/scenarios/<name>.json exists is skipped. Every transaction is
saved in full (eth_getTransactionByHash) to data/raw/<name>.json.
Needs genlayer-py >= 0.19. The throw-away key is kept outside the repository and never printed.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lab import Lab, ROOT, get_tx, now  # noqa: E402

from eth_account import Account  # noqa: E402

SRC = os.path.join(ROOT, "contracts", "fee_lab.py")
FINAL = ("FINALIZED", "CANCELED")
DECIDED = ("ACCEPTED", "UNDETERMINED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT")


def flag_address(lab, key):
    """A fresh address whose balance parity is the experiment's switch (no key needed)."""
    a = lab.runs.setdefault("switches", {})
    if key not in a:
        a[key] = Account.create().address
        lab.save()
    return a[key]


def plain(lab, name, contract, fn, args, fees, meta, retries=1, accept=None):
    """Send, wait for finality, record. With `accept`, retry until the outcome qualifies; every
    try is recorded as <name>_tryN and data/scenarios/<name>.json then points at the qualifying one."""
    if lab.done(name):
        return
    for i in range(retries):
        nm = name if retries == 1 else f"{name}_try{i + 1}"
        tx = None
        if lab.done(nm):
            tx = get_tx(lab.done(nm)["tx"])
        else:
            h = lab.send(contract, fn, args, fees)
            lab.wait(h, FINAL, timeout=3000)
            tx = lab.record(nm, h, {**meta, "method": fn, "args": args, "attempt": i + 1})
        if retries == 1:
            return
        if accept is None or accept(tx):
            lab.point(name, nm, tx["hash"], meta)
            return
    lab.point(name, None, None, {**meta, "note": f"no qualifying outcome in {retries} tries (all tries recorded)"})
    print(f"{name}: no qualifying outcome in {retries} tries (all tries recorded)", flush=True)


def appealed(lab, name, contract, fn, args, meta, before_appeal=None, rotations=(0, 0), retries=6):
    """Send with one funded appeal round, appeal inside the ~30 s window, record.
    Every try is recorded as <name>_tryN; data/scenarios/<name>.json points at the first try
    whose appeal was admitted (the window can be missed when the RPC is slow)."""
    if lab.done(name):
        return
    for i in range(retries):
        nm = f"{name}_try{i + 1}"
        if lab.done(nm):
            prev = lab.done(nm)
            if str(prev.get("appeal", "")).startswith("submitted"):
                lab.point(name, nm, prev["tx"], meta)
                return
            continue
        if before_appeal:
            before_appeal(reset=True)
        fees = lab.fees(rotations=rotations, appeal_rounds=1)
        h = lab.send(contract, fn, args, fees)
        note = {"timeline": {}}
        tl = note["timeline"]
        # Flip the switch as soon as every round-0 execution is over (REVEALING), so the ~30 s
        # appeal window is spent only on the appeal itself.
        tx = lab.wait(h, ("REVEALING",) + DECIDED + FINAL, every=1, timeout=3000, full=False)
        tl["first_seen_" + str(tx.get("status")).lower()] = now()
        if before_appeal and tx.get("status") not in FINAL:
            note["switch"] = before_appeal(reset=False)
            tl["switch_done"] = now()
        if tx.get("status") not in DECIDED + FINAL:
            tx = lab.wait(h, DECIDED + FINAL, every=0.5, timeout=3000, full=False)
        decided_as = tx.get("status")
        note["decided_as"] = decided_as
        tl["decision_seen"] = now()
        if decided_as in FINAL:
            note["appeal"] = "not submitted: the transaction finalized before an appeal window was seen"
        else:
            t0 = time.time()
            try:
                r = lab.appeal(h, 1, quick=True)   # first decision of a fresh transaction
                tl["appeal_submitted"] = now()
                note["appeal"] = f"submitted {time.time() - t0:.1f}s after the decision was seen"
                note["appeal_quote"] = r["quote"]
                note["appeal_value"] = r["value"]
                note["appeal_value_source"] = r["value_source"]
            except Exception as e:  # recorded, not hidden
                tl["appeal_failed"] = now()
                note["appeal"] = "failed: " + str(e)[:300]
                print(nm, "appeal failed:", str(e)[:300], flush=True)
        lab.wait(h, FINAL, timeout=4000)
        lab.record(nm, h, {**meta, "method": fn, "args": args, "attempt": i + 1, **note})
        if str(note["appeal"]).startswith("submitted"):
            lab.point(name, nm, h, meta)
            return
    lab.point(name, None, None, {**meta, "note": f"no admitted appeal in {retries} tries (all tries recorded)"})


def switch(lab, key, before, after):
    """before_appeal callback: parity `before` while round 0 runs, `after` just before appealing."""
    addr = flag_address(lab, key)
    return lambda reset: {f"{key}_parity_now": lab.set_parity(addr, before if reset else after)}


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "fast"
    lab = Lab()
    if mode == "deploy":
        lab.deploy("lab", SRC)
        lab.deploy("lab_timeouts", SRC)
        flag_address(lab, "flip")
        flag_address(lab, "gate")
        flag_address(lab, "stall")
        return
    if mode == "split":
        a = lab.deploy("lab_split", SRC)

        def nomaj_split(tx):
            return tx.get("result_name") not in ("MAJORITY_AGREE", "MAJORITY_DISAGREE", "TIMEOUT")
        plain(lab, "S13_no_majority_split", a, "split", [], lab.fees(rotations=(0,)),
              {"scenario": "no majority (agree / disagree / timeout split)"}, retries=6, accept=nomaj_split)
        return
    c = lab.runs["contracts"]
    if mode == "fast":
        a = c["lab"]["address"]
        # 1. normal rounds, three fee settings
        for L, V in ((100, 200), (300, 300), (30, 600)):
            plain(lab, f"S01_agree_{L}_{V}", a, "agree", [], lab.fees(L, V),
                  {"scenario": "normal agree", "L": L, "V": V})
        # 2. majority agree with a disagreeing minority (random per validator, retried)
        def minority(tx):
            v = list(((tx.get("consensus_data") or {}).get("votes") or {}).values())
            return tx.get("result_name") == "MAJORITY_AGREE" and "disagree" in v
        plain(lab, "S02_minority_disagree", a, "vote", [60], lab.fees(), {"scenario": "agree, minority disagrees"},
              retries=4, accept=minority)
        # 3. disagreement -> undetermined, with 0 and 2 funded rotations
        plain(lab, "S03_undetermined_r0", a, "vote", [0], lab.fees(rotations=(0,)),
              {"scenario": "majority disagree, no rotation -> undetermined"})
        plain(lab, "S04_undetermined_r2", a, "vote", [0], lab.fees(rotations=(2,)),
              {"scenario": "majority disagree, 2 rotations -> undetermined"})
        # 4. no majority (needs a split such as 2 agree / 2 disagree / 1 idle; random, retried)
        def nomaj(tx):
            return tx.get("result_name") not in ("MAJORITY_AGREE", "MAJORITY_DISAGREE")
        plain(lab, "S05_no_majority", a, "vote", [50], lab.fees(rotations=(0,)), {"scenario": "no majority"},
              retries=6, accept=nomaj)
        # 5. validator appeal that keeps the outcome (deterministic method: appeal jury agrees)
        appealed(lab, "S06_appeal_kept", a, "agree", [], {"scenario": "validator appeal, outcome kept"})
        # 6. validator appeal that flips the outcome (switch changed between round 0 and appeal)
        appealed(lab, "S07_appeal_flipped", a, "flag", [flag_address(lab, "flip")],
                 {"scenario": "validator appeal, outcome flipped"}, before_appeal=switch(lab, "flip", 0, 1))
        # 7. undetermined, then a leader appeal that succeeds (gate opened before the appeal)
        appealed(lab, "S08_undetermined_appeal_success", a, "gate", [flag_address(lab, "gate")],
                 {"scenario": "undetermined, leader appeal succeeds"}, before_appeal=switch(lab, "gate", 0, 1))
        # 8. undetermined, leader appeal that fails (validators keep disagreeing)
        appealed(lab, "S09_undetermined_appeal_fail", a, "vote", [0], {"scenario": "undetermined, leader appeal fails"})
    elif mode == "slow":
        a = c["lab_timeouts"]["address"]
        plain(lab, "S10_leader_timeout_r1", a, "stall", ["leader"], lab.fees(rotations=(1,)),
              {"scenario": "leader timeout with one funded rotation"})
        plain(lab, "S11_validators_timeout", a, "stall", ["validators"], lab.fees(rotations=(0,)),
              {"scenario": "all validators time out"})
        appealed(lab, "S12_leader_timeout_appeal_success", a, "stall_if", [flag_address(lab, "stall")],
                 {"scenario": "leader timeout, appeal succeeds"}, before_appeal=switch(lab, "stall", 0, 1))


if __name__ == "__main__":
    main()
