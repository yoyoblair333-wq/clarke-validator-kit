#!/usr/bin/env python3
"""Reference implementation of the appeal-slot protocol in SPEC.md (standard library only).

Written from SPEC.md, separately from the TLA+ modules. It uses real addresses, a SHA-256
lottery over an eligibility snapshot, and an integer ledger in which every movement of funds
is a transfer between named accounts.

    python3 scripts/slots_ref.py          -> exhaustive verdicts on every pre-registered run,
                                             compared with data/tlc/runs.json; writes data/reference.json
"""
import hashlib, itertools, json, os, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOMAIN = b"appeal-slots/v1"
ZERO = bytes(32)


# ---------------------------------------------------------------------------------------------
# Registry and lottery (SPEC §2-3)
class Registry:
    def __init__(self):
        self.entries = []          # registration order
        self.snapshots = {}        # tx_id -> tuple of addresses

    def register(self, addr):
        if addr not in self.entries:
            self.entries.append(addr)

    def snapshot(self, tx_id):
        """Taken in the activation block; later registrations do not count for tx_id."""
        self.snapshots.setdefault(tx_id, tuple(sorted(self.entries)))
        return self.snapshots[tx_id]


def enc(v):
    return ZERO if v is None else hashlib.sha256(b"input" + int(v).to_bytes(8, "big")).digest()


def seed_of(tx_id, rnd, inputs):
    """inputs: committed randomness values, None where withheld (the public fallback is ZERO)."""
    h = hashlib.sha256(DOMAIN + tx_id.encode() + rnd.to_bytes(4, "big"))
    for v in inputs:
        h.update(enc(v))
    return h.digest()


def slot_order(seed, eligible):
    return sorted(eligible, key=lambda a: hashlib.sha256(seed + a.encode()).digest())


# ---------------------------------------------------------------------------------------------
# Ledger
class Ledger:
    def __init__(self, balances):
        self.bal = dict(balances)
        self.total = sum(self.bal.values())
        self.conserved_every_step = True

    def move(self, src, dst, amt):
        if amt == 0:
            return
        self.bal[src] = self.bal.get(src, 0) - amt
        self.bal[dst] = self.bal.get(dst, 0) + amt
        if sum(self.bal.values()) != self.total:
            self.conserved_every_step = False


