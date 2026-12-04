"""Runner on a mocked studionet: planning, sending within budget, resume by hash, scoring."""
import json
import os

import pytest

from mock import MockTransport
from glmorph import subjects as SUBJ
from glmorph.relations import LIVE_RELATIONS
from glmorph.runner import plan, Store, Runner, Budget, observations, score, summarize, dissent_vs_flip, state

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEEDS = json.load(open(os.path.join(ROOT, "seeds", "seeds.json")))


@pytest.fixture(scope="module")
def subs():
    return SUBJ.build(SEEDS)


def jury_judge(method, args):
    """Answers 'yes' unless the text contains 'weather' (the irrelevant sentence) -> a scripted flip,
    and disagrees once on names."""
    q, text = args
    if "weather" in text:
        return "no", ("agree", "agree", "disagree", "agree"), "accepted", 1
    if "Grace" in text:
        return "yes", ("agree", "disagree", "disagree", "agree"), "accepted", 2
    return "yes", ("agree",) * 4, "accepted", 1


def make_runner(tmp_path, transport, max_tx=100):
    store = Store(str(tmp_path / "runs.jsonl"), str(tmp_path / "tx"))
    r = Runner(transport, store, Budget(max_tx, 0), poll_s=0, max_wait_s=5, log=lambda m: None)
    r.sleep = lambda s: None
    return r, store


def test_plan_skips_collapsed_and_not_applicable(subs):
    subj, seeds = subs["jury_judge"]
    jobs = plan(subj, seeds, LIVE_RELATIONS, controls=2)
    ws = [j for j in jobs if j["relation"] == "whitespace"]
    assert ws and all(not j["send"] for j in ws)
    assert all(it["collapsed"] for j in ws for it in j["items"])
    orig = [j for j in jobs if j["variant"] == "original"]
    assert len(orig) == len(seeds) and all(j["send"] for j in orig)


def test_batch_subject_groups_four(subs):
    subj, seeds = subs["proposal_guard"]
    jobs = plan(subj, seeds, LIVE_RELATIONS, controls=2)
    assert all(len(j["items"]) == 4 for j in jobs)
    args = subj.args([(it["seed"], it["text"]) for it in jobs[0]["items"]])
    assert args[0] == "guard" and len(json.loads(args[1])) == 4


def test_run_score_and_flips(tmp_path, subs):
    subj, seeds = subs["jury_judge"]
    jobs = plan(subj, seeds, LIVE_RELATIONS, controls=2)
    t = MockTransport(jury_judge)
    runner, store = make_runner(tmp_path, t)
    runner.run(subj, "0xC0FFEE", jobs)
    n_send = sum(1 for j in jobs if j["send"])
    assert len(t.sent) == n_send
    rows = observations(subj, jobs, store.records(), store.load_tx)
    sc = score(rows)
    irr = [s for s in sc if s["relation"] == "irrelevant"]
    assert irr and all(s["flip"] for s in irr)
    ctl = [s for s in sc if s["kind"] == "control"]
    assert ctl and not any(s["flip"] for s in ctl)
    names = {s["seed"]: s for s in sc if s["relation"] == "names"}
    assert names["rule-a9070b4e"]["consensus_change"] and not names["rule-a9070b4e"]["flip"]
    assert not names["rule-3626e3fd"]["consensus_change"]
    table = {(r["subject"], r["relation"]): r for r in summarize(sc, rows)}
    assert table[("jury_judge", "irrelevant")]["flips"]["k"] == 4
    assert table[("jury_judge", "whitespace")]["collapsed_by_contract"] == 4


def test_resume_looks_up_by_hash_and_never_resends(tmp_path, subs):
    subj, seeds = subs["eq_bench"]
    jobs = plan(subj, seeds, LIVE_RELATIONS, controls=1)
    t = MockTransport(lambda m, a: ({"days": 30}, ("agree",) * 4, "accepted", 1))
    runner, store = make_runner(tmp_path, t)
    first = [j for j in jobs if j["send"]][0]
    store.append({"kind": "sent", "job": first["job"], "hash": "0xfeed", "at": "x"})
    t.txs["0xfeed"] = __import__("mock").tx("0xfeed", {"days": 30})
    runner.run(subj, "0xC0FFEE", jobs)
    assert all(h != "0xfeed" for _, h in t.sent)
    assert not any(first["job"] == r["job"] and r["kind"] == "sent" and r["hash"] != "0xfeed" for r in store.records())
    assert state(store.records())[first["job"]]["done"]
    before = len(t.sent)
    runner.run(subj, "0xC0FFEE", jobs)           # everything done: nothing sent again
    assert len(t.sent) == before


