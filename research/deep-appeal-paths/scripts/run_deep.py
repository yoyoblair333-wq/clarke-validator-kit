#!/usr/bin/env python3
"""Live arm: produce D1-D5, the literal-order probe P1 and the S06/S07 re-runs on studionet.

    python3 scripts/run_deep.py deploy           # three FeeLab-deep instances (fast, jury, timeouts)
    python3 scripts/run_deep.py fast             # S06r, S07r, D2, D1, D5, P1
    python3 scripts/run_deep.py slow             # D3 (10+ min per try), D4 (10+ min per try)
    python3 scripts/run_deep.py all              # deploy, fast, slow

Scenarios, levers, fee settings, step order and qualifying rules come from prereg/plan.json
(frozen with PREREG.md before the first transaction). Each scenario gets at most `max_tries`
tries; every try is recorded as data/raw/<name>_tryN.json and data/scenarios/<name>.json points
at the qualifying try (or says none qualified). Resumable. Needs genlayer-py 0.19.x and its
crypto dependency, e.g.:

    uv run --with genlayer-py==0.19.2 --with pycryptodome python3 scripts/run_deep.py all
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lab_deep import PLAN, ROOT, SCEN, Lab, now  # noqa: E402

FINAL = ("FINALIZED", "CANCELED")
DECIDED = ("ACCEPTED", "UNDETERMINED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT")
SRC = os.path.join(ROOT, "contracts", "fee_lab_deep.py")
STUCK_AFTER = 1500  # seconds without the awaited status: 2.5 x Studio's 600 s deadline (amendment A2)


def contract_for(lab, name):
    """Current copy of a contract (amendment A2: a stuck transaction blocks its contract's queue,
    so later scenarios move to a fresh byte-identical copy)."""
    return lab.runs.get("alias", {}).get(name, name)


def retire(lab, name, reason):
    k = 2
    base = name
    while f"{base}_copy{k}" in lab.runs.get("contracts", {}):
        k += 1
    new = f"{base}_copy{k}"
    old = contract_for(lab, base)
    lab.deploy(new, SRC)
    lab.runs.setdefault("alias", {})[base] = new
    lab.runs.setdefault("retired", []).append({"contract": old, "replaced_by": new,
                                                "reason": reason, "at": now()})
    lab.save()


def qualifies(spec, tx, log):
    rounds = [c.get("consensus_round") for c in (tx.get("consensus_history") or {}).get("consensus_results") or []]
    want = spec["qualify"]
    ok_rounds = any(rounds == w for w in want.get("attempts_any_of", []))
    if "contains_in_order" in want:  # each position: a list of acceptable outcomes
        it = iter(rounds)
        ok_rounds = ok_rounds or all(any(r in alts for r in it) for alts in want["contains_in_order"])
    if want.get("distinct_appealers"):
        bonds = (tx.get("data") or {}).get("fee_accounting", {}).get("appeal_bonds") or []
        ok_rounds &= len({str(b.get("appealer")).lower() for b in bonds}) >= want["distinct_appealers"]
    if want.get("expect_refusal"):
        ok_rounds &= any("refused" in a for a in log.get("appeals", []))
    return ok_rounds


def run_steps(lab, spec, contract, log):
    h = None
    tl = log.setdefault("timeline", [])
    for step in spec["steps"]:
        op = step["op"]
        if op == "set":
            addr = lab.switch(step["switch"])
            lab.set_parity(addr, step["parity"])
            tl.append([now(), f"switch {step['switch']} parity {step['parity']}"])
        elif op == "send":
            args = [lab.switch(a[1:]) if isinstance(a, str) and a.startswith("$") else a for a in spec["args"]]
            f = spec["fees"]
            fees = lab.fees(f["leader"], f["validator"], f["rotations"], f["appeal_rounds"])
            h = lab.send("deep-appeal-sender", contract, spec["method"], args, fees, spec["name"])
            log["args"] = args
            tl.append([now(), "sent"])
        elif op == "await":
            st = lab.wait(h, tuple(step["statuses"]) + FINAL, full=False, every=0.5, timeout=STUCK_AFTER)["status"]
            tl.append([now(), f"status {st}"])
            if st in FINAL and st not in step["statuses"]:
                log["stopped"] = f"finalized while waiting for {step['statuses']}"
                return h
        elif op == "await_decision":
            q = lab.wait_decision(h, step["decision_id"])
            tl.append([now(), f"decision {step['decision_id']} {'appealable' if q else 'never appealable'}"])
            log.setdefault("quotes", []).append(q)
            if q is None and not step.get("then_probe"):
                log["stopped"] = f"decision {step['decision_id']} never became appealable"
                return h
        elif op == "await_rounds":
            t0 = time.time()
            while time.time() - t0 < 3600:
                tx = lab_tx(h)
                n = len((tx.get("consensus_history") or {}).get("consensus_results") or [])
                if n >= step["n"] and tx.get("status") in DECIDED + FINAL:
                    break
                time.sleep(5)
            tl.append([now(), f"{n} attempts recorded, status {tx.get('status')}"])
        elif op == "sleep":
            time.sleep(step["seconds"])
        elif op == "check_leader_timeout_committee":
            tx = lab_tx(h)
            log["leader_timeout_validators_before_appeal"] = len(tx.get("leader_timeout_validators") or [])
            tl.append([now(), f"leader_timeout_validators {log['leader_timeout_validators_before_appeal']}"])
        elif op == "appeal":
            q = (log.get("quotes") or [None])[-1] if step.get("use_quote") else None
            value = step["value"]
            if q:
                value = max(value, int(q["bond"]) + int(q["funding"]))
            r = lab.appeal(step["role"], h, step["decision_id"], value, f"{spec['name']} appeal {step['decision_id']}")
            log.setdefault("appeals", []).append({**r, "quote_used": q})
            tl.append([now(), "appeal " + ("submitted" if "submitted" in r else "refused: " + r["refused"][:120])])
            if "refused" in r and not step.get("refusal_is_result"):
                log["stopped"] = "appeal refused"
                return h
    return h


def lab_tx(h):
    from lab_deep import get_tx
    return get_tx(h)


def scenario(lab, spec):
    name = spec["name"]
    if lab.done(name):
        return
    for i in range(spec["max_tries"]):
        contract = lab.runs["contracts"][contract_for(lab, spec["contract"])]["address"]
        nm = f"{name}_try{i + 1}"
        if lab.done(nm):
            prev = lab.done(nm)
            if prev.get("qualified"):
                json.dump({"name": name, "qualifying_try": nm, "tx": prev["tx"]}, open(os.path.join(SCEN, f"{name}.json"), "w"), indent=1)
                return
            continue
        log = {"scenario": spec["description"], "try": i + 1, "contract": contract_for(lab, spec["contract"])}
        try:
            h = run_steps(lab, spec, contract, log)
            lab.wait(h, FINAL, timeout=STUCK_AFTER if "stopped" in log else 5400, every=3, full=False)
        except TimeoutError as e:
            stuck(lab, spec, nm, log, str(e))
            continue
        tx, _ = lab.record(nm, h, log)
        log["qualified"] = qualifies(spec, tx, log)
        p = os.path.join(SCEN, f"{nm}.json")
        meta = json.load(open(p))
        meta["qualified"] = log["qualified"]
        json.dump(meta, open(p, "w"), indent=1)
        if log["qualified"]:
            json.dump({"name": name, "qualifying_try": nm, "tx": h}, open(os.path.join(SCEN, f"{name}.json"), "w"), indent=1)
            return
    json.dump({"name": name, "qualifying_try": None, "note": f"not produced in {spec['max_tries']} tries (all tries recorded)"},
              open(os.path.join(SCEN, f"{name}.json"), "w"), indent=1)


def stuck(lab, spec, nm, log, why):
    """A try whose transaction never settled: kept as a stub (no record exists), counted, and its
    contract retired so the queue behind it does not block later scenarios."""
    h = why.split()[0] if why.startswith("0x") else None
    stub = {**log, "name": nm, "tx": h, "status": "stuck", "stuck": why, "qualified": False, "recorded_at": now()}
    os.makedirs(SCEN, exist_ok=True)
    json.dump(stub, open(os.path.join(SCEN, f"{nm}.json"), "w"), indent=1)
    print(nm, "STUCK:", why, flush=True)
    retire(lab, spec["contract"], f"{nm} stuck: {why}")


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    lab = Lab()
    if mode in ("deploy", "all"):
        for c in PLAN["contracts"]:
            lab.deploy(c, SRC)
    for target in lab.runs.get("alias", {}).values():  # copies named by a retirement
        lab.deploy(target, SRC)
    for group in (("fast",) if mode == "fast" else ("slow",) if mode == "slow" else ("fast", "slow") if mode == "all" else ()):
        for spec in PLAN["scenarios"]:
            if spec["group"] == group:
                scenario(lab, spec)
    print("signed transactions so far:", len(lab.budget.b["signed"]), "of hard cap", PLAN["budget"]["hard_cap_signed_transactions"])


if __name__ == "__main__":
    main()
