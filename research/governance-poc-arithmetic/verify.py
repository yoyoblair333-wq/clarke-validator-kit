#!/usr/bin/env python3
"""Re-derive the headline results with the Python standard library only.

Shares no code with the TypeScript model or with the system under test. It reads
the frozen outputs of the POC (data/*.json.gz, exported by tests/export.vectors.test.ts
and the H3 step of the property suite) and recomputes every conclusion from them:

  A. the pre-registration files are unchanged since their commit;
  B. 10,000 descriptionHash / payloadHash outputs equal an independent Keccak-256 + ABI encoder;
  C. which quorum / For-floor / approval readings the POC implements (20,000 near-boundary tallies);
  D. finding F1: the election quorum shown and the met flag disagree, and how often;
  E. findings F2 and F3: reason sentences that contradict the checks;
  F. the results matrix, recounted from data/pbt_results.json;
  G. the ABI drift summary (re-run against the clones if paths are given).

Usage: python3 verify.py [poc_repo genlayer-networks_repo]
"""
import gzip, hashlib, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "model"))
sys.path.insert(0, os.path.join(HERE, "scripts"))
import reference as R  # noqa: E402

out = {}
ok_all = True


def load(name):
    with gzip.open(os.path.join(HERE, "data", name), "rt") as fh:
        return json.load(fh)


def report(key, ok, **kw):
    global ok_all
    ok_all &= bool(ok)
    out[key] = {"ok": bool(ok), **kw}
    print(f"[{'PASS' if ok else 'FAIL'}] {key}: " + ", ".join(f"{k}={v}" for k, v in kw.items()))


# A. pre-registration integrity
bad = []
for line in open(os.path.join(HERE, "PREREGISTRATION.sha256")):
    digest, path = line.split()
    if hashlib.sha256(open(os.path.join(HERE, path), "rb").read()).hexdigest() != digest:
        bad.append(path)
report("A_preregistration_unchanged", not bad, changed=bad)

# B. commitments
hv = load("hash_vectors.json.gz")
d_ok = sum(1 for v in hv if R.description_hash(v["s"]) == v["d"])
p_nonempty = [v for v in hv if v["ops"]]
p_ok = sum(1 for v in p_nonempty if R.payload_hash(v["ops"]) == v["p"])
empty = [v for v in hv if not v["ops"]]
empty_zero = sum(1 for v in empty if v["p"] == "0x" + "00" * 32)
report("B_commitments", d_ok == len(hv) and p_ok == len(p_nonempty),
       descriptionHash=f"{d_ok}/{len(hv)}", payloadHash_nonempty=f"{p_ok}/{len(p_nonempty)}",
       payloadHash_empty_is_zero=f"{empty_zero}/{len(empty)}",
       empty_list_abi_encode_hash="0x" + R.keccak256(R.abi_encode_ops([], True)).hex())

# C. readings
vv = load("vote_vectors.json.gz")
alive = {"quorum": None, "floor": None, "approval": None}
for v in vv:
    t = {k: int(x) for k, x in v["t"].items()}
    ges = int(v["ges"])
    for key, readings, poc in (
        ("quorum", R.quorum_readings(t, ges, v["q"]), v["quorumMet"]),
        ("floor", R.for_floor_readings(t, ges, v["f"]), v["floorMet"]),
        ("approval", R.approval_readings(t, v["num"], v["den"]), v["thresholdMet"]),
    ):
        agree = {k for k, x in readings.items() if x == poc}
        alive[key] = agree if alive[key] is None else alive[key] & agree
surv = {k: sorted(s) for k, s in alive.items()}
report("C_readings", surv["quorum"] == ["FAA:exact"] and surv["floor"] == ["exact"] and set(surv["approval"]) == {"FA:gt:literal", "FA:gt:not"},
       cases=len(vv), quorum=surv["quorum"], for_floor=surv["floor"], approval=surv["approval"])

