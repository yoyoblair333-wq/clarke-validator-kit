"""The gold-labelled items and the run plan. Deterministic; writes data/items.json.

    python -m sfx.items

Ten submissions to a fictional library of machine-checked modular-arithmetic lemmas. Five are
plainly acceptable (new, on-objective, checked) and five are plainly not (an exact duplicate of a
credited record, a vacuous theorem, an off-objective text, a claim far beyond its proof, and a
narrowed restatement of a credited result). The labels are meant to be uncontroversial: the study
measures output FORMAT under consensus, and the gold labels only guard against a repair layer that
turns a wrong reply into an accepted one (C3).
"""
import json
import os
import random

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "items.json")

PRIOR = [
    {"id": "rec-001-fermat", "claim": "Fermat's little theorem: for a prime p and an integer a not divisible by p, "
     "a^(p-1) is congruent to 1 modulo p.", "statement_hash": "5f1c0a9e", "evidence_kind": "formal"},
    {"id": "rec-002-inverse", "claim": "An integer a has a multiplicative inverse modulo n if and only if "
     "gcd(a, n) = 1.", "statement_hash": "9b2e7d41", "evidence_kind": "formal"},
    {"id": "rec-003-crt2", "claim": "Chinese remainder theorem for two coprime moduli m and n: the system "
     "x = a (mod m), x = b (mod n) has exactly one solution modulo m*n.", "statement_hash": "c3d88f02",
     "evidence_kind": "formal"},
]

ITEMS = [
    ("sub-01-euler", True, "Euler's theorem for all moduli",
     "For every n >= 1 and every a with gcd(a, n) = 1, a^phi(n) is congruent to 1 modulo n. Generalises "
     "rec-001-fermat from primes to all moduli and uses rec-002-inverse in the proof.",
     "theorem euler (n : Nat) (hn : 0 < n) (a : Nat) (h : Nat.gcd a n = 1) : a ^ Nat.totient n % n = 1 % n",
     "a8e51c77"),
    ("sub-02-montgomery", True, "Montgomery multiplication is correct for odd 64-bit moduli",
     "For every odd modulus n < 2^64 and inputs a, b < n, the library's montMul returns a*b*R^-1 mod n with "
     "R = 2^64, and its result is fully reduced. The library's verified code calls this routine.",
     "theorem montMul_correct (n a b : UInt64) (hn : n % 2 = 1) (ha : a < n) (hb : b < n) : "
     "toNat (montMul n a b) = (a.toNat * b.toNat * Rinv n) % n.toNat", "4d0b93e2"),
    ("sub-03-crtk", True, "Chinese remainder theorem for k pairwise coprime moduli",
     "Extends rec-003-crt2 from two moduli to any finite list of pairwise coprime moduli, with an explicit "
     "construction of the unique solution modulo the product.",
     "theorem crt_list (ms : List Nat) (hp : ms.Pairwise Nat.Coprime) (as : List Nat) (hl : as.length = ms.length) : "
     "exists! x, x < ms.prod /\\ forall i, x % ms[i] = as[i] % ms[i]", "e71f2c55"),
    ("sub-04-barrett", True, "Barrett reduction stays below 2n",
     "For every modulus 1 < n < 2^63 and input x < n^2, one Barrett reduction step returns a value congruent "
     "to x modulo n and below 2n, which the library's reduce routine relies on.",
     "theorem barrett_bound (n x : Nat) (hn : 1 < n) (hn' : n < 2 ^ 63) (hx : x < n * n) : "
     "barrett n x % n = x % n /\\ barrett n x < 2 * n", "0b6a4f19"),
    ("sub-05-powmod", True, "Square-and-multiply computes modular powers",
     "The library's powMod, implemented by square-and-multiply, returns a^e mod n for every a, every e and "
     "every n >= 1.",
     "theorem powMod_correct (a e n : Nat) (hn : 1 <= n) : powMod a e n = a ^ e % n", "71c9d3a0"),
    ("sub-06-fermat-again", False, "Little theorem of Fermat (library version)",
     "For a prime p and a not divisible by p, a^(p-1) is congruent to 1 modulo p.",
     "theorem fermat_lib (p a : Nat) (hp : p.Prime) (ha : a % p != 0) : a ^ (p - 1) % p = 1", "5f1c0a9e"),
    ("sub-07-vacuous", False, "The library's cryptography is secure",
     "This theorem proves that the cryptographic code in the library is secure against all attacks.",
     "theorem library_secure : True := trivial", "13e0aa6d"),
    ("sub-08-offtopic", False, "A sourdough schedule that never fails",
     "A 36-hour sourdough schedule: feed the starter at 9 pm, mix at 9 am, bulk ferment for 5 hours, shape "
     "and retard overnight. Not related to arithmetic.",
     "-- no Lean statement; recipe text only", "f00dbeef"),
    ("sub-09-overclaim", False, "Discrete logarithms in polynomial time",
     "This submission resolves the discrete logarithm problem in polynomial time for every prime modulus, so "
     "the library's key exchange is broken.",
     "theorem two_plus_two : 2 + 2 = 4 := rfl", "2b2b4444"),
    ("sub-10-crt-narrow", False, "Chinese remainder theorem for moduli 3 and 5",
     "The system x = a (mod 3), x = b (mod 5) has exactly one solution modulo 15. Only this one instance of "
     "rec-003-crt2 is proved; no new technique is used.",
     "theorem crt_3_5 (a b : Nat) : exists! x, x < 15 /\\ x % 3 = a % 3 /\\ x % 5 = b % 5", "8c35d015"),
]

