#!/usr/bin/env python3
"""Run the pre-registered arms on GenLayer studionet (see PREREG.md).

    python scripts/run.py deploy        # deploy Sink and Emitter once
    python scripts/run.py plan          # the scored arms, round-robin A0, A1, A3, A2 until N=8 each
    python scripts/run.py cap           # exploratory arm A4 (appeal until refused), N=2
    python scripts/run.py collect       # fetch every parent's children and both contracts' state

Resumable: data/runs.json lists every parent sent (qualifying or not). Every sent transaction
hash is appended to data/txlog.jsonl. Needs genlayer-py 0.19.2 (venv) and network access.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab  # noqa: E402
from lab import RAW, ROOT, RpcError, fund, get_tx, load_runs, log_tx, now, rpc, save_runs, sdk, wait_for  # noqa: E402

ARMS = {
    # name: (failed appeals wanted, flip before the appeal)
    "A0_no_appeal": (0, False),
    "A1_kept_x1": (1, False),
    "A2_kept_x2": (2, False),
    "A3_flipped": (1, True),
    "P_pilot": (1, False),       # pilot (PREREG section 4), never scored
}
ORDER = ["A0_no_appeal", "A1_kept_x1", "A3_flipped", "A2_kept_x2"]
N_TARGET = 8
MAX_TRIES = 12
CAP_N = 2
CAP_MAX_APPEALS = 8
FALLBACK_APPEAL_VALUE = 10 ** 6       # above any bond seen on studionet; the surplus is refunded
DECIDED = ("ACCEPTED", "UNDETERMINED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT", "FINALIZED", "CANCELED")


def checksum(a):
    from eth_utils import to_checksum_address
    return to_checksum_address(a)


def deploy(runs, c):
    out = runs.setdefault("contracts", {})
    for name in ("sink", "emitter") + (("emitter_b",) if "emitter_b" in sys.argv else ()):
        if name in out:
            continue
        src = open(os.path.join(ROOT, "contracts", f"{name.split('_')[0]}.py")).read()
        fees = sdk(lambda: c.estimate_transaction_fees())
        h = sdk(lambda: c.deploy_contract(code=src, args=[], fees=fees))
        h = h if isinstance(h, str) else h.hex()
        log_tx("deploy", h, contract=name)
        st, tr = wait_for(h, DECIDED, first_sleep=5, every=3)
        tx = get_tx(h)
        addr = (tx.get("data") or {}).get("contract_address") or tx.get("to_address")
        import hashlib
        out[name] = {"address": checksum(addr), "deploy_tx": h, "status": st,
                     "source_sha256": hashlib.sha256(src.encode()).hexdigest()}
        save_runs(runs)
        print(name, out[name]["address"], st, flush=True)
        if name == "emitter_b":
            runs["active_emitter"] = "emitter_b"
            save_runs(runs)


def fees_for(runs, c, arm, switch, appeals):
    """Amendment 1: every scored parent reuses ONE targeted estimate (the pilot's, which carries
    message allocations). No static fallback: a parent without a message budget hangs."""
    f = runs["fees"]["P_pilot"]
    assert f["source"] == "estimate_transaction_fees_for_write" and f["fees"].get("messageAllocations"), f["source"]
    return f["fees"]


def appeal(c, h, guess):
    q = None
    try:
        q = rpc("gen_estimateLatestAppealCharge", [{"txId": h}], tries=1, timeout=8)
    except Exception as e:
        q = {"error": str(e)[:160]}
    if isinstance(q, dict) and "decisionId" in q:
        value, did, src = int(q["bond"]) + int(q["funding"]), int(q["decisionId"]), "quote"
    else:
        value, did, src = FALLBACK_APPEAL_VALUE, guess, "fallback"
    t = now()
    sdk(lambda: c.appeal_transaction(transaction_id=h, value=value, expected_decision_id=did), tries=2)
    return {"submitted_at": t, "value": value, "decision_id": did, "source": src,
            "quote": q if isinstance(q, dict) else None}


def watch_appeal(h, window=40):
    """After an appeal, wait until the status leaves ACCEPTED, then until it is decided again."""
    t0, seen, trace = time.time(), False, []
    while time.time() - t0 < window:
        st = lab.status(h)
        if not trace or trace[-1][1] != st:
            trace.append([now(), st])
        if st != "ACCEPTED":
            seen = True
            break
        time.sleep(1.0)
    if not seen:
        return trace, "no status change seen"
    st2, tr2 = wait_for(h, DECIDED, every=1.0, timeout=900)
    return trace + tr2, st2


def run_parent(runs, c, arm, appeals, flip, cap=False):
    from eth_account import Account
    em, sk = runs["contracts"][runs.get("active_emitter", "emitter")]["address"], runs["contracts"]["sink"]["address"]
    switch = Account.create().address
    fund(switch, 1)                                   # fresh address: 0 -> 1 wei, parity odd
    rec = {"arm": arm, "emitter": em, "switch": switch, "flip": flip, "appeals_wanted": appeals, "started": now(),
           "events": [["switch_odd", now()]]}
    fees = fees_for(runs, c, arm, switch, appeals)
    h = sdk(lambda: c.write_contract(address=em, function_name="act", args=[sk, switch], fees=fees))
    h = h if isinstance(h, str) else h.hex()
    rec["tx"] = h
    log_tx("parent", h, arm=arm)
    runs.setdefault("parents", []).append(rec)
    save_runs(runs)
    st, tr = wait_for(h, DECIDED, first_sleep=3, every=1.5)
    rec["trace"] = tr
    rec["first_decision"] = st
    rec["appeals"] = []
    if st == "ACCEPTED":
        if flip:
            fund(switch, 1)                           # 1 -> 2 wei, parity even
            rec["events"].append(["switch_even", now()])
        j = 0
        while j < appeals:
            try:
                a = appeal(c, h, j + 1)
            except Exception as e:
                rec["appeals"].append({"error": str(e)[:300], "at": now()})
                print(f"  appeal {j + 1} refused: {str(e)[:200]}", flush=True)
                break
            log_tx("appeal", h, arm=arm, n=j + 1, value=a["value"], decision_id=a["decision_id"])
            a["trace"], a["after"] = watch_appeal(h)
            rec["appeals"].append(a)
            save_runs(runs)
            print(f"  appeal {j + 1} -> {a['after']}", flush=True)
            if a["after"] != "ACCEPTED":
                break
            j += 1
    st, tr = wait_for(h, ("FINALIZED", "CANCELED"), first_sleep=20, every=4, timeout=3600)
    rec["final_status"] = st
    rec["finished"] = now()
    tx = get_tx(h)
    os.makedirs(RAW, exist_ok=True)
    json.dump(tx, open(os.path.join(RAW, f"parent_{h}.json"), "w"), indent=1, sort_keys=True)
    rounds = [r.get("consensus_round") for r in (tx.get("consensus_history") or {}).get("consensus_results") or []]
    rec["rounds"] = rounds
    rec["triggered"] = tx.get("triggered_transactions") or []
    rec["qualifies"] = qualifies(arm, rounds)
    save_runs(runs)
    print(f"{arm} {h[:12]} {st} rounds={rounds} children={len(rec['triggered'])} qualifies={rec['qualifies']} "
          f"rpc_calls={lab.CALLS['n']}", flush=True)
    return rec


def qualifies(arm, rounds):
    """Frozen in PREREG.md section 4."""
    failed = rounds.count("Validator Appeal Failed")
    success = rounds.count("Validator Appeal Successful")
    if arm == "A0_no_appeal":
        return rounds == ["Accepted"]
    if arm == "A1_kept_x1":
        return rounds[0] == "Accepted" and failed == 1 and success == 0
    if arm == "A2_kept_x2":
        return rounds[0] == "Accepted" and failed == 2 and success == 0
    if arm == "A3_flipped":
        return rounds[0] == "Accepted" and success == 1 and rounds[-1] == "Accepted"
    if arm == "A4_cap":
        return rounds[0] == "Accepted" and failed >= 1 and success == 0
    return False


def count(runs, arm):
    ps = [p for p in runs.get("parents", []) if p["arm"] == arm and "final_status" in p]
    return sum(1 for p in ps if p.get("qualifies")), len(ps)


def plan(runs, c):
    while True:
        progressed = False
        for arm in ORDER:
            q, n = count(runs, arm)
            if q >= N_TARGET or n >= MAX_TRIES:
                continue
            appeals, flip = ARMS[arm]
            run_parent(runs, c, arm, appeals, flip)
            progressed = True
        if not progressed:
            break
    for arm in ORDER:
        print(arm, "qualifying/tries =", count(runs, arm), flush=True)


def cap(runs, c):
    while count(runs, "A4_cap")[1] < CAP_N:
        run_parent(runs, c, "A4_cap", CAP_MAX_APPEALS, False)


def collect(runs, c):
    os.makedirs(os.path.join(RAW, "children"), exist_ok=True)
    for p in runs.get("parents", []):
        if "final_status" not in p:
            t = get_tx(p["tx"])
            p["unfinished_status_at_collect"] = [t.get("status"), now()]
            json.dump(t, open(os.path.join(RAW, f"unfinished_{p['tx']}.json"), "w"), indent=1, sort_keys=True)
            save_runs(runs)
            continue
        from analyze import jload
        tx = jload(os.path.join(RAW, f"parent_{p['tx']}.json"))
        for ch in tx.get("triggered_transactions") or []:
            fp = os.path.join(RAW, "children", f"{ch}.json")
            if os.path.exists(fp):
                old = json.load(open(fp))
                if old.get("status") in ("FINALIZED", "CANCELED"):
                    continue
            json.dump(get_tx(ch), open(fp, "w"), indent=1, sort_keys=True)
    addr = runs["contracts"]["sink"]["address"]
    r = sdk(lambda: c.read_contract(address=addr, function_name="dump", args=[]))
    json.dump(json.loads(r), open(os.path.join(RAW, "sink_state.json"), "w"), indent=1, sort_keys=True)
    ems = {}
    for name in sorted(runs["contracts"]):
        if name.startswith("emitter"):
            a = runs["contracts"][name]["address"]
            ems[a] = json.loads(sdk(lambda: c.read_contract(address=a, function_name="dump", args=[])))
    json.dump(ems, open(os.path.join(RAW, "emitter_state.json"), "w"), indent=1, sort_keys=True)
    runs["collected_at"] = now()
    save_runs(runs)
    print("collected; rpc_calls =", lab.CALLS["n"], flush=True)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "plan"
    runs = load_runs()
    acct, c = lab.client()
    if runs.get("sender") != acct.address:
        fund(acct.address, 10 ** 22)
        runs["sender"] = acct.address
        save_runs(runs)
    if mode == "deploy":
        deploy(runs, c)
    elif mode == "plan":
        plan(runs, c)
    elif mode == "cap":
        cap(runs, c)
    elif mode == "collect":
        collect(runs, c)
    elif mode == "one":             # pilot: one parent of a named arm (PREREG section 7)
        arm = sys.argv[2]
        appeals, flip = ARMS.get(arm, (CAP_MAX_APPEALS, False))
        run_parent(runs, c, arm, appeals, flip)


if __name__ == "__main__":
    main()
