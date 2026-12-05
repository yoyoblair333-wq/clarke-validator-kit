#!/usr/bin/env python3
"""Negative control 3: run the simulator's own F-B01 reference cases through to_sim.py in reverse.

Each case in consensus_vectors/f_b01_replay_origin_jury.json (simulator commit 101c31e) is
rewritten as a studionet-shaped transaction record (consensus_history.consensus_results with
leader and validator receipts, data.fee_accounting.fees_distribution), then fed unchanged to
research/gas-simulator-scenarios/scripts/to_sim.py. The control passes when every published
number that to_sim.py can see comes back: round labels, the admitted appeal's bond and payout,
every juror award (as a multiset, roles not addresses), the division dust, the remedy round's
awards and the sender refund.

    SIM=<simulator checkout at 101c31e> python3 scripts/f_b01_reverse.py [--write]

The manual all-idle fixture is skipped by design: the simulator itself says its generic idleness
prepass cannot settle that path (docs/F_B01_JURY_APPEAL.md).
"""
import json
import os
import sys

from common import SIM, ROOT, appeal_rounds, import_to_sim, sim_events, write_json

STUDIO_NAME = {
    # (source node, appealed decision) -> Studio ConsensusRound value
    "LEADER_RECEIPT_UNDETERMINED": "Undetermined",
    "LEADER_RECEIPT_MAJORITY_AGREE": "Accepted",
    "LEADER_RECEIPT_MAJORITY_TIMEOUT": "Validators Timeout",
    "LEADER_TIMEOUT": "Leader Timeout",
    "LEADER_APPEAL_SUCCESSFUL": "Leader Appeal Successful",
    "LEADER_APPEAL_UNSUCCESSFUL": "Leader Appeal Failed",
    "LEADER_APPEAL_TIMEOUT_SUCCESSFUL": "Leader Timeout Appeal Successful",
    "LEADER_APPEAL_TIMEOUT_UNSUCCESSFUL": "Leader Timeout Appeal Failed",
}
VOTE = {"AGREE": "agree", "DISAGREE": "disagree", "TIMEOUT": "timeout", "IDLE": "idle", "NA": "timeout",
        "DETERMINISTIC_VIOLATION": "deterministic_violation"}


def receipt(address, mode, vote=None, timeout=False):
    r = {"mode": mode, "node_config": {"address": address}}
    if vote is not None:
        r["vote"] = vote
    if timeout:
        r["genvm_result"] = {"error_code": "CONSENSUS_LEADER_EXEC_TIMEOUT"}
    return r


def entry_for(round_input, name):
    seats = round_input["seats"]
    lead_addr, lead_vote = seats[0]["address"], seats[0]["rawVote"]
    e = {"consensus_round": name, "leader_result": [], "validator_results": []}
    if isinstance(lead_vote, list) and lead_vote[0] == "LEADER_TIMEOUT":
        e["leader_result"] = [receipt(lead_addr, "leader", timeout=True)]
        rest = seats[1:]
    elif isinstance(lead_vote, list) and lead_vote[0] == "LEADER_RECEIPT":
        e["leader_result"] = [receipt(lead_addr, "leader"), receipt(lead_addr, "validator", VOTE[lead_vote[1]])]
        rest = seats[1:]
    else:  # a validator jury: no leader seat
        rest = seats
    e["validator_results"] = [receipt(s["address"], "validator", VOTE[s["normalizedVote"]]) for s in rest]
    return e


def to_record(case, units):
    """Studionet-shaped record for one vector case (the reverse of to_sim.structure)."""
    ri = case["roundInputs"]
    entries = []
    prev_decision = None
    for r in ri:
        node = r["sourceNode"]
        if r["bookkeepingOnly"]:
            continue  # to_sim.py rebuilds leader-appeal bookkeeping rounds itself
        if node.startswith("VALIDATOR_APPEAL"):
            ok = node.endswith("_SUCCESSFUL")
            if prev_decision == "Validators Timeout":
                name = "Validator Timeout Appeal Successful" if ok else "Validators Timeout Appeal Failed"
            else:
                name = "Validator Appeal Successful" if ok else "Validator Appeal Failed"
            entries.append(entry_for(r, name))
            continue
        prior = ri[r["roundIndex"] - 1]["sourceNode"] if r["roundIndex"] else None
        if prior in ("LEADER_APPEAL_SUCCESSFUL", "LEADER_APPEAL_UNSUCCESSFUL",
                     "LEADER_APPEAL_TIMEOUT_SUCCESSFUL", "LEADER_APPEAL_TIMEOUT_UNSUCCESSFUL"):
            name = STUDIO_NAME[prior]  # Studio records the replay under the appeal's name
        else:
            name = STUDIO_NAME[node]
        entries.append(entry_for(r, name))
        prev_decision = STUDIO_NAME.get(node)
    return {
        "hash": "0x" + case["caseId"].encode().hex()[:64].ljust(64, "0"),
        "from_address": case["payers"]["sender"],
        "consensus_history": {"consensus_results": entries},
        "data": {"fee_accounting": {"fees_distribution": {
            "leaderTimeunitsAllocation": int(units["leader"]),
            "validatorTimeunitsAllocation": int(units["validator"]), "rotations": [0]}}},
    }


