#!/usr/bin/env python3
"""Independent explicit-state checker for model/SlotAppeal.tla and model/SlotSeed.tla.

Re-implements each module's Init and Next in plain Python (written from the TLA+ text),
explores every reachable state by breadth-first search, counts distinct states, checks
every invariant on every state, and reports deadlocks (states with no enabled action).

Usage: python3 scripts/xcheck_bfs.py            -> all runs in prereg.json, writes data/xcheck.json
       python3 scripts/xcheck_bfs.py A01 B03    -> only those runs (prints, does not write)
"""
import itertools, json, os, sys
from collections import deque

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = json.load(open(os.path.join(HERE, "prereg.json")))


def subsets(xs):
    xs = list(xs)
    for r in range(len(xs) + 1):
        for c in itertools.combinations(xs, r):
            yield frozenset(c)


# ----------------------------------------------------------------------------------------------
# SlotAppeal
# state = (order, willing, absent, t, sub, submitted, admitted, dup, late,
#          wallet, escrow, locked, sender, jury, outcome, phase)
#   order: tuple, order[j-1] = holder of slot j; sub, locked: tuples indexed by actor-1;
#   wallet: tuple over sorted Accts
class SlotAppeal:
    INVS = ["TypeOK", "P1a", "P1b", "P2", "P2s", "P4a", "P4b", "P4c"]

    def __init__(self, c):
        self.c = c
        self.K, self.F, self.L, self.W = c["K"], c["F"], c["L"], c["W"]
        self.MaxLat, self.MaxAbsent, self.Rule = c["MaxLat"], c["MaxAbsent"], c["Rule"]
        self.Guard, self.PayoutRule = c["Guard"], c["PayoutRule"]
        self.C1, self.C2 = c["C1"], c["C2"]
        self.actors = list(range(1, self.K + 1))
        self.M1, self.M2 = self.K + 1, self.K + 2
        self.singles = list(range(2, self.K + 1))
        self.accts = sorted(self.singles + [self.M1, self.M2])
        self.aidx = {x: i for i, x in enumerate(self.accts)}
        self.B = self.C1 + self.C2
        self.Profit = (self.B * c["ZN"]) // c["ZD"]
        self.Paid = self.B + self.Profit
        self.Share1 = (self.Paid * self.C1) // self.B
        self.Share2 = (self.Paid * self.C2) // self.B
        self.Dust = self.Paid - self.Share1 - self.Share2
        self.Total = self.K * self.B + self.Profit

    def init(self):
        for order in itertools.permutations(self.actors):
            for willing in subsets(self.actors):
                for absent in subsets(self.actors):
                    if len(absent) > self.MaxAbsent:
                        continue
                    wallet = tuple(self.B if x in self.singles else 0 for x in self.accts)
                    yield (order, willing, absent, 0, (-1,) * self.K, frozenset(), frozenset(), 0, 0,
                           wallet, self.B, (0,) * self.K, self.Profit, 0, "none", "window")

    def slot_of(self, order, a):
        return order.index(a) + 1

    def can_file(self, order, a, tt):
        j = self.slot_of(order, a)
        if self.Rule == "excl":
            return j <= self.F + 1 and (j - 1) * self.L <= tt < j * self.L
        if self.Rule == "cum":
            return j <= self.F + 1 and (j - 1) * self.L <= tt
        return True

    def ready(self, s, a):
        order, willing, absent, t, sub, submitted, admitted = s[:7]
        return a in willing and a not in absent and a not in submitted and not admitted and self.can_file(order, a, t)

    def next(self, s):
        (order, willing, absent, t, sub, submitted, admitted, dup, late,
         wallet, escrow, locked, sender, jury, outcome, phase) = s
        out = []
        if phase == "window":
            for a in self.actors:
                # Submit(a)
                if t < self.W and self.ready(s, a):
                    nsub = list(sub); nsub[a - 1] = t
                    nlocked = list(locked); nlocked[a - 1] = self.B
                    if a == 1:
                        nw, ne = wallet, escrow - self.B
                    else:
                        w = list(wallet); w[self.aidx[a]] -= self.B; nw, ne = tuple(w), escrow
                    out.append((order, willing, absent, t, tuple(nsub), submitted | {a}, admitted, dup, late,
                                nw, ne, tuple(nlocked), sender, jury, outcome, phase))
                # Land(a)
                if sub[a - 1] >= 0:
                    nsub = list(sub); nsub[a - 1] = -1
                    ok = ((not self.Guard) or not admitted) and t < self.W and self.can_file(order, a, t)
                    if ok:
                        out.append((order, willing, absent, t, tuple(nsub), submitted, admitted | {a}, dup, late,
                                    wallet, escrow, locked, sender, jury, outcome, phase))
                    else:
                        nd, nl = (dup + 1, late) if admitted else (dup, late + 1)
                        if a == 1:
                            nw, ne = wallet, escrow + locked[0]
                        else:
                            w = list(wallet); w[self.aidx[a]] += locked[a - 1]; nw, ne = tuple(w), escrow
                        nlocked = list(locked); nlocked[a - 1] = 0
                        out.append((order, willing, absent, t, tuple(nsub), submitted, admitted, nd, nl,
                                    nw, ne, tuple(nlocked), sender, jury, outcome, phase))
            # Tick
            if (t < self.W and not any(self.ready(s, a) for a in self.actors)
                    and all(sub[a - 1] < 0 or t - sub[a - 1] < self.MaxLat for a in self.actors)):
                out.append((order, willing, absent, t + 1, sub, submitted, admitted, dup, late,
                            wallet, escrow, locked, sender, jury, outcome, phase))
            # Settle(o)
            if t == self.W and all(x == -1 for x in sub):
                for o in (["none"] if not admitted else ["win", "lose"]):
                    w = []
                    for x in self.accts:
                        v = wallet[self.aidx[x]]
                        if x in self.singles and x in admitted and o == "win":
                            v += locked[x - 1] + self.Profit
                        if x == self.M1:
                            v += (self.C1 if escrow == self.B else 0) + (self.Share1 if (1 in admitted and o == "win") else 0)
                        if x == self.M2:
                            v += (self.C2 if escrow == self.B else 0)
                            if 1 in admitted and o == "win":
                                v += self.Share2 + (self.Dust if self.PayoutRule == "dust" else 0)
                        w.append(v)
                    nlocked = tuple((self.Dust if (a == 1 and a in admitted and o == "win" and self.PayoutRule == "floor") else 0)
                                    for a in self.actors)
                    ns = sender - self.Profit * len(admitted) if o == "win" else sender
                    nj = jury + self.B * len(admitted) if o == "lose" else jury
                    out.append((order, willing, absent, t, sub, submitted, admitted, dup, late,
                                tuple(w), 0, nlocked, ns, nj, o, "done"))
        else:
            out.append(s)  # Done: stuttering
        return out

    def check(self, s):
        (order, willing, absent, t, sub, submitted, admitted, dup, late,
         wallet, escrow, locked, sender, jury, outcome, phase) = s
        A = set(self.actors)
        r = {}
        r["TypeOK"] = (0 <= t <= self.W and phase in ("window", "done") and outcome in ("none", "win", "lose")
                       and admitted <= A and submitted <= A)
        done = phase == "done"
        r["P1a"] = (not done) or (not (willing - absent)) or bool(admitted)
        r["P1b"] = (not done) or (not (willing == A and absent != A)) or bool(admitted)
        r["P2"] = len(admitted) <= 1
        r["P2s"] = dup == 0
        r["P4a"] = sum(wallet) + escrow + sum(locked) + sender + jury == self.Total
        r["P4b"] = (not done) or (escrow == 0 and all(x == 0 for x in locked))
        if not done:
            r["P4c"] = True
        else:
            ok = all(wallet[self.aidx[x]] == self.B for x in self.singles if x not in admitted)
            m1, m2 = wallet[self.aidx[self.M1]], wallet[self.aidx[self.M2]]
            if 1 not in admitted:
                ok = ok and m1 == self.C1 and m2 == self.C2
            elif outcome == "win":
                ok = ok and m1 >= self.Share1 and m2 >= self.Share2
            else:
                ok = ok and m1 == 0 and m2 == 0
            r["P4c"] = ok
        return r