# ---------------------------------------------------------------------------------------------
# One decision's window (SPEC §4-5)
class Decision:
    def __init__(self, order, pool, members, bond, zeta, F, L, W, rule, guard=True, payout_rule="dust"):
        """order: addresses in slot order; pool: the pool's address (or None);
        members: {member address: contribution} for the pool; bond: B for this rung;
        zeta: (num, den) return on a successful appeal."""
        self.order, self.pool, self.members = list(order), pool, dict(members)
        self.B, self.zeta = bond, zeta
        self.F, self.L, self.W, self.rule, self.guard, self.payout_rule = F, L, W, rule, guard, payout_rule
        assert pool is None or sum(members.values()) == bond
        self.profit = (bond * zeta[0]) // zeta[1]
        bal = {a: bond for a in order if a != pool}
        bal.update({m: 0 for m in members})
        if pool is not None:
            bal["escrow:" + pool] = bond
        bal["sender"] = self.profit
        bal["jury"] = 0
        for a in order:
            bal["lock:" + a] = 0
        self.ledger = Ledger(bal)
        self.admitted, self.submitted = [], set()
        self.inflight = {}          # address -> (sent, lands)
        self.dup = self.late = 0
        self.outcome, self.settled = None, False

    def slot(self, a):
        return self.order.index(a) + 1

    def may_file(self, a, t):
        j = self.slot(a)
        if self.rule == "open":
            return True
        if j > self.F + 1 or t < (j - 1) * self.L:
            return False
        return self.rule == "cum" or t < j * self.L

    def ready(self, a, t, willing, absent):
        return (a in willing and a not in absent and a not in self.submitted and not self.admitted
                and t < self.W and self.may_file(a, t))

    def send(self, a, t, latency):
        self.submitted.add(a)
        src = ("escrow:" + a) if a == self.pool else a
        self.ledger.move(src, "lock:" + a, self.B)
        self.inflight[a] = (t, t + latency)

    def land(self, a, t):
        del self.inflight[a]
        if (not self.guard or not self.admitted) and t < self.W and self.may_file(a, t):
            self.admitted.append(a)
        else:
            if self.admitted:
                self.dup += 1
            else:
                self.late += 1
            dst = ("escrow:" + a) if a == self.pool else a
            self.ledger.move("lock:" + a, dst, self.ledger.bal["lock:" + a])

    def run(self, willing, absent, latency, schedule):
        """Run the window tick by tick. schedule says how same-tick events are ordered:
          'land_first'  -- landings, then sends; landings in the order they were sent
          'send_first'  -- sends, then landings; landings in the order they were sent
          'send_first_newest' -- sends, then landings; the most recently sent lands first
                               (a block that orders by fee, not by arrival; added after the
                               pre-registered comparison, see RESULTS.md)"""
        for t in range(self.W + 1):
            while True:
                changed = False
                phases = ("land", "send") if schedule == "land_first" else ("send", "land")
                newest = schedule == "send_first_newest"
                for ph in phases:
                    if ph == "land":
                        # at the window's end everything still in flight lands (latency is capped there)
                        due = sorted(((s, a) for a, (s, d) in self.inflight.items() if d == t or t == self.W),
                                     reverse=newest)
                        for _, a in due:
                            self.land(a, t); changed = True
                    else:
                        for a in self.order:
                            if self.ready(a, t, willing, absent):
                                self.send(a, t, latency[a]); changed = True
                if not changed:
                    break
        assert not self.inflight

    def settle(self, outcome):
        """outcome: 'win' or 'lose' when an appeal was admitted (ignored otherwise)."""
        lg = self.ledger
        self.outcome = outcome if self.admitted else "none"
        for a in self.admitted:
            if self.outcome == "lose":
                lg.move("lock:" + a, "jury", lg.bal["lock:" + a])
            elif a != self.pool:
                lg.move("lock:" + a, a, lg.bal["lock:" + a])
                lg.move("sender", a, self.profit)
            else:
                paid = self.B + self.profit
                lg.move("sender", "lock:" + a, self.profit)
                shares = {m: (paid * c) // self.B for m, c in self.members.items()}
                for m, v in shares.items():
                    lg.move("lock:" + a, m, v)
                if self.payout_rule == "dust":
                    top = sorted(self.members, key=lambda m: (-self.members[m], m))[0]
                    lg.move("lock:" + a, top, lg.bal["lock:" + a])
        if self.pool is not None and lg.bal["escrow:" + self.pool] > 0:
            for m, c in self.members.items():
                lg.move("escrow:" + self.pool, m, c)
        self.settled = True

    # ---- properties, from the ledger ---------------------------------------------------------
    def properties(self, willing, absent):
        bal, actors = self.ledger.bal, set(self.order)
        r = {}
        r["P1a"] = (not (set(willing) - set(absent))) or bool(self.admitted)
        r["P1b"] = (not (set(willing) == actors and set(absent) != actors)) or bool(self.admitted)
        r["P2"] = len(self.admitted) <= 1
        r["P2s"] = self.dup == 0
        r["P4a"] = self.ledger.conserved_every_step and sum(bal.values()) == self.ledger.total
        r["P4b"] = all(v == 0 for k, v in bal.items() if k.startswith("lock:") or k.startswith("escrow:"))
        ok = all(bal[a] == self.B for a in self.order if a != self.pool and a not in self.admitted)
        if self.pool is not None:
            paid = self.B + self.profit
            if self.pool not in self.admitted:
                ok = ok and all(bal[m] == c for m, c in self.members.items())
            elif self.outcome == "win":
                ok = ok and all(bal[m] >= (paid * c) // self.B for m, c in self.members.items())
            else:
                ok = ok and all(bal[m] == 0 for m in self.members)
        r["P4c"] = ok
        return r


# ---------------------------------------------------------------------------------------------
# Exhaustive verdicts on the pre-registered constants
def subsets(xs, maxlen=None):
    xs = list(xs)
    for r in range((len(xs) if maxlen is None else min(maxlen, len(xs))) + 1):
        yield from itertools.combinations(xs, r)


PREREG_SCHEDULES = ("land_first", "send_first")
ALL_SCHEDULES = ("land_first", "send_first", "send_first_newest")


def verdicts_window(c, schedules=PREREG_SCHEDULES):
    K = c["K"]
    names = ["pool"] + [f"0x{i:040x}" for i in range(2, K + 1)]
    members = {"m1": c["C1"], "m2": c["C2"]}
    bad = {k: 0 for k in ["P1a", "P1b", "P2", "P2s", "P4a", "P4b", "P4c"]}
    runs = 0
    for order in itertools.permutations(names):
        for willing in subsets(names):
            for absent in subsets(names, c["MaxAbsent"]):
                for lats in itertools.product(range(c["MaxLat"] + 1), repeat=K):
                    latency = dict(zip(names, lats))
                    for schedule in schedules:
                        for outcome in ("win", "lose"):
                            d = Decision(order, "pool", members, c["C1"] + c["C2"], (c["ZN"], c["ZD"]),
                                         c["F"], c["L"], c["W"], c["Rule"], c["Guard"], c["PayoutRule"])
                            d.run(set(willing), set(absent), latency, schedule)
                            d.settle(outcome)
                            runs += 1
                            for k, ok in d.properties(willing, absent).items():
                                if not ok:
                                    bad[k] += 1
    return runs, {k: ("violated" if v else "holds") for k, v in bad.items()}, bad


def reach_seed(c, vals, adv, closes):
    """Slot-1 holders the adversary can reach, by design, using the SHA-256 lottery."""
    K, S, M = c["K"], c["S"], c["M"]
    N = c["N"]
    honest_ids = [f"0x{i:040x}" for i in range(1, K + 1)]
    sybils = [f"0xsybil{i}" for i in range(1, S + 1)]
    for n_close in closes:
        out_design, out_commit = set(), set()
        reg = Registry()
        for a in honest_ids + sybils[:n_close]:
            reg.register(a)
        snap = reg.snapshot("tx")
        if c["Design"] == "late" or c["GuardBug"]:
            sets = [tuple(sorted(honest_ids + sybils[:n])) for n in range(n_close, S + 1)]
        else:
            for a in sybils[n_close:]:
                reg.register(a)                  # registered after activation: not in the snapshot
            sets = [reg.snapshot("tx")]
            assert sets[0] == snap
        for wh in subsets(adv):
            inputs = [None if r in wh else vals[r - 1] for r in range(1, N + 1)]
            out_commit.add(slot_order(seed_of("tx", 0, inputs), snap)[0])
            for E in sets:
                out_design.add(slot_order(seed_of("tx", 0, inputs), E)[0])
        if c["Design"] == "free":
            last = max(adv)
            for v in range(M):
                for wh in subsets([r for r in adv if r != last]):
                    inputs = [None if r in wh else (v if r == last else vals[r - 1]) for r in range(1, N + 1)]
                    out_design.add(slot_order(seed_of("tx", 0, inputs), snap)[0])
        yield n_close, out_design, out_commit


def verdicts_seed(c):
    bad = {"P3": 0, "P3r": 0}
    runs = 0
    for vals in itertools.product(range(c["M"]), repeat=c["N"]):
        for adv in itertools.combinations(range(1, c["N"] + 1), c["AdvN"]):
            for n_close, design, commit in reach_seed(c, vals, adv, range(c["S"] + 1)):
                runs += 1
                if len(design) > 2 ** c["AdvN"]:
                    bad["P3"] += 1
                if not design <= commit:
                    bad["P3r"] += 1
    return runs, {k: ("violated" if v else "holds") for k, v in bad.items()}, bad


def main():
    P = json.load(open(os.path.join(HERE, "prereg.json")))
    tlc = json.load(open(os.path.join(HERE, "data", "tlc", "runs.json")))
    out = {}
    for label, schedules in (("preregistered", PREREG_SCHEDULES), ("posthoc_three_schedules", ALL_SCHEDULES)):
        res, agree, total = {}, 0, 0
        for run in P["runs"]:
            c = dict(P["slot_appeal_base"]) if run["module"] == "SlotAppeal" else {}
            c.update(run["config"])
            if run["module"] == "SlotAppeal":
                n, v, bad = verdicts_window(c, schedules)
            else:
                n, v, bad = verdicts_seed(c)
            cmp = {k: (v[k] == tlc[run["id"]]["verdicts"][k]) for k in v}
            agree += sum(cmp.values()); total += len(cmp)
            res[run["id"]] = {"scenarios": n, "verdicts": v, "violating_scenarios": bad, "agrees_with_tlc": cmp}
            print(label, run["id"], n, {k: x for k, x in v.items() if x != "holds"},
                  "agree" if all(cmp.values()) else cmp, flush=True)
        out[label] = {"schedules": list(schedules), "runs": res, "agree": agree, "total": total}
        print(f"{label}: verdicts agreeing with TLC: {agree}/{total}")
    json.dump(out, open(os.path.join(HERE, "data", "reference.json"), "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