# D. F1: election quorum display vs met flag
ev = load("election_vectors.json.gz")
req_floor = sum(1 for e in ev if int(e["required"]) == (e["bps"] * int(e["ges"])) // R.BPS)
met_exact = sum(1 for e in ev if e["met"] == (int(e["turnout"]) * R.BPS >= e["bps"] * int(e["ges"])))
disagree = [e for e in ev if e["met"] != (int(e["turnout"]) >= int(e["required"]))]
gap = max((((e["bps"] * int(e["ges"])) + R.BPS - 1) // R.BPS - int(e["required"]) for e in ev), default=0)
ges = 1_764_000 * 10**18 + 7
shown = (1000 * ges) // R.BPS
report("D_F1_election_quorum", req_floor == len(ev) and met_exact == len(ev) and len(disagree) > 0 and gap <= 1,
       cases=len(ev), required_is_floor=f"{req_floor}/{len(ev)}", met_is_exact=f"{met_exact}/{len(ev)}",
       cases_where_shown_requirement_and_flag_disagree=len(disagree), max_gap_wei=gap,
       example={"ges_wei": str(ges), "quorumBps": 1000, "shown_required_wei": str(shown),
                "turnout_equal_to_shown_meets_exact_rule": shown * R.BPS >= 1000 * ges})

# E. F2 / F3: reason sentences
tie_bad = [v for v in vv if "a tie fails" in v["reason"] and v["thresholdMet"]]
novote_bad = [v for v in vv if "quorum could not be met" in v["reason"] and v["quorumMet"]]
tie_bad_below_half = all(2 * v["num"] < v["den"] for v in tie_bad)
pass_unexplained = [v for v in vv if v["quorumMet"] and v["floorMet"] and v["thresholdMet"] and "were all met" not in v["reason"]]
report("E_F2_F3_reason_sentences", len(tie_bad) > 0 and tie_bad_below_half and len(novote_bad) > 0 and all(v["q"] == 0 or int(v["ges"]) == 0 for v in novote_bad),
       cases=len(vv), tie_fails_shown_while_threshold_met=len(tie_bad), all_such_cases_have_threshold_below_one_half=tie_bad_below_half,
       quorum_not_met_shown_while_quorum_met=len(novote_bad), passing_tallies_without_the_all_met_sentence=len(pass_unexplained))

# F. results matrix
pr = json.load(open(os.path.join(HERE, "data", "pbt_results.json")))
props = pr["properties"]
rows = {}
for k, v in props.items():
    if "survivors" in v:
        rows[k] = ("reading", v["cases"], len(v["survivors"]) > 0)
    elif "failures" in v:
        rows[k] = ("exhaustive", v["cases"], not v["failures"])
    elif "failed" in v:
        rows[k] = ("property", v["cases"], not v["failed"])
failing = sorted(k for k, r in rows.items() if not r[2])
expected_failing = sorted(["V8.noVotesQuorum", "V8r.noVotesQuorum", "V8.tieFails", "V8r.tieFails", "V8.passExplained", "E4", "E4b", "X1"])
report("F_results_matrix", failing == expected_failing and pr["runs"] == 1_000_000,
       runs_per_property=pr["runs"], properties=len(rows), holding=len(rows) - len(failing), failing=failing)

# G. ABI drift
if len(sys.argv) >= 3:
    import abi_drift
    res = abi_drift.main(sys.argv[1], sys.argv[2])
else:
    res = json.load(open(os.path.join(HERE, "data", "abi_drift.json")))
gov = ["AddressManager", "Governance", "GovernanceClassRegistry", "GovernanceClock", "GovernanceCouncilElections", "GovernanceGESRegistry", "GovernanceL1Bridge", "GovernanceVoting", "GovernanceVotingPower", "SecurityCouncil"]
missing = {k: res["perContract"][k]["onlyInPoc"] for k in gov if res["perContract"].get(k, {}).get("onlyInPoc")}
report("G_abi_drift_governance", not missing and all(res["perContract"][k]["inClarke"] for k in gov),
       governance_contracts=len(gov), vendored_items_missing_from_clarke=sum(len(x) for x in missing.values()),
       source="re-run" if len(sys.argv) >= 3 else "data/abi_drift.json")

out["all_ok"] = ok_all
json.dump(out, open(os.path.join(HERE, "verify_results.json"), "w"), indent=1, sort_keys=True)
print("ALL OK" if ok_all else "SOME CHECKS FAILED")
sys.exit(0 if ok_all else 1)
