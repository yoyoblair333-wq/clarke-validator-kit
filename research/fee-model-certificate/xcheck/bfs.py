"""Independent explicit-state checker for the attraction model and the rotation
extension. Stdlib only; written from the TLA+ text, shares no code with TLC.

Usage: python3 -I xcheck/bfs.py --sim PATH/TO/simulator [--only REGEX]
Reads plan.json, writes results/xcheck.json: for each run the verdict, the
violated property TLC would name if it checks invariants in cfg order on each
new state in BFS order (reported as 'first_violated'), the shortest
counterexample length per violated invariant (in states, initial state = 1),
the distinct-state count of the full reachable graph, and its depth.
"""
import argparse
import json
import re
import sys
from collections import deque
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
KINDS = ("preservation", "correction", "noMajorityPreservation", "noMajorityCorrection")


def kernel(sim):
    txt = (sim / "formal" / "tla" / "PaperFeeKernel.tla").read_text()
    return {k: int(v) for k, v in re.findall(r"^(\w+) == (-?\d+)\s*$", txt, re.M)}


def parse_cfg(text):
    consts, invs, props = {}, [], []
    mode = None
    for raw in text.splitlines():
        line = raw.split("\\*")[0].strip()
        if not line:
            continue
        if line == "CONSTANTS":
            mode = "c"
            continue
        if line.startswith("INVARIANT "):
            invs.append(line.split()[1]); mode = None; continue
        if line.startswith("PROPERTY "):
            props.append(line.split()[1]); mode = None; continue
        if line.startswith(("SPECIFICATION", "CHECK_DEADLOCK")):
            mode = None; continue
        if mode == "c" and "=" in line:
            k, v = [x.strip() for x in line.split("=", 1)]
            consts[k] = True if v == "TRUE" else False if v == "FALSE" else v.strip('"') if v.startswith('"') else int(v)
    return consts, invs, props


class Model:
    def __init__(self, C, K, rotation):
        self.C, self.K, self.rot = C, K, rotation
        self.R = C.get("RotationPerEpoch", 0)
        self.timing = C.get("RotationTiming", "boundary")

    # state: (competent, slot, epoch, pres, corr, zero, adv, rotated)
    def init(self):
        return (self.C["InitialCompetent"], 0, 0, 0, 0, 0, 0, 0)

    def basin(self, comp):
        return comp >= self.C["BootstrapThreshold"]

    def spread(self, kind, comp):
        C = self.C
        if kind == "preservation":
            return C["PreservationSpread"] if self.basin(comp) else -C["PreservationSpread"]
        if kind == "correction":
            return C["CorrectionSpread"]
        if kind == "noMajorityPreservation":
            return C["NoMajorityPreservation"]
        return C["NoMajorityCorrection"]

    def task_succ(self, s):
        C = self.C
        comp, slot, ep, p, c, z, adv, rot = s
        out = []
        if not (ep < C["MaxEpochs"] and slot < C["EpochLength"]):
            return out
        for kind in KINDS:
            np_ = p + (kind == "preservation")
            nc = c + (kind == "correction")
            nz = z + (kind in ("noMajorityPreservation", "noMajorityCorrection"))
            ns = slot + 1
            pdef = max(0, C["MinPreservationTasks"] - np_)
            cdef = max(0, C["MinCorrectionTasks"] - nc)
            if pdef + cdef <= C["EpochLength"] - ns:
                out.append((comp, ns, ep, np_, nc, nz, adv + self.spread(kind, comp) - C["CostSavingPerTask"], rot))
        return out

    def adopt(self, comp, net):
        C, P, T = self.C, self.C["Population"], self.C["TurnoverBound"]
        if net > 0:
            if comp == P:
                return {P}
            lo = comp + 1 if C["StrictPayoffResponse"] else comp
            return set(range(lo, min(P, comp + T) + 1))
        if net < 0:
            if comp == 0:
                return {0}
            hi = comp - 1 if C["StrictPayoffResponse"] else comp
            return set(range(max(0, comp - T), hi + 1))
        return {comp}

    def advance_succ(self, s):
        C = self.C
        comp, slot, ep, p, c, z, adv, rot = s
        if not (ep < C["MaxEpochs"] and slot == C["EpochLength"]):
            return []
        net = adv - C["CapabilityCostPerEpoch"]
        B = self.R if (self.rot and self.timing == "boundary") else 0
        P = C["Population"]
        targets = set()
        for x in self.adopt(comp, net):
            for d in range(0, min(B, x) + 1):          # competent seats leaving
                for e in range(0, min(B - d, P - x) + 1):  # other seats leaving
                    for a in range(0, d + e + 1):      # competent newcomers
                        targets.add(x - d + a)
        return [(t, 0, ep + 1, 0, 0, 0, 0, 0) for t in sorted(targets)]

    def rotate_succ(self, s):
        C = self.C
        comp, slot, ep, p, c, z, adv, rot = s
        if not (self.rot and self.timing == "anytime" and ep < C["MaxEpochs"] and rot < self.R):
            return []
        out = set()
        for d in (0, 1):
            if d == 1 and comp < 1:
                continue
            if d == 0 and comp >= C["Population"]:
                continue
            for a in (0, 1):
                out.add((comp - d + a, slot, ep, p, c, z, adv, rot + 1))
        return sorted(out)

    def fair_succ(self, s):
        return self.task_succ(s) + self.advance_succ(s)

    def succ(self, s):
        return self.fair_succ(s) + self.rotate_succ(s)

    # ----- properties (state predicates) -----
    def prop(self, name, s):
        C, K = self.C, self.K
        comp, slot, ep, p, c, z, adv, rot = s
        M = (C["MinPreservationTasks"] * C["PreservationSpread"] + C["MinCorrectionTasks"] * C["CorrectionSpread"]
             - C["EpochLength"] * C["CostSavingPerTask"] - C["CapabilityCostPerEpoch"])
        if name in ("TypeOK", "RTypeOK"):
            ok = (0 <= comp <= C["Population"] and 0 <= slot <= C["EpochLength"] and 0 <= ep <= C["MaxEpochs"]
                  and 0 <= p <= slot and 0 <= c <= slot and 0 <= z <= slot and p + c + z == slot)
            return ok and (name == "TypeOK" or 0 <= rot <= self.R)
        if name == "FeeKernelLinked":
            wf = (K["ClearMajorityPreservationSpread"] == K["NormalClearAligned"] - K["NormalClearMinority"]
                  and K["NoMajorityPreservationSpread"] == 0
                  and K["ClearReversalCorrectionSpread"] == K["OriginalVindicated"] - K["OriginalOther"]
                  and K["NoMajorityCorrectionSpread"] == K["OriginalNoMajority"] - K["OriginalOther"]
                  and K["AppealRewardNumerator"] == 5 and K["AppealRewardDenominator"] == 2
                  and K["CertifiedNormalProfiles"] == 21
                  and K["CertifiedAppealProfiles"] == K["EndToEndAppealProfiles"] + K["AmbiguousAllTimeoutProfiles"])
            return (wf and C["PreservationSpread"] == K["ClearMajorityPreservationSpread"]
                    and C["CorrectionSpread"] == K["ClearReversalCorrectionSpread"]
                    and C["NoMajorityPreservation"] == K["NoMajorityPreservationSpread"]
                    and C["NoMajorityCorrection"] == K["NoMajorityCorrectionSpread"])
        if name == "RewardCorridor":
            return M > 0
        if name == "CorrectionReserveFunded":
            return (C["MinCorrectionTasks"] * C["CorrectionSpread"] - C["EpochLength"] * C["CostSavingPerTask"]
                    - C["CapabilityCostPerEpoch"]) > 0
        if name == "BoundaryMarginRealized":
            return not (self.basin(comp) and slot == C["EpochLength"]) or adv - C["CapabilityCostPerEpoch"] >= M
        if name == "GoodBasin":
            return self.basin(comp)
        if name == "CompetenceNeverFalls":
            return comp >= C["InitialCompetent"]
        if name == "ConvergedByHorizon":
            return ep != C["MaxEpochs"] or comp == C["Population"]
        if name == "EpochFloor":
            return not (slot == 0 and rot == 0) or comp >= C["InitialCompetent"]
        raise KeyError(name)