def published(case):
    a = case["admittedAppeal"]["roundIndex"]
    out = {
        "roundLabels": case["roundLabels"],
        "bond": int(case["admittedAppeal"]["bond"]),
        "payout": int(case["appellant"]["totalPayout"]),
        "jurorAwards": sorted(int(j["earned"]) for j in case["jurorAwards"]),
        "vindicationAwards": sorted(int(v["earned"]) for v in case["vindicationAwards"]),
        "divisionDust": int(case["divisionDust"]),
        "senderRefund": None if case["senderRefund"] is None else int(case["senderRefund"]),
        "remedy": None,
    }
    if case["remedyAwards"]:
        ra = case["remedyAwards"]
        out["remedy"] = {"leader": int(ra["leaderAward"]["earned"]) if ra["leaderAward"] else 0,
                         "validators": sorted(int(v["earned"]) for v in ra["validatorAwards"]),
                         "sender": int(ra["senderAward"])}
    out["_appealRound"] = a
    return out


def reproduced(case, rec, to_sim):
    s = to_sim.run(rec)
    pub = published(case)
    a = pub["_appealRound"]
    per = {int(k): v for k, v in s["per_participant"].items()}
    jury_round = per.get(a, {})
    jury_addrs = {j["address"].lower() for j in case["jurorAwards"]}
    jurors = [v for k, v in jury_round.items() if k in jury_addrs]
    vindicated = sorted(v for k, v in jury_round.items()
                        if "/" not in k and k not in jury_addrs and v)
    n_seats = len(case["jurorAwards"])
    jurors = sorted(jurors + [0] * (n_seats - len(jurors)))
    bonds = appeal_events(rec, to_sim)
    out = {
        "roundLabels": s["labels"],
        "bond": bonds.get(a, (0, 0))[0],
        "payout": bonds.get(a, (0, 0))[1],
        "jurorAwards": jurors,
        "vindicationAwards": vindicated,
        "divisionDust": (n_seats * int(rec["data"]["fee_accounting"]["fees_distribution"]["validatorTimeunitsAllocation"])
                         + bonds.get(a, (0, 0))[0] - sum(jurors)) if s["labels"][a] == "APPEAL_VALIDATOR_UNSUCCESSFUL" else 0,
        "senderRefund": s["sender_refund"],
        "remedy": None,
        "invariants": s["invariants"],
    }
    if pub["remedy"] is not None:
        r = per.get(a + 1, {})
        lead = sum(v for k, v in r.items() if k.endswith("/leader"))
        vals = [v for k, v in r.items() if not k.endswith("/leader") and not k.endswith("/burned")]
        n = len(pub["remedy"]["validators"])
        out["remedy"] = {"leader": lead, "validators": sorted(vals + [0] * (n - len(vals))),
                         "sender": round_sender_credit(rec, to_sim, a + 1)}
    return out


def _events(rec, to_sim):
    return sim_events(rec, to_sim)[0]


def appeal_events(rec, to_sim):
    return appeal_rounds(_events(rec, to_sim))


def round_sender_credit(rec, to_sim, r):
    return sum(e.earned for e in _events(rec, to_sim) if e.role == "SENDER" and e.round_index == r)


def main():
    to_sim = import_to_sim()
    vec_path = os.path.join(SIM, "consensus_vectors", "f_b01_replay_origin_jury.json")
    vec = json.load(open(vec_path))
    rows = []
    for case in vec["cases"]:
        if case["provenance"] != "round-engine-generated":
            rows.append({"caseId": case["caseId"], "skipped": "manual fixture: " + case.get("scope", case["provenance"])})
            continue
        rec = to_record(case, vec["units"])
        pub = published(case)
        pub.pop("_appealRound")
        got = reproduced(case, rec, to_sim)
        fields = {k: got[k] == pub[k] for k in pub}
        rows.append({"caseId": case["caseId"], "published": pub, "reproduced": got, "fields": fields,
                     "pass": all(fields.values())})
    out = {"vector": "consensus_vectors/f_b01_replay_origin_jury.json", "cases": rows,
           "generated_cases": sum(1 for r in rows if "pass" in r),
           "passed": sum(1 for r in rows if r.get("pass"))}
    for r in rows:
        if "pass" not in r:
            print("SKIP", r["caseId"], "-", r["skipped"][:80])
            continue
        print("PASS" if r["pass"] else "FAIL", r["caseId"], {k: v for k, v in r["fields"].items() if not v} or "")
        if not r["pass"]:
            for k, v in r["fields"].items():
                if not v:
                    print("   ", k, "published", r["published"][k], "reproduced", r["reproduced"][k])
    print(f"F-B01 reverse control: {out['passed']}/{out['generated_cases']} generated cases reproduced")
    if "--write" in sys.argv:
        write_json(os.path.join(ROOT, "data", "controls", "f_b01_reverse.json"), out)
    return out


if __name__ == "__main__":
    main()
