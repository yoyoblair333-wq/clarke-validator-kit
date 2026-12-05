"""
Independent cross-check: an explicit-state breadth-first model checker for the
pre-registered model of ../prereg.json (choices M1..M13, deviation D1).

Written separately from spec/Part3Voided.tla. It shares no code, parser or data
file with the TLA+ module or with reproduce.py; it reads only its own arguments.

A state is a tuple:
  (status, prev, rnd, rounds, result, flag, restored_by, voided_by,
   slashed, reduced, tribunal, finals)
rounds is a tuple of MaxRound+1 entries, each
  (kind, leader, committee, committed, ballots)
with committee/committed frozensets of ints and ballots a tuple of N strings.

Usage: python3 -I bfs_model.py N NormalSize AppealSize MaxRound HangMode RevealAppeal(0/1) Round0Fixed(0/1) Tribunals(0/1) [out.json]
"""
import itertools, json, sys, time
from collections import deque

DECIDED = ("Accepted", "Undetermined", "LeaderTimeout", "ValidatorsTimeout")
TERMINAL = ("Finalized", "Canceled")


class Model:
    def __init__(self, n, ksize, jsize, maxr, hang, reveal_appeal, fixed0=False, tribunals=True):
        self.n, self.k, self.j, self.maxr = n, ksize, jsize, maxr
        self.hang, self.ra = hang, reveal_appeal
        self.normal_ballots = ("agree", "disagree", "det") if tribunals else ("agree", "disagree")
        self.vals = list(range(1, n + 1))
        self.normal_choices = [(l, frozenset(c))
                               for c in itertools.combinations(self.vals, ksize)
                               for l in c]
        self.jury_choices = [frozenset(c) for c in itertools.combinations(self.vals, jsize)]
        # deviation D2: validators are interchangeable before round 0 is drawn,
        # so one representative round-0 draw suffices (symmetry reduction)
        self.round0_choices = ([(1, frozenset(range(1, ksize + 1)))] if fixed0
                               else self.normal_choices)
        self.appeal_from = {"Accepted", "ValidatorsTimeout"} | ({"Revealing"} if reveal_appeal else set())

    # ---- helpers -------------------------------------------------------
    def blank_round(self):
        return ("none", 0, frozenset(), frozenset(), ("none",) * self.n)

    def init(self):
        return ("Pending", "none", 0, tuple(self.blank_round() for _ in range(self.maxr + 1)),
                "none", False, "none", "none", frozenset(), False, "none", frozenset())

    @staticmethod
    def quorum(size):
        return size // 2 + 1

    @staticmethod
    def tally(rd, what):
        kind, ldr, com, cmts, bal = rd
        return sum(1 for v in com if bal[v - 1] == what)

    @staticmethod
    def put(tup, i, val):
        lst = list(tup); lst[i] = val; return tuple(lst)

    def hanging(self, s):
        rd = s[3][s[2]]
        return s[0] == "AppealCommitting" and rd[3] != rd[2]

    def open_normal(self, s, ldr, com):
        st, prev, rnd, rounds, res, flag, rb, vb, sl, red, tri, fin = s
        rounds = self.put(rounds, rnd + 1, ("normal", ldr, com, frozenset(), ("none",) * self.n))
        return ("Proposing", "none", rnd + 1, rounds, "none", False, "none", vb, sl, False, tri, fin)

    # ---- transition relation: yields (label, successor) ----------------
    def successors(self, s):
        st, prev, rnd, rounds, res, flag, rb, vb, sl, red, tri, fin = s
        cur = rounds[rnd]
        kind, ldr, com, cmts, bal = cur
        out = []
        def with_status(new_st, **kw):
            d = dict(st=new_st, prev=prev, rnd=rnd, rounds=rounds, res=res, flag=flag,
                     rb=rb, vb=vb, sl=sl, red=red, tri=tri, fin=fin)
            d.update(kw)
            return (d["st"], d["prev"], d["rnd"], d["rounds"], d["res"], d["flag"],
                    d["rb"], d["vb"], d["sl"], d["red"], d["tri"], d["fin"])

        if st == "Pending":
            out.append(("Activate", with_status("Activated")))
            out.append(("Cancel", with_status("Canceled")))
        if st == "Activated":
            for l, c in self.round0_choices:
                r0 = ("normal", l, c, frozenset(), bal)
                out.append(("StartRound0", with_status("Proposing", rounds=self.put(rounds, 0, r0))))
        if st == "Proposing":
            nr = (kind, ldr, com, cmts | {ldr}, bal)
            out.append(("Propose", with_status("Committing", rounds=self.put(rounds, rnd, nr))))
        if st in ("Proposing", "LeaderRevealing"):
            out.append(("LeaderIdle", with_status("LeaderTimeout", res="LeaderTimeout")))
        if st in ("Committing", "AppealCommitting"):
            for v in sorted(com - cmts):
                nr = (kind, ldr, com, cmts | {v}, bal)
                out.append(("Commit", with_status(st, rounds=self.put(rounds, rnd, nr))))
        if st == "Committing":
            out.append(("CloseCommit", with_status("LeaderRevealing")))
        if st == "LeaderRevealing":
            nr = (kind, ldr, com, cmts, self.put(bal, ldr - 1, "agree"))
            out.append(("LeaderReveal", with_status("Revealing", rounds=self.put(rounds, rnd, nr))))
        if st == "Revealing":
            if kind == "normal":
                for v in sorted(cmts):
                    if bal[v - 1] != "none":
                        continue
                    for x in self.normal_ballots:
                        nr = (kind, ldr, com, cmts, self.put(bal, v - 1, x))
                        out.append(("Reveal", with_status(st, rounds=self.put(rounds, rnd, nr),
                                                          tri="open" if x == "det" else tri)))
            size = len(com)
            agree = self.tally(cur, "agree")
            silent = size - sum(1 for v in com if bal[v - 1] != "none")
            q = self.quorum(size)
            if agree >= q:
                out.append(("Decide", with_status("Accepted", res="MajorityAgree")))
            elif silent >= q:
                out.append(("Decide", with_status("ValidatorsTimeout", res="Timeout")))
            else:
                out.append(("Decide", with_status("Undetermined", res="NoMajority")))
        if st in ("Undetermined", "LeaderTimeout") and rnd < self.maxr:
            for l, c in self.normal_choices:
                out.append(("LeaderAppeal", self.open_normal(s, l, c)))
        if st in self.appeal_from and rnd + 2 <= self.maxr:
            seated = set()
            for rd in rounds[: rnd + 1]:
                seated |= rd[2]
            for c in self.jury_choices:
                if c & seated:
                    continue
                nr = ("appeal", 0, c, frozenset(), ("none",) * self.n)
                out.append(("ValidatorAppeal", with_status(
                    "AppealCommitting", prev=st, rnd=rnd + 1, rounds=self.put(rounds, rnd + 1, nr),
                    flag=False, rb="none", red=False)))
        if st == "AppealCommitting" and cmts == com:
            out.append(("AppealCloseCommit", with_status("AppealRevealing")))
        if st == "AppealRevealing":
            for v in sorted(cmts):
                if bal[v - 1] != "none":
                    continue
                for x in ("agree", "disagree"):
                    nr = (kind, ldr, com, cmts, self.put(bal, v - 1, x))
                    out.append(("AppealReveal", with_status(st, rounds=self.put(rounds, rnd, nr))))
            if self.tally(cur, "agree") >= self.quorum(len(com)):
                out.append(("AppealFail", with_status(prev, prev="none", flag=True, rb="fail")))
            else:
                for l, c in self.normal_choices:
                    out.append(("AppealSucceed", self.open_normal(s, l, c)))
        if self.hanging(s):
            if self.hang in ("inline", "race"):
                out.append(("InlineHang", with_status("Undetermined", res="NoMajority",
                                                      prev="none", vb="inline")))
            if self.hang in ("sweep", "race"):
                out.append(("SweepHang", with_status(prev, prev="none", sl=sl | (com - cmts),
                                                     red=True, flag=True, rb="sweep", vb="sweep")))
        if st in DECIDED and tri != "open":
            out.append(("Finalize", with_status("Finalized", fin=fin | {res})))
        if tri == "open":
            out.append(("TribunalResolve", with_status(st, tri="resolved")))
        return out

    # ---- properties (state predicates) ---------------------------------
    def props(self):
        def cur(s):
            return s[3][s[2]]
        def leader_committed(s):
            k, l, c, cm, b = cur(s)
            return l != 0 and l in cm
        def leader_revealed(s):
            k, l, c, cm, b = cur(s)
            return l != 0 and b[l - 1] != "none"
        def cr1(s):
            return all(all(b[v - 1] == "none" or v in cm for v in self.vals)
                       for (k, l, c, cm, b) in s[3])
        def cr2(s):
            return s[0] not in ("Committing", "LeaderRevealing", "Revealing") or leader_committed(s)
        def cr2x(s):
            if s[0] in ("Committing", "LeaderRevealing"):
                return leader_committed(s)
            if s[0] == "Revealing" and not s[5]:
                return leader_committed(s)
            return True
        def cr3(s):
            for (k, l, c, cm, b) in s[3]:
                revealed = [v for v in self.vals if b[v - 1] != "none"]
                if k == "normal" and revealed and not (l != 0 and l in revealed):
                    return False
            return True
        def s3(s):
            return s[0] != "Revealing" or leader_revealed(s)
        def s3x(s):
            return not (s[0] == "Revealing" and not s[5]) or leader_revealed(s)
        def s4(s):
            for (k, l, c, cm, b) in s[3]:
                if k == "normal" and len(c) != self.k: return False
                if k == "appeal" and len(c) != self.j: return False
                if k == "none" and (c or cm or any(x != "none" for x in b)): return False
            return True
        def quorum_ok(s):
            rd = cur(s)
            return self.tally(rd, "agree") >= self.quorum(len(rd[2]))
        def s5(s):
            return not (s[0] == "Accepted" and s[4] == "MajorityAgree") or quorum_ok(s)
        def s5x(s):
            return not (s[0] == "Accepted" and s[4] == "MajorityAgree" and not s[5]) or quorum_ok(s)
        def s6state(s):
            return all(cm <= c and all(b[v - 1] == "none" or v in cm for v in self.vals)
                       for (k, l, c, cm, b) in s[3])
        def s6old(s):
            seated = set()
            for i, (k, l, c, cm, b) in enumerate(s[3]):
                if i >= 1 and k == "normal" and (c & seated):
                    return False
                seated |= c
            return True
        def typeok(s):
            return (s[2] in range(self.maxr + 1) and len(s[3]) == self.maxr + 1
                    and s[4] in ("none", "MajorityAgree", "Timeout", "NoMajority", "LeaderTimeout")
                    and s[6] in ("none", "fail", "sweep") and s[7] in ("none", "inline", "sweep")
                    and s[10] in ("none", "open", "resolved"))
        P = {
            "TypeOK": typeok, "CR1": cr1, "CR2": cr2, "CR2x": cr2x, "CR3": cr3,
            "S1": lambda s: s[0] != "Finalized" or s[4] != "none",
            "S2": lambda s: len(s[11]) <= 1,
            "S3": s3, "S3x": s3x, "S4": s4, "S5": s5, "S5x": s5x,
            "S6State": s6state, "S6old": s6old,
            "CR2s": lambda s: s[6] != "sweep" or cr2(s),
            "S3s": lambda s: s[6] != "sweep" or s3(s),
            "S5s": lambda s: s[6] != "sweep" or s5(s),
            "CR2p": lambda s: not (s[6] == "sweep" and s[3][s[2]][3]) or cr2(s),
            "S5p": lambda s: not (s[6] == "sweep" and s[3][s[2]][3]) or s5(s),
            "NoHanging": lambda s: not self.hanging(s),
            "NoSweepOutcome": lambda s: s[7] != "sweep",
            "NoInlineOutcome": lambda s: s[7] != "inline",
        }
        return P