def check(model, invs, props):
    s0 = model.init()
    level = {s0: 0}
    order = [s0]
    q = deque([s0])
    first = None            # first (BFS order, cfg order) violation, as TLC reports it
    shortest = {}
    edges = {}
    while q:
        s = q.popleft()
        for inv in invs:
            if not model.prop(inv, s):
                shortest.setdefault(inv, level[s] + 1)
                if first is None:
                    first = (inv, level[s] + 1)
        nxt = model.succ(s)
        edges[s] = nxt
        for t in nxt:
            if t not in level:
                level[t] = level[s] + 1
                order.append(t)
                q.append(t)
    # acyclicity (Kahn)
    indeg = {s: 0 for s in level}
    for s, ts in edges.items():
        for t in set(ts):
            indeg[t] += 1
    dq = deque(s for s, d in indeg.items() if d == 0)
    seen = 0
    while dq:
        s = dq.popleft(); seen += 1
        for t in set(edges[s]):
            indeg[t] -= 1
            if indeg[t] == 0:
                dq.append(t)
    acyclic = seen == len(level)
    temporal = {}
    for pr in props:
        assert pr == "EventuallyStableFullCompetence"
        assert acyclic
        ends = [s for s in level if not model.fair_succ(s)]
        assert all(not model.rotate_succ(s) for s in ends)
        bad = [s for s in ends if s[0] != model.C["Population"]]
        temporal[pr] = {"holds": not bad, "terminal_states": len(ends), "bad_terminal_states": len(bad)}
    inv_ok = first is None
    tmp_ok = all(v["holds"] for v in temporal.values())
    verdict = "holds" if inv_ok and tmp_ok else "violated"
    if not inv_ok:
        violated = first[0]
    elif not tmp_ok:
        violated = next(k for k, v in temporal.items() if not v["holds"])
    else:
        violated = None
    return {"verdict": verdict, "violated": violated, "first_violation_trace": first[1] if first else None,
            "shortest": shortest, "distinct": len(level), "depth": max(level.values()) + 1,
            "acyclic": acyclic, "temporal": temporal}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", required=True, type=Path)
    ap.add_argument("--only", default=".")
    a = ap.parse_args()
    K = kernel(a.sim)
    plan = json.loads((HERE / "plan.json").read_text())["runs"]
    out = {}
    for r in plan:
        if not re.search(a.only, r["run"]):
            continue
        if r["group"] == "REPRO":
            consts, invs, props = parse_cfg((a.sim / "formal" / "tla" / r["cfg_file"]).read_text())
            rot = False
        else:
            consts, invs, props = r["constants"], r["invariants"], r["properties"]
            rot = r["model"] == "rot"
        out[r["run"]] = check(Model(consts, K, rot), invs, props)
    p = HERE / "results" / "xcheck.json"
    old = json.loads(p.read_text()) if p.exists() and a.only != "." else {}
    old.update(out)
    p.write_text(json.dumps(old, indent=1, sort_keys=True) + "\n")
    print(len(out), "runs checked;", sum(v["verdict"] == "holds" for v in out.values()), "hold")


if __name__ == "__main__":
    main()