def test_budget_caps_sends(tmp_path, subs):
    subj, seeds = subs["jury_judge"]
    jobs = plan(subj, seeds, LIVE_RELATIONS)
    t = MockTransport(jury_judge)
    runner, store = make_runner(tmp_path, t, max_tx=3)
    runner.run(subj, "0xC0FFEE", jobs)
    assert len(t.sent) == 3


def test_undetermined_counts_as_no_consensus(tmp_path, subs):
    subj, seeds = subs["jury_judge"]
    jobs = [j for j in plan(subj, seeds[:1], ["reorder"], controls=0)]

    def judge(m, a):
        return ("yes", ("agree",) * 4, "accepted", 1) if "Oliver is from North Dakota. Henry" not in a[1] \
            else ("no", ("disagree",) * 4, "undetermined", 4)
    t = MockTransport(judge)
    runner, store = make_runner(tmp_path, t)
    runner.run(subj, "0xC0FFEE", jobs)
    sc = score(observations(subj, jobs, store.records(), store.load_tx))
    assert sc[0]["label"] == "NO_CONSENSUS" and sc[0]["flip"] and sc[0]["consensus_change"]


def test_dissent_table(tmp_path, subs):
    subj, seeds = subs["jury_judge"]
    jobs = plan(subj, seeds, LIVE_RELATIONS, controls=1)

    def judge(m, a):
        q, text = a
        contested = "William" in text or "Tunde" in text
        flip = contested and "weather" in text
        return ("no" if flip else "yes"), (("agree", "disagree", "agree", "agree") if contested else ("agree",) * 4), "accepted", 1
    t = MockTransport(judge)
    runner, store = make_runner(tmp_path, t)
    runner.run(subj, "0xC0FFEE", jobs)
    rows = observations(subj, jobs, store.records(), store.load_tx)
    d = dissent_vs_flip(score(rows), rows)
    assert (d["contested_flip"], d["contested_noflip"], d["calm_flip"], d["calm_noflip"]) == (1, 0, 0, 3)


def test_majority_baseline_absorbs_an_outlier_original(tmp_path, subs):
    """If the original run is the odd one out, relations that agree with the two controls are not flips."""
    subj, seeds = subs["eq_bench"]
    jobs = plan(subj, seeds[:1], ["reorder"], controls=2)
    calls = {"n": 0}

    def judge(m, a):
        calls["n"] += 1
        return ({"days": 31} if calls["n"] == 1 else {"days": 30}), ("agree",) * 4, "accepted", 1
    t = MockTransport(judge)
    runner, store = make_runner(tmp_path, t)
    runner.run(subj, "0xC0FFEE", jobs)
    rows = observations(subj, jobs, store.records(), store.load_tx)
    rel = [s for s in score(rows) if s["kind"] == "relation"][0]
    assert rel["flip"] and not rel["flip_majority"] and rel["seed_unstable"]


def test_canceled_is_looked_up_then_resent_once(tmp_path, subs):
    subj, seeds = subs["eq_bench"]
    jobs = [j for j in plan(subj, seeds[:1], [], controls=0)]
    import mock as M
    t = MockTransport(lambda m, a: ({"days": 30}, ("agree",) * 4, "accepted", 1))
    runner, store = make_runner(tmp_path, t)
    store.append({"kind": "sent", "job": jobs[0]["job"], "hash": "0xdead", "at": "x"})
    c = M.tx("0xdead", None)
    c["lifecycle"] = {"state": "canceled"}
    c["consensus_history"] = {"consensus_results": []}
    t.txs["0xdead"] = c
    runner.run(subj, "0xC0FFEE", jobs)
    kinds = [r["kind"] for r in store.records()]
    assert kinds == ["sent", "canceled", "sent", "decided"]
    assert len(t.sent) == 1 and state(store.records())[jobs[0]["job"]]["done"]