# ----------------------------------------------------------------------------------------------
# SlotSeed
# state = (val, adv, acted, rv, nsyb, nclose, phase, holder)
class SlotSeed:
    INVS = ["TypeOK", "P3", "P3r"]

    def __init__(self, c):
        self.c = c
        self.N, self.M, self.K, self.S, self.AdvN = c["N"], c["M"], c["K"], c["S"], c["AdvN"]
        self.Design, self.GuardBug = c["Design"], c["GuardBug"]
        self.R = list(range(1, self.N + 1))

    def init(self):
        for val in itertools.product(range(self.M), repeat=self.N):
            for adv in itertools.combinations(self.R, self.AdvN):
                yield (val, frozenset(adv), ("pending",) * self.N, (-1,) * self.N, 0, 0, "reg", 0)

    def holder_of(self, seed, n):
        return (seed % (self.K + n)) + 1

    def next(self, s):
        val, adv, acted, rv, nsyb, nclose, phase, holder = s
        out = []
        reg_open = phase == "reg" or (phase == "reveal" and (self.Design == "late" or self.GuardBug))
        if reg_open and nsyb < self.S:
            out.append((val, adv, acted, rv, nsyb + 1, nclose, phase, holder))
        if phase == "reg":
            out.append((val, adv, acted, rv, nsyb, nsyb, "reveal", holder))
        if phase == "reveal":
            for r in self.R:
                i = r - 1
                if acted[i] != "pending":
                    continue
                a2 = list(acted); a2[i] = "rev"; r2 = list(rv); r2[i] = val[i]
                out.append((val, adv, tuple(a2), tuple(r2), nsyb, nclose, phase, holder))
                if r in adv:
                    a3 = list(acted); a3[i] = "wh"
                    out.append((val, adv, tuple(a3), rv, nsyb, nclose, phase, holder))
                if (self.Design == "free" and r in adv
                        and all(acted[q - 1] != "pending" for q in self.R if q != r)):
                    for v in range(self.M):
                        a4 = list(acted); a4[i] = "rev"; r4 = list(rv); r4[i] = v
                        out.append((val, adv, tuple(a4), tuple(r4), nsyb, nclose, phase, holder))
            if all(x != "pending" for x in acted):
                seed = sum(x for x in rv if x >= 0) % self.M
                out.append((val, adv, acted, rv, nsyb, nclose, "drawn", self.holder_of(seed, nsyb)))
        if phase == "drawn":
            out.append(s)
        return out

    def influence(self, s, choices, sybils):
        val, adv = s[0], s[1]
        honest = sum(val[r - 1] for r in self.R if r not in adv)
        return {self.holder_of((honest + x) % self.M, n) for x in choices for n in sybils}

    def commit_choices(self, s):
        val, adv = s[0], s[1]
        return {sum(val[r - 1] for r in T) for T in subsets(adv)}

    def check(self, s):
        val, adv, acted, rv, nsyb, nclose, phase, holder = s
        r = {"TypeOK": phase in ("reg", "reveal", "drawn") and 0 <= nsyb <= self.S and 0 <= holder <= self.K + self.S}
        if phase != "drawn":
            r["P3"] = r["P3r"] = True
            return r
        cc = self.commit_choices(s)
        dc = set(range(self.M)) if self.Design == "free" else cc
        ds = set(range(nclose, self.S + 1)) if (self.Design == "late" or self.GuardBug) else {nclose}
        r["P3"] = len(self.influence(s, dc, ds)) <= 2 ** self.AdvN
        r["P3r"] = holder in self.influence(s, cc, {nclose})
        return r


