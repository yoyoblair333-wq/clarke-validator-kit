#!/usr/bin/env python3
"""An independent Python transcription of the transition rules in model/GovLifecycle.tla.

Standard library only. It is used two ways:
  * verify.py replays every TLC counterexample step by step: each step must be a
    successor this file also generates, under the same action name;
  * bfs() enumerates the reachable states of a small configuration, so its count can
    be compared with TLC's "distinct states found" for the same configuration.

A state is a dict with the 29 variables of the TLA+ module. Records are dicts, sets
are frozensets (TLC's JSON writes sets as lists).
"""
from collections import deque

TERMINAL = {"Defeated", "Vetoed", "Executed", "ExecFailed", "Expired", "Voided", "Spam"}
LIVE_TIMED = {"Pending", "Active", "VetoWindow", "RiskReview", "Timelock", "Queued"}
KINDS = ["Spam", "Void", "Raise", "RR"]
REQ = {"Spam": {"Pending"}, "Void": {"Active"}, "Raise": {"Pending"}, "RR": {"RiskReview", "Timelock"}}
NOACT = (("inc", -1), ("k", "none"))
NOC = (("from", "none"), ("k", "none"))
VARS = ["st", "t", "w", "dl", "vEnd", "anc", "vExt", "grounds", "ovr", "lq", "cls", "rr", "retry", "scA",
        "ca", "lastC", "frz", "fEnd", "fz", "lastHard", "maint", "visTL", "vetoed", "vwT", "term", "enW",
        "phFrz", "phStop", "execAt"]


def rec(**kw):
    return tuple(sorted(kw.items()))


def freeze_state(s):
    """Canonical hashable form."""
    return tuple(s[v] for v in VARS)


def from_tlc(raw):
    s = dict(raw)
    s["ca"] = rec(**raw["ca"])
    s["lastC"] = rec(**raw["lastC"])
    s["fz"] = frozenset(raw["fz"])
    return s


def inits(c):
    for rr in (False, True):
        for retry in (False, True):
            yield {"st": "Pending", "t": 0, "w": 0, "dl": c["Prep"], "vEnd": 0, "anc": 0, "vExt": False,
                   "grounds": 0, "ovr": 0, "lq": 0, "cls": 0, "rr": rr, "retry": retry, "scA": False,
                   "ca": NOACT, "lastC": NOC, "frz": "none", "fEnd": 0, "fz": frozenset(),
                   "lastHard": -c["HardCooldown"], "maint": False, "visTL": False, "vetoed": False,
                   "vwT": 0, "term": False, "enW": 0, "phFrz": 0, "phStop": 0, "execAt": -1}


def stopped(s):
    return s["frz"] != "none" or s["maint"]


def enter(s, n, target):
    n["st"] = target
    n["enW"] = s["w"]
    n["phFrz"] = 0
    n["phStop"] = 0
    n["term"] = s["term"] or target in TERMINAL
    n["visTL"] = s["visTL"] or target == "Timelock"


def post_veto(c, s, n, a):
    """PostVeto(a): returns nothing, edits n."""
    n["anc"] = a
    if s["rr"]:
        enter(s, n, "RiskReview"); n["dl"] = a + c["ReviewW"]
    elif c["WithTimelock"]:
        enter(s, n, "Timelock"); n["dl"] = a + c["TL"]
    else:
        enter(s, n, "Queued"); n["dl"] = max(s["t"], a) + c["ExecW"]


def urgent(s):
    return s["st"] in LIVE_TIMED and s["t"] >= s["dl"]


