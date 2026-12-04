"""Part B: round-level analysis of a collector file (data/collected/*.json).

Runs on whatever the collector saved and reports its own coverage. Without a file, nothing here
runs and the README says so. Validators are reported only as ranks (R01 = most rounds).

Vote codes follow the repository's empirical reading of chain 4221 (full-history study): 1 and 2
agree, 3 timeout, 4 disagree."""
from __future__ import annotations

import json
from collections import Counter, defaultdict

import numpy as np
from scipy.stats import chi2, spearmanr

from .inputs import HERE, SEED, write_csv, write_json
from .model import has_majority

COLLECTED = HERE / "data" / "collected"
VOTE = {1: "A", 2: "A", 3: "T", 4: "D"}


def _addr(topic):
    return "0x" + topic[-40:].lower()


def _words(data):
    d = data[2:] if data.startswith("0x") else data
    return [int(d[i:i + 64], 16) for i in range(0, len(d), 64)]


def _addr_array(data):
    """Decode a single dynamic address[] from ABI data (TransactionReceiptProposed)."""
    w = _words(data)
    if not w:
        return []
    off = w[0] // 32
    n = w[off]
    return ["0x" + format(x, "064x")[-40:] for x in w[off + 1: off + 1 + n]]


def load_files(folder=COLLECTED):
    files = sorted(folder.glob("*.json"))
    return [json.load(open(p)) for p in files], [p.name for p in files]


def build_rounds(obj):
    """Split each transaction's ordered logs into voting rounds.

    A round is a run of VoteCommitted events followed by VoteRevealed events; a commit after a
    reveal, an activation, a rotation or an appeal starts a new round."""
    by_tx = defaultdict(list)
    for blk, li, ev, topics, data in obj["consensus"]:
        if topics:
            by_tx[topics[0].lower()].append((blk, li, ev, topics, data))
    ts = {int(k): v for k, v in (obj.get("block_timestamps") or {}).items()}
    rounds, rotations, activations = [], [], []
    for tx, evs in by_tx.items():
        evs.sort(key=lambda e: (e[0], e[1]))
        cur = None
        leader = activator = None
        committee = None
        prev_committee = None
        proposed_block = None
        recipient = None

        def close():
            nonlocal cur
            if cur and cur["commits"]:
                rounds.append(cur)
            cur = None

        for blk, li, ev, topics, data in evs:
            if ev == "NewTransaction":
                recipient = _addr(topics[1]) if len(topics) > 1 else None
                activator = _addr(topics[2]) if len(topics) > 2 else None
            elif ev == "TransactionActivated":
                close()
                leader = _addr(topics[1]) if len(topics) > 1 else None
                activations.append({"tx": tx, "block": blk, "leader": leader, "activator": activator,
                                    "recipient": recipient})
            elif ev == "TransactionReceiptProposed":
                prev_committee, committee = committee, _addr_array(data) or committee
                proposed_block = blk
            elif ev == "TransactionLeaderRotated":
                close()
                new = _addr(topics[1]) if len(topics) > 1 else None
                rotations.append({"tx": tx, "old_leader": leader, "new_leader": new,
                                  "committee_before": list(committee or [])})
                leader = new
            elif ev == "AppealStarted":
                close()
            elif ev == "VoteCommitted":
                if cur is None or cur["reveals"]:
                    close()
                    cur = {"tx": tx, "leader": leader, "committee": list(committee or []),
                           "proposed_block": proposed_block, "commits": [], "reveals": []}
                cur["commits"].append((_addr(topics[1]), blk, li, ts.get(blk)))
            elif ev == "VoteRevealed" and cur is not None:
                w = _words(data)
                cur["reveals"].append((_addr(topics[1]), blk, li, VOTE.get(w[0], "O") if w else "O", ts.get(blk)))
        close()
    return rounds, rotations, activations


def _ranks(addresses):
    c = Counter(addresses)
    order = sorted(c, key=lambda a: (-c[a], a))
    return {a: f"R{i + 1:02d}" for i, a in enumerate(order)}