# ---------------------------------------------------------------------------
# Compact storage: states are byte strings; ids are BFS order; successors are
# kept in flat integer arrays. Only storage, not the transition relation.
STATUSES = ["Pending", "Activated", "Proposing", "Committing", "LeaderRevealing", "Revealing",
            "Accepted", "Undetermined", "LeaderTimeout", "ValidatorsTimeout", "AppealCommitting",
            "AppealRevealing", "Finalized", "Canceled", "none"]
RESULTS = ["none", "MajorityAgree", "Timeout", "NoMajority", "LeaderTimeout"]
RB = ["none", "fail", "sweep"]
VB = ["none", "inline", "sweep"]
TRI = ["none", "open", "resolved"]
KIND = ["none", "normal", "appeal"]
BAL = ["none", "agree", "disagree", "det"]
LABELS = ["Init", "Activate", "Cancel", "StartRound0", "Propose", "LeaderIdle", "Commit", "CloseCommit",
          "LeaderReveal", "Reveal", "Decide", "LeaderAppeal", "ValidatorAppeal", "AppealCloseCommit",
          "AppealReveal", "AppealFail", "AppealSucceed", "InlineHang", "SweepHang", "Finalize",
          "TribunalResolve"]


def mask(s):
    return sum(1 << (v - 1) for v in s)