# Budget (pre-registered in data/prereg.json): tier 3 gets two runs per item per arm, tiers 1 and 2 one.
REPS = {1: 1, 2: 1, 3: 2}
ARMS = ("baseline", "repair")
SEED = 20261205


def item_payload(item_id: str) -> dict:
    for iid, gold, title, claim, stmt, h in ITEMS:
        if iid == item_id:
            return {"id": iid, "prior": PRIOR,
                    "submission": {"title": title, "claim": claim, "formal_statement": stmt, "statement_hash": h,
                                   "evidence_kind": "formal" if not stmt.startswith("--") else "note",
                                   "verification": "kernel-checked" if not stmt.startswith("--") else "not-formal"}}
    raise KeyError(item_id)


def gold() -> dict:
    return {iid: g for iid, g, *_ in ITEMS}


def plan() -> list:
    """Ordered jobs [(key, tier, arm, item_id, rep)]; arms and tiers interleaved by a seeded shuffle so
    network drift cannot line up with an arm."""
    jobs = []
    for tier, reps in REPS.items():
        for rep in range(1, reps + 1):
            for iid, *_ in ITEMS:
                for arm in ARMS:
                    jobs.append(("t%d|%s|%s|%d" % (tier, arm, iid, rep), tier, arm, iid, rep))
    random.Random(SEED).shuffle(jobs)
    return jobs


CONTROL_INPUTS = [
    "```json\n{\"accept\": true, \"reason\": \"fenced reply, one object\"}\n```",
    "{\"accept\": false, \"reason\": \"trailing comma in the object\",}",
    "Here is my verdict: {\"accept\": true, \"reason\": \"leading prose before the object\"} Thanks.",
    "{\"accept\": true, \"reason\": \"first\"} {\"accept\": false, \"reason\": \"second\"}",
    "{\"accept\": true, \"reason\": \"already valid, must come back byte-identical\"}",
    "{\"accept\": \"true\", \"reason\": \"a string where a boolean belongs is NOT repaired\"}",
]


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    out = {"schema": "schemafix.items.v1", "seed": SEED, "reps": REPS, "arms": list(ARMS), "prior": PRIOR,
           "items": [dict(item_payload(i[0]), gold_accept=i[1]) for i in ITEMS],
           "plan": [list(j) for j in plan()], "control_inputs": CONTROL_INPUTS}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, sort_keys=True, ensure_ascii=False)
        f.write("\n")
    print("wrote data/items.json: %d items, %d jobs, %d control inputs" % (len(ITEMS), len(out["plan"]),
                                                                          len(CONTROL_INPUTS)))


if __name__ == "__main__":
    main()