def complete(rnd):
    committed = {c[0] for c in rnd["commits"]}
    revealed = {r[0] for r in rnd["reveals"]}
    return len(rnd["commits"]) >= 3 and committed == revealed and len(rnd["reveals"]) == len(rnd["commits"])


def outcome(votes, n):
    c = Counter(votes)
    v, k = c.most_common(1)[0] if c else (None, 0)
    return v if k >= n // 2 + 1 else "none"


def last_revealer_tests(rounds, n_sim=2000, seed=SEED):
    """Per-validator 'revealed last' counts against the uniform-order null (1/n per round)."""
    rng = np.random.default_rng(seed)
    obs, exp, var, seats = Counter(), defaultdict(float), defaultdict(float), Counter()
    alone_last_rounds = 0
    for r in rounds:
        n = len(r["reveals"])
        last = r["reveals"][-1][0]
        obs[last] += 1
        for a, *_ in r["reveals"]:
            exp[a] += 1 / n
            var[a] += (1 / n) * (1 - 1 / n)
            seats[a] += 1
        if r["reveals"][-1][1] > r["reveals"][-2][1]:
            alone_last_rounds += 1
    vals = sorted(seats)
    x2 = sum((obs[a] - exp[a]) ** 2 / exp[a] for a in vals)
    # Monte Carlo null: a uniformly random member of each round is last.
    members = [[a for a, *_ in r["reveals"]] for r in rounds]
    idx = {a: i for i, a in enumerate(vals)}
    e = np.array([exp[a] for a in vals])
    sims = np.empty(n_sim)
    for s in range(n_sim):
        cnt = np.zeros(len(vals))
        for m in members:
            cnt[idx[m[rng.integers(len(m))]]] += 1
        sims[s] = ((cnt - e) ** 2 / e).sum()
    p_mc = float((1 + (sims >= x2).sum()) / (n_sim + 1))
    z = {a: (obs[a] - exp[a]) / np.sqrt(var[a]) if var[a] > 0 else 0.0 for a in vals}
    from scipy.stats import norm
    p_each = {a: float(2 * norm.sf(abs(z[a]))) for a in vals}
    m = len(vals)
    srt = sorted(vals, key=lambda a: p_each[a])
    holm_flag, running = {}, 0.0
    for i, a in enumerate(srt):
        running = max(running, (m - i) * p_each[a])
        holm_flag[a] = min(1.0, running)
    return {"rounds": len(rounds), "validators": m, "X2": x2, "df": m - 1, "p_mc": p_mc,
            "p_chi2": float(chi2.sf(x2, m - 1)), "rounds_alone_in_last_block": alone_last_rounds,
            "flagged_holm_0.05": sum(holm_flag[a] < 0.05 for a in vals),
            "per_validator": {a: {"seats": seats[a], "last": obs[a], "expected": exp[a], "z": z[a],
                                  "p_holm": holm_flag[a]} for a in vals}}


def commit_vs_reveal_order(rounds):
    rhos, same_last = [], 0
    for r in rounds:
        corder = [c[0] for c in sorted(r["commits"], key=lambda c: (c[1], c[2]))]
        rorder = [x[0] for x in r["reveals"]]
        if len(set(corder)) < 3:
            continue
        cr = {a: i for i, a in enumerate(corder)}
        rho = spearmanr([cr[a] for a in rorder], list(range(len(rorder))))[0]
        if not np.isnan(rho):
            rhos.append(rho)
        same_last += corder[-1] == rorder[-1]
    n = len(rhos)
    exp_same = float(np.mean([1 / len(r["reveals"]) for r in rounds])) if rounds else 0
    return {"rounds": n, "mean_spearman": float(np.mean(rhos)) if rhos else None,
            "last_committer_is_last_revealer": same_last, "chance_rate": exp_same}