def unmask(x, n):
    return frozenset(v for v in range(1, n + 1) if x >> (v - 1) & 1)


def encode(s):
    st, prev, rnd, rounds, res, flag, rb, vb, sl, red, tri, fin = s
    out = [STATUSES.index(st), STATUSES.index(prev), rnd, RESULTS.index(res), int(flag),
           RB.index(rb), VB.index(vb), mask(sl), int(red), TRI.index(tri),
           sum(1 << RESULTS.index(r) for r in fin)]
    for (k, l, c, cm, b) in rounds:
        out += [KIND.index(k), l, mask(c), mask(cm)] + [BAL.index(x) for x in b]
    return bytes(out)


def decode(bs, n, maxr):
    st, prev, rnd, res, flag, rb, vb, sl, red, tri, fin = bs[:11]
    rounds, i = [], 11
    for _ in range(maxr + 1):
        k, l, c, cm = bs[i:i + 4]
        b = tuple(BAL[x] for x in bs[i + 4:i + 4 + n])
        rounds.append((KIND[k], l, unmask(c, n), unmask(cm, n), b))
        i += 4 + n
    return (STATUSES[st], STATUSES[prev], rnd, tuple(rounds), RESULTS[res], bool(flag), RB[rb], VB[vb],
            unmask(sl, n), bool(red), TRI[tri], frozenset(r for j, r in enumerate(RESULTS) if fin >> j & 1))


