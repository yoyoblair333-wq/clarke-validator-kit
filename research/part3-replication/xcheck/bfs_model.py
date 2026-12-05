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

Usage: python3 -I bfs_model.py N NormalSize AppealSize MaxRound HangMode RevealAppeal(0/1) [out.json]
"""
import itertools, json, sys, time
from collections import deque

DECIDED = ("Accepted", "Undetermined", "LeaderTimeout", "ValidatorsTimeout")
TERMINAL = ("Finalized", "Canceled")


class Model:
    def __init__(self, n, ksize, jsize, maxr, hang, reveal_appeal):
        self.n, self.k, self.j, self.maxr = n, ksize, jsize, maxr
        self.hang, self.ra = hang, reveal_appeal
        self.vals = list(range(1, n + 1))
        self.normal_choices = [(l, frozenset(c))
                               for c in itertools.combinations(self.vals, ksize)
                               for l in c]
        self.jury_choices = [frozenset(c) for c in itertools.combinations(self.vals, jsize)]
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
            for l, c in self.normal_choices:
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
                    for x in ("agree", "disagree", "det"):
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
            "NoHanging": lambda s: not self.hanging(s),
            "NoSweepOutcome": lambda s: s[7] != "sweep",
            "NoInlineOutcome": lambda s: s[7] != "inline",
        }
        return P


def explore(m):
    init = m.init()
    parent = {init: None}
    level = {init: 0}
    edges = {}
    q = deque([init])
    while q:
        s = q.popleft()
        succ = m.successors(s)
        edges[s] = succ
        for lab, t in succ:
            if t not in parent:
                parent[t] = (s, lab)
                level[t] = level[s] + 1
                q.append(t)
    return init, parent, level, edges


def trace_to(parent, s):
    path = []
    while s is not None:
        p = parent[s]
        path.append((p[1] if p else "Init", s))
        s = p[0] if p else None
    return list(reversed(path))


def show(s):
    st, prev, rnd, rounds, res, flag, rb, vb, sl, red, tri, fin = s
    k, l, c, cm, b = rounds[rnd]
    return dict(status=st, prev=prev, round=rnd, round_kind=k, leader=l, committee=sorted(c),
                commits=sorted(cm), ballots={v: b[v - 1] for v in sorted(c)}, result=res,
                restored_flag=flag, restoredBy=rb, voidedBy=vb, slashed=sorted(sl), reduced_window=red,
                tribunal=tri)


def main():
    n, k, j, maxr = map(int, sys.argv[1:5])
    hang, ra = sys.argv[5], sys.argv[6] == "1"
    t0 = time.time()
    m = Model(n, k, j, maxr, hang, ra)
    init, parent, level, edges = explore(m)
    out = {"constants": dict(N=n, NormalSize=k, AppealSize=j, MaxRound=maxr, HangMode=hang, RevealAppeal=ra),
           "distinct_states": len(parent),
           "bfs_levels": max(level.values()) + 1,
           "edges": sum(len(v) for v in edges.values())}
    # invariants: holds, or shortest counterexample (length in states, incl. initial)
    inv = {}
    order = sorted(parent, key=level.get)
    for name, f in m.props().items():
        bad = next((s for s in order if not f(s)), None)
        if bad is None:
            inv[name] = {"verdict": "holds"}
        else:
            tr = trace_to(parent, bad)
            inv[name] = {"verdict": "violated", "trace_states": len(tr),
                         "trace": [{"action": a, **show(x)} for a, x in tr]}
    out["invariants"] = inv
    # action properties, checked on every edge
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
    out["action_properties"] = {nm: ("holds" if all(f(s, t) for s, succ in edges.items() for _, t in succ)
                                     else "violated") for nm, f in acts.items()}
    # liveness under WF(Next): graph has no cycle, every non-terminal state has a successor,
    # and no terminal state keeps a tribunal open -> L1 and L2 hold.
    deadlocks = [s for s, succ in edges.items() if not succ and s[0] not in TERMINAL]
    # cycle check (iterative DFS colouring)
    colour = {}
    cyclic = False
    for root in parent:
        if root in colour:
            continue
        stack = [(root, iter(edges[root]))]
        colour[root] = 1
        while stack and not cyclic:
            node, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                colour[node] = 2; stack.pop(); continue
            t = nxt[1]
            if t == node:
                continue
            c = colour.get(t, 0)
            if c == 1:
                cyclic = True
            elif c == 0:
                colour[t] = 1; stack.append((t, iter(edges[t])))
    term_open = [s for s in parent if s[0] in TERMINAL and s[10] == "open"]
    out["liveness"] = {"non_terminal_deadlocks": len(deadlocks), "cycle_found": cyclic,
                       "terminal_with_open_tribunal": len(term_open),
                       "L1": "holds" if not deadlocks and not cyclic else "violated",
                       "L2": "holds" if not deadlocks and not cyclic and not term_open else "violated"}
    # Finding 5.1: inspect every reachable hanging state directly
    if hang == "race":
        hs = [s for s in parent if m.hanging(s)]
        ok = 0
        examples = None
        for s in hs:
            succ = dict((lab, t) for lab, t in m.successors(s) if lab in ("SweepHang", "InlineHang"))
            if set(succ) != {"SweepHang", "InlineHang"}:
                continue
            sw, il = succ["SweepHang"], succ["InlineHang"]
            com, cm = s[3][s[2]][2], s[3][s[2]][3]
            good = (sw[0] == s[1] and sw[8] == com - cm and len(sw[8]) > 0 and sw[4] == s[4]
                    and il[0] == "Undetermined" and il[8] == frozenset()
                    and not any(l in ("SweepHang", "InlineHang") for l, _ in m.successors(sw))
                    and not any(l in ("SweepHang", "InlineHang") for l, _ in m.successors(il)))
            ok += good
            if good and examples is None:
                examples = {"hanging_state": show(s), "after_sweep": show(sw), "after_inline": show(il)}
        by_prev = {}
        for s in hs:
            by_prev[s[1]] = by_prev.get(s[1], 0) + 1
        out["race"] = {"hanging_states": len(hs), "hanging_states_with_both_outcomes_as_described": ok,
                       "hanging_states_by_pre_appeal_status": by_prev, "example": examples}
    out["seconds"] = round(time.time() - t0, 1)
    js = json.dumps(out, indent=1, default=list)
    if len(sys.argv) > 7:
        open(sys.argv[7], "w").write(js)
    summary = {k: v for k, v in out.items() if k not in ("invariants",)}
    summary["invariants"] = {k: v["verdict"] + (f" ({v['trace_states']} states)" if "trace_states" in v else "")
                             for k, v in inv.items()}
    print(json.dumps(summary, indent=1, default=list)[:4000])


if __name__ == "__main__":
    main()