def last_and_majority(rounds):
    """Is the last revealer in the majority more or less often than the others in its round?
    Stratified by round: the observed number of last revealers in the majority is compared
    with its expectation if the last seat were a uniformly random member."""
    obs = exp = 0.0
    contested = 0
    piv = []
    for r in rounds:
        votes = [x[3] for x in r["reveals"]]
        n = len(votes)
        maj = outcome(votes, n)
        if maj == "none" or len(set(votes)) == 1:
            pass
        else:
            contested += 1
            inm = [v == maj for v in votes]
            obs += inm[-1]
            exp += sum(inm) / n
        others = votes[:-1]
        if not has_majority(others, n):
            piv.append(r)
    return {"contested_rounds": contested, "last_in_majority": obs, "expected_if_random": exp,
            "pivotal_rounds": len(piv), "pivotal_share": len(piv) / len(rounds) if rounds else None,
            "pivotal_examples_ranks": None}


def withheld(rounds_all):
    out = {"rounds_with_unrevealed": 0, "unrevealed_seats": 0, "of_which_others_already_had_majority": 0}
    for r in rounds_all:
        committed = [c[0] for c in r["commits"]]
        revealed = {x[0] for x in r["reveals"]}
        miss = [a for a in committed if a not in revealed]
        if not miss:
            continue
        out["rounds_with_unrevealed"] += 1
        out["unrevealed_seats"] += len(miss)
        votes = [x[3] for x in r["reveals"]]
        out["of_which_others_already_had_majority"] += has_majority(votes, len(committed))
    return out


def leader_predictability(activations, rotations, rounds):
    """Simple public-data predictors of the leader, against chance."""
    hits = Counter()
    n_pred = Counter()
    last_leader_by_recipient = {}
    seats_by_tx = {r["tx"]: [c[0] for c in r["commits"]] for r in rounds}
    chance = []
    for a in sorted(activations, key=lambda a: a["block"]):
        m = seats_by_tx.get(a["tx"])
        if not m or a["leader"] is None:
            continue
        chance.append(1 / len(m))
        prev = last_leader_by_recipient.get(a["recipient"])
        if prev is not None and prev in m:
            n_pred["previous_leader_of_contract"] += 1
            hits["previous_leader_of_contract"] += prev == a["leader"]
        if a["activator"] in m:
            n_pred["activator"] += 1
            hits["activator"] += a["activator"] == a["leader"]
        first = sorted(m)[0]
        n_pred["lowest_address"] += 1
        hits["lowest_address"] += first == a["leader"]
        last_leader_by_recipient[a["recipient"]] = a["leader"]
    rot_existing = sum(1 for r in rotations if r["new_leader"] in set(r["committee_before"]))
    rot_known = sum(1 for r in rotations if r["committee_before"])
    return {"activations_with_committee": len(chance), "chance_hit_rate": float(np.mean(chance)) if chance else None,
            "predictors": {k: {"cases": n_pred[k], "hits": hits[k],
                               "rate": hits[k] / n_pred[k] if n_pred[k] else None} for k in n_pred},
            "rotations": len(rotations), "rotations_with_committee": rot_known,
            "new_leader_from_previous_committee": rot_existing}


def coverage(obj):
    m = obj.get("meta", {})
    return {"from_block": m.get("from_block"), "to_block": m.get("to_block"), "complete": m.get("complete"),
            "gaps": len(obj.get("gaps", [])), "consensus_logs": len(obj.get("consensus", [])),
            "timestamp_blocks_read": m.get("timestamp_blocks_read"),
            "timestamp_blocks_wanted": m.get("timestamp_blocks_wanted"), "chain_id": m.get("chain_id_reported")}


