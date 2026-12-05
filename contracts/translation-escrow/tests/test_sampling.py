"""The seed rule and the sample, recomputed here without the contract's code where possible."""
import hashlib
from collections import Counter

from conftest import read, sha

ES = "faithful/direct-mode.es.md"


def seed(job_id, salt, tsha):
    return hashlib.sha256(f"translation-escrow/v1|{job_id}|{salt}|{tsha}".encode()).hexdigest()


def sample(seed_hex, n, k):
    keys = sorted(range(n), key=lambda i: (hashlib.sha256(f"{seed_hex}|{i}".encode()).hexdigest(), i))
    return sorted(keys[:min(k, n)])


def test_evaluate_uses_the_preregistered_seed_rule(te):
    jid = te.create(k=3)
    text = read(ES)
    te.submit(jid, text)
    te.judge(text)
    te.evaluate(jid)
    job = te.c.get_job(jid)
    assert job["seed"] == seed(jid, "s3cret", sha(text))
    assert job["sample"] == sample(job["seed"], 7, 3) == [v["i"] for v in job["verdicts"]]
    assert te.c.preview_sample(jid, "s3cret", sha(text)) == job["sample"]


def test_salt_and_translation_both_move_the_sample(te):
    jid = te.create(k=3)
    a = te.c.preview_sample(jid, "s3cret", "a" * 64)
    assert len({tuple(te.c.preview_sample(jid, f"salt{i}", "a" * 64)) for i in range(20)}) > 5
    assert len({tuple(te.c.preview_sample(jid, "s3cret", c * 64)) for c in "0123456789abcdef"}) > 5
    assert te.c.preview_sample(jid, "s3cret", "a" * 64) == a


def test_k_larger_than_n_takes_every_passage(te):
    assert te.m.sample_of("x", 4, 12) == [0, 1, 2, 3]


def test_each_passage_is_drawn_about_k_over_n_of_the_time(te):
    n, k, runs = 7, 3, 12000
    counts = Counter()
    for s in range(runs):
        counts.update(te.m.sample_of(seed(1, f"salt{s}", "b" * 64), n, k))
    freqs = [counts[i] / runs for i in range(n)]
    assert all(abs(f - k / n) <= 0.03 for f in freqs), freqs


def test_contract_and_independent_sampler_agree(te):
    for s in range(200):
        sd = seed(5, f"x{s}", "c" * 64)
        assert te.m.sample_of(sd, 9, 4) == sample(sd, 9, 4)
        assert te.m.seed_of(5, f"x{s}", "c" * 64) == sd


def test_settle_amounts_always_add_up(te):
    for amount in (1, 7, 1000, 10**18 + 3):
        for k in range(1, 13):
            for kept in range(k + 1):
                for bps in (5000, 7500, 10000):
                    st, paid, ref = te.m.settle_amounts(amount, kept, k, bps)
                    assert paid + ref == amount and paid >= 0 and ref >= 0
                    assert (st == "PASS") == (kept == k)
                    assert st != "PARTIAL" or kept * 10000 >= bps * k