def explore(model):
    seen = set()
    q = deque()
    for s in model.init():
        if s not in seen:
            seen.add(s); q.append(s)
    n_init = len(seen)
    violated = {}
    deadlocks = 0
    while q:
        s = q.popleft()
        for k, ok in model.check(s).items():
            if not ok:
                violated[k] = violated.get(k, 0) + 1
        succ = model.next(s)
        if not succ:
            deadlocks += 1
        for t in succ:
            if t not in seen:
                seen.add(t); q.append(t)
    verdicts = {k: ("violated" if k in violated else "holds") for k in model.INVS}
    return {"initial": n_init, "distinct": len(seen), "deadlocks": deadlocks, "verdicts": verdicts,
            "violating_states": violated}


def constants(run):
    c = {}
    if run["module"] == "SlotAppeal":
        c.update(P["slot_appeal_base"])
    c.update(run["config"])
    return c


def main():
    want = set(sys.argv[1:])
    res = {}
    for run in P["runs"]:
        if want and run["id"] not in want:
            continue
        m = SlotAppeal(constants(run)) if run["module"] == "SlotAppeal" else SlotSeed(constants(run))
        r = explore(m)
        res[run["id"]] = r
        print(run["id"], r["distinct"], r["deadlocks"], {k: v for k, v in r["verdicts"].items() if v != "holds"},
              flush=True)
    if not want:
        json.dump(res, open(os.path.join(HERE, "data", "xcheck.json"), "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