def analyse(obj, n_sim=2000, write=False):
    rounds_all, rotations, activations = build_rounds(obj)
    rounds = [r for r in rounds_all if complete(r)]
    if not rounds:
        return {"coverage": coverage(obj), "rounds": 0}
    lr = last_revealer_tests(rounds, n_sim=n_sim)
    ranks = _ranks([x[0] for r in rounds for x in r["reveals"]])
    rows = sorted(((ranks[a], v) for a, v in lr["per_validator"].items()), key=lambda t: t[0])
    if write:
        write_csv(HERE / "data" / "collected_last_revealer.csv",
                  ["rank", "seats", "revealed_last", "expected", "z", "p_holm"],
                  [[k, v["seats"], v["last"], round(v["expected"], 2), round(v["z"], 2), f"{v['p_holm']:.3g}"]
                   for k, v in rows])
    lr_public = {k: v for k, v in lr.items() if k != "per_validator"}
    res = {"coverage": coverage(obj), "rounds_seen": len(rounds_all), "rounds_complete": len(rounds),
           "last_revealer": lr_public, "commit_vs_reveal": commit_vs_reveal_order(rounds),
           "last_and_majority": last_and_majority(rounds), "withheld": withheld(rounds_all),
           "leaders": leader_predictability(activations, rotations, rounds)}
    return res


def run(n_sim=2000):
    objs, names = load_files()
    if not objs:
        return {"status": "no collector file in data/collected/; round-level tests not run"}
    merged = {"meta": objs[0].get("meta", {}), "gaps": sum((o.get("gaps", []) for o in objs), []),
              "consensus": sum((o.get("consensus", []) for o in objs), []),
              "block_timestamps": {k: v for o in objs for k, v in (o.get("block_timestamps") or {}).items()}}
    res = analyse(merged, n_sim=n_sim, write=True)
    res["files"] = names
    write_json(HERE / "data" / "collected_summary.json", res)
    return res


# ---------------------------------------------------------------- synthetic data for the tests

def synthetic(n_rounds=600, n_validators=20, late=None, late_strength=0.0, seed=1, copy_last=False):
    """A collector-format object drawn from a known model.

    late: index of a validator that tends to reveal last (with probability late_strength it is
    moved to the end of the reveal order). copy_last: if True, the last revealer's vote is set to
    the majority of the others (a 'copying' validator, impossible under a binding commitment but
    useful to check that the test would see it)."""
    rng = np.random.default_rng(seed)
    vals = ["0x" + format(i + 1, "040x") for i in range(n_validators)]
    logs, blk = [], 1000
    t = "0x" + "0" * 24

    def topic_addr(a):
        return t + a[2:]

    for k in range(n_rounds):
        tx = "0x" + format(k + 1, "064x")
        members = list(rng.choice(n_validators, 5, replace=False))
        leader = members[rng.integers(5)]
        logs.append([blk, 0, "TransactionActivated", [tx, topic_addr(vals[leader])], "0x"])
        data = "0x" + format(32, "064x") + format(5, "064x") + "".join(format(int(vals[m], 16), "064x") for m in members)
        logs.append([blk + 1, 0, "TransactionReceiptProposed", [tx], data])
        corder = list(rng.permutation(members))
        for i, m in enumerate(corder):
            logs.append([blk + 2 + i // 2, i, "VoteCommitted", [tx, topic_addr(vals[m])], "0x"])
        rorder = list(rng.permutation(members))
        if late is not None and late in rorder and rng.random() < late_strength:
            rorder.remove(late)
            rorder.append(late)
        votes = ["A" if rng.random() > 0.08 else "D" for _ in rorder]
        if copy_last:
            c = Counter(votes[:-1]).most_common(1)[0][0]
            votes[-1] = c
        code = {"A": 1, "D": 4, "T": 3}
        for i, (m, v) in enumerate(zip(rorder, votes)):
            data = "0x" + format(code[v], "064x") + format(int(i == 4), "064x") + format(0, "064x")
            logs.append([blk + 6 + i, i, "VoteRevealed", [tx, topic_addr(vals[m])], data])
        blk += 20
    return {"format": "reveal-timing-collector/1", "meta": {"from_block": 1000, "to_block": blk, "complete": True},
            "gaps": [], "consensus": logs, "staking": [], "block_timestamps": {}}