def show(s):
    st, prev, rnd, rounds, res, flag, rb, vb, sl, red, tri, fin = s
    k, l, c, cm, b = rounds[rnd]
    return dict(status=st, prev=prev, round=rnd, round_kind=k, leader=l, committee=sorted(c),
                commits=sorted(cm), ballots={v: b[v - 1] for v in sorted(c)}, result=res,
                restored_flag=flag, restoredBy=rb, voidedBy=vb, slashed=sorted(sl), reduced_window=red,
                tribunal=tri)


def main():
    from array import array
    n, k, j, maxr = map(int, sys.argv[1:5])
    hang, ra, fixed0, trib_on = sys.argv[5], sys.argv[6] == "1", sys.argv[7] == "1", sys.argv[8] == "1"
    t0 = time.time()
    m = Model(n, k, j, maxr, hang, ra, fixed0, trib_on)
    P = m.props()
    first_bad = {name: None for name in P}

    def s6step(s, t):
        if s[2] == t[2]:
            return True
        nr = t[3][t[2]]
        return (not nr[3] and all(x == "none" for x in nr[4])
                and all(s[3][i][3] == t[3][i][3] and s[3][i][4] == t[3][i][4] for i in range(s[2] + 1)))

    def trib(s, t):
        return s[10] == t[10] or s[0] == t[0]

    def hang_outcomes(s, t):
        if not (m.hanging(s) and t[0] != "AppealCommitting"):
            return True
        com, cm = s[3][s[2]][2], s[3][s[2]][3]
        sweep_shape = t[0] == s[1] and t[8] == s[8] | (com - cm) and t[8] != s[8] and t[4] == s[4]
        inline_shape = t[0] == "Undetermined" and t[8] == s[8]
        return sweep_shape or inline_shape

    acts = {"S6Step": s6step, "TribunalIsolation": trib, "HangOutcomes": hang_outcomes}
    act_ok = {a: True for a in acts}

    init = m.init()
    ids = {encode(init): 0}
    keys = [encode(init)]
    parent = array("i", [-1])
    plabel = array("b", [0])
    level = array("h", [0])
    succ_off = array("q", [0])
    succ = array("i")
    deadlocks = 0
    term_open = 0
    race = {"hanging_states": 0, "hanging_states_with_both_outcomes_as_described": 0,
            "hanging_states_by_pre_appeal_status": {}, "example": None}
    reuse_witness = None
    head = 0
    while head < len(keys):
        s = decode(keys[head], n, maxr)
        for name, f in P.items():
            if first_bad[name] is None and not f(s):
                first_bad[name] = head
        nxt = m.successors(s)
        if not nxt and s[0] not in TERMINAL:
            deadlocks += 1
        if s[0] in TERMINAL and s[10] == "open":
            term_open += 1
        if hang == "race" and m.hanging(s):
            race["hanging_states"] += 1
            bp = race["hanging_states_by_pre_appeal_status"]
            bp[s[1]] = bp.get(s[1], 0) + 1
            d = dict((lab, t) for lab, t in nxt if lab in ("SweepHang", "InlineHang"))
            if set(d) == {"SweepHang", "InlineHang"}:
                sw, il = d["SweepHang"], d["InlineHang"]
                com, cm = s[3][s[2]][2], s[3][s[2]][3]
                good = (sw[0] == s[1] and sw[8] == com - cm and len(sw[8]) > 0 and sw[4] == s[4]
                        and il[0] == "Undetermined" and il[8] == frozenset()
                        and not any(l in ("SweepHang", "InlineHang") for l, _ in m.successors(sw))
                        and not any(l in ("SweepHang", "InlineHang") for l, _ in m.successors(il)))
                race["hanging_states_with_both_outcomes_as_described"] += good
                if good and race["example"] is None:
                    race["example"] = {"hanging_state": show(s), "after_sweep": show(sw),
                                       "after_inline": show(il)}
        for lab, t in nxt:
            for a, f in acts.items():
                if act_ok[a] and not f(s, t):
                    act_ok[a] = False
            kt = encode(t)
            tid = ids.get(kt)
            if tid is None:
                tid = len(keys)
                ids[kt] = tid
                keys.append(kt)
                parent.append(head)
                plabel.append(LABELS.index(lab))
                level.append(level[head] + 1)
            succ.append(tid)
        succ_off.append(len(succ))
        head += 1
    del ids
    total = len(keys)

    # cycle check on the flat graph (iterative DFS colouring); self-loops do not occur
    colour = bytearray(total)
    cyclic = False
    for root in range(total):
        if colour[root] or cyclic:
            continue
        stack = [(root, succ_off[root])]
        colour[root] = 1
        while stack:
            node, pos = stack[-1]
            if pos == succ_off[node + 1]:
                colour[node] = 2
                stack.pop()
                continue
            stack[-1] = (node, pos + 1)
            t = succ[pos]
            if colour[t] == 1:
                cyclic = True
                break
            if colour[t] == 0:
                colour[t] = 1
                stack.append((t, succ_off[t]))
        if cyclic:
            break

    def trace(i):
        path = []
        while i != -1:
            path.append({"action": LABELS[plabel[i]], **show(decode(keys[i], n, maxr))})
            i = parent[i]
        return list(reversed(path))

    inv = {}
    for name in P:
        i = first_bad[name]
        if i is None:
            inv[name] = {"verdict": "holds"}
        else:
            tr = trace(i)
            inv[name] = {"verdict": "violated", "trace_states": len(tr), "trace": tr}
    out = {"constants": dict(N=n, NormalSize=k, AppealSize=j, MaxRound=maxr, HangMode=hang,
                             RevealAppeal=ra, Round0Fixed=fixed0, Tribunals=trib_on),
           "distinct_states": total,
           "bfs_levels": max(level) + 1,
           "edges": len(succ),
           "invariants": inv,
           "action_properties": {a: ("holds" if ok else "violated") for a, ok in act_ok.items()},
           "liveness": {"non_terminal_deadlocks": deadlocks, "cycle_found": cyclic,
                        "terminal_with_open_tribunal": term_open,
                        "L1": "holds" if not deadlocks and not cyclic else "violated",
                        "L2": "holds" if not deadlocks and not cyclic and not term_open else "violated"}}
    if hang == "race":
        out["race"] = race
    out["seconds"] = round(time.time() - t0, 1)
    js = json.dumps(out, indent=1, default=list)
    if len(sys.argv) > 9:
        open(sys.argv[9], "w").write(js)
    summary = {kk: v for kk, v in out.items() if kk not in ("invariants", "race")}
    summary["invariants"] = {kk: v["verdict"] + (f" ({v['trace_states']} states)" if "trace_states" in v else "")
                             for kk, v in inv.items()}
    if "race" in out:
        summary["race"] = {kk: v for kk, v in race.items() if kk != "example"}
    print(json.dumps(summary, indent=1, default=list))


if __name__ == "__main__":
    main()