def successors(c, s):
    out = []

    def nxt():
        return dict(s)

    st, t, w, dl = s["st"], s["t"], s["w"], s["dl"]
    ca = dict(s["ca"])
    # time-derived
    if st == "Pending" and t >= dl:
        n = nxt(); enter(s, n, "Active"); n["dl"] = t + c["Vote"]; out.append(("DOpen", n))
    if st == "Active" and t >= dl:
        for r in ("Defeated", "Succeeded"):
            n = nxt(); enter(s, n, r); n["vEnd"] = dl; out.append(("DClose", n))
    if st == "VetoWindow" and t >= dl:
        n = nxt(); post_veto(c, s, n, dl); out.append(("DVetoEnd", n))
    if st == "RiskReview" and t >= dl:
        n = nxt(); enter(s, n, "Expired"); out.append(("DRRExpire", n))
    if st == "Timelock" and t >= dl:
        n = nxt(); enter(s, n, "Queued"); n["dl"] = dl + c["ExecW"]; out.append(("DTLEnd", n))
    if st == "Queued" and t >= dl:
        n = nxt(); enter(s, n, "Expired"); out.append(("DQExpire", n))
    free = not stopped(s)
    # writes on GovernanceVoting
    if st == "Active" and free and t < dl and t >= dl - c["LQW"] and s["lq"] < c["MaxLateExt"]:
        n = nxt(); n["dl"] = max(dl, t + c["LateExt"]); n["lq"] = s["lq"] + 1; out.append(("LateVote", n))
    if st == "Succeeded" and free:
        n = nxt()
        if t < s["vEnd"] + c["VetoW"]:
            enter(s, n, "VetoWindow"); n["dl"] = s["vEnd"] + c["VetoW"]
        else:
            post_veto(c, s, n, s["vEnd"] + c["VetoW"])
        out.append(("Settle", n))
    if st == "VetoWindow" and free and t < dl and s["grounds"] < c["NumGrounds"]:
        n = nxt(); enter(s, n, "Vetoed"); n["grounds"] = s["grounds"] + 1; n["vetoed"] = True; out.append(("Veto", n))
    if st == "VetoWindow" and free and t < dl and not s["vExt"]:
        n = nxt(); n["vExt"] = True; n["dl"] = max(dl, s["vEnd"] + c["VetoExtW"]); out.append(("ExtendVeto", n))
    if c["WithOverride"] and st == "Vetoed" and free and s["ovr"] < c["MaxOverride"]:
        n = nxt(); n["ovr"] = s["ovr"] + 1; enter(s, n, "VetoWindow"); n["vEnd"] = t; n["dl"] = t + c["VetoW"]
        out.append(("Override", n))
        n = nxt(); n["ovr"] = s["ovr"] + 1; post_veto(c, s, n, t); out.append(("Override", n))
    if st == "RiskReview" and free and t < dl:
        n = nxt()
        if c["WithTimelock"]:
            enter(s, n, "Timelock"); n["dl"] = s["anc"] + max(c["ReviewW"], c["TL"])
        else:
            enter(s, n, "Queued"); n["dl"] = t + c["ExecW"]
        out.append(("GLFApprove", n))
    if (st == "Queued" or (st == "ExecFailed" and s["retry"])) and free and t < dl:
        n = nxt(); enter(s, n, "Executed"); n["execAt"] = t; out.append(("Execute", n))
        for r in (("Queued", "ExecFailed") if s["retry"] else ("ExecFailed",)):
            n = nxt(); enter(s, n, r); out.append(("Execute", n))
    if st in ("Succeeded", "VetoWindow", "RiskReview", "Timelock", "Queued"):
        n = nxt(); enter(s, n, "Voided"); out.append(("MechVoid", n))
    # council
    if s["ca"] == NOACT and st not in TERMINAL:
        for k in KINDS:
            if k == "RR" and st not in ("RiskReview", "Timelock"):
                continue
            n = nxt(); n["ca"] = rec(k=k, inc=s["anc"] if k == "RR" else -1); out.append(("Create", n))
    if s["ca"] != NOACT:
        n = nxt(); n["ca"] = NOACT; out.append(("CDrop", n))
    record = rec(k=ca["k"], **{"from": st})
    if ca["k"] == "Spam" and st == "Pending":
        n = nxt(); enter(s, n, "Spam"); n["lastC"] = record; n["ca"] = NOACT; out.append(("CSpam", n))
    if ca["k"] == "Void" and st == "Active":
        n = nxt(); enter(s, n, "Voided"); n["lastC"] = record; n["ca"] = NOACT; out.append(("CVoid", n))
    if ca["k"] == "Raise" and st == "Pending" and s["cls"] < c["MaxClass"]:
        for cl in range(s["cls"] + 1, c["MaxClass"] + 1):
            for rr in sorted({s["rr"], True}):
                n = nxt(); n["cls"] = cl; n["rr"] = rr; n["dl"] = t + c["Prep"]; n["lastC"] = record; n["ca"] = NOACT
                out.append(("CRaise", n))
    if ca["k"] == "RR":
        ok = (not c["IncidentRecheck"]) or (st in ("RiskReview", "Timelock") and s["anc"] == ca["inc"])
        if ok and not (st == "Timelock" and s["scA"]):
            n = nxt(); n["lastC"] = record; n["ca"] = NOACT; n["scA"] = True
            if st == "Timelock":
                n["dl"] = min(dl, max(t, s["anc"] + c["TL"]))
            elif st == "RiskReview":
                if c["WithTimelock"]:
                    enter(s, n, "Timelock"); n["dl"] = max(t, s["anc"] + c["TL"])
                else:
                    enter(s, n, "Queued"); n["dl"] = t + c["ExecW"]
            out.append(("CRR", n))
    # clock
    used = len(s["fz"])
    if s["frz"] == "none":
        for k in ("soft", "hard"):
            if k == "hard" and not (w >= s["lastHard"] + c["HardCooldown"]):
                continue
            if c["FreezeBounded"] and not (used < c["Budget"]):
                continue
            n = nxt(); n["frz"] = k
            cap = c["HardCap"] if k == "hard" else c["SoftCap"]
            n["fEnd"] = w + min(cap, c["Budget"] - used) if c["FreezeBounded"] else c["Horizon"] + 1
            out.append(("FreezeStart", n))
    if s["frz"] != "none":
        n = nxt(); n["frz"] = "none"; n["lastHard"] = w if s["frz"] == "hard" else s["lastHard"]; out.append(("Unfreeze", n))
    if c["WithMaint"] and not s["maint"]:
        n = nxt(); n["maint"] = True; out.append(("MaintOn", n))
    if c["WithMaint"] and s["maint"]:
        n = nxt(); n["maint"] = False; out.append(("MaintOff", n))
    settle_ok = c["SettleDelay"] < 0 or not (st == "Succeeded" and free and t >= s["vEnd"] + c["SettleDelay"])
    if w < c["Horizon"] and not urgent(s) and settle_ok:
        n = nxt(); n["w"] = w + 1; n["t"] = t if stopped(s) else t + 1
        fz = set(s["fz"]) | ({w} if s["frz"] != "none" else set())
        n["fz"] = frozenset(x for x in fz if x > w - c["Period"])
        if s["frz"] != "none" and w + 1 >= s["fEnd"]:
            n["frz"] = "none"; n["lastHard"] = w + 1 if s["frz"] == "hard" else s["lastHard"]
        n["phFrz"] = s["phFrz"] + (1 if s["frz"] != "none" else 0)
        n["phStop"] = s["phStop"] + (1 if stopped(s) else 0)
        n["vwT"] = s["vwT"] + (1 if st == "VetoWindow" and free else 0)
        out.append(("Tick", n))
    return out


# ----- properties, transcribed from the module (and PostHoc.tla) -----
def props(c):
    return {
        "TypeOK": lambda s: 0 <= s["t"] <= c["Horizon"] and 0 <= s["w"] <= c["Horizon"] and s["t"] <= s["w"],
        "P1u": lambda s: s["term"] or s["t"] <= c["UBound"],
        "P1w": lambda s: s["term"] or s["w"] <= c["WBound"],
        "P1b": lambda s: (not s["term"]) or s["st"] in TERMINAL,
        "P1bStrict": lambda s: (not s["term"]) or s["st"] in TERMINAL or (c["WithOverride"] and s["vetoed"]) or s["retry"],
        "P2": lambda s: s["lastC"] == NOC or dict(s["lastC"])["from"] in REQ[dict(s["lastC"])["k"]],
        "P3a": lambda s: s["st"] != "Executed" or (s["visTL"] and s["execAt"] >= s["anc"] + c["TL"]),
        "P3b": lambda s: s["st"] != "Executed" or not s["vetoed"],
        "P3": lambda s: s["st"] != "Executed" or (s["visTL"] and s["execAt"] >= s["anc"] + c["TL"] and not s["vetoed"]),
        "P4": lambda s: s["phFrz"] <= c["P4Bound"],
        "P4m": lambda s: s["phStop"] <= c["P4Bound"],
        "P4w": lambda s: s["st"] not in LIVE_TIMED or s["phFrz"] <= c["P4Bound"],
        "P4mw": lambda s: s["st"] not in LIVE_TIMED or s["phStop"] <= c["P4Bound"],
        "ClockBudget": lambda s: (not c["FreezeBounded"]) or len(s["fz"]) <= c["Budget"],
        "P5": lambda s: s["st"] != "Succeeded" or s["w"] - s["enW"] <= c["P5Bound"],
        "X1": lambda s: s["st"] != "Executed" or s["vwT"] > 0,
    }


def dead(c, s):
    return (s["term"] and (s["st"] in {"Defeated", "Executed", "Expired", "Voided", "Spam"}
                           or (s["st"] == "ExecFailed" and not s["retry"])
                           or (s["st"] == "Vetoed" and (not c["WithOverride"] or s["ovr"] >= c["MaxOverride"]
                                                        or s["grounds"] >= c["NumGrounds"])))
            and (c["IncidentRecheck"] or s["ca"] == NOACT))


def bfs(c, action_constraint=None):
    """Distinct reachable states, as TLC counts them (constraint cuts steps out of a state)."""
    seen = set()
    q = deque()
    for s in inits(c):
        k = freeze_state(s)
        if k not in seen:
            seen.add(k); q.append(s)
    while q:
        s = q.popleft()
        if action_constraint == "NotDead" and dead(c, s):
            continue
        for _, n in successors(c, s):
            k = freeze_state(n)
            if k not in seen:
                seen.add(k); q.append(n)
    return len(seen)
