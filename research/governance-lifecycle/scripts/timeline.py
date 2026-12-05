#!/usr/bin/env python3
"""Render TLC counterexample traces (data/tlc/*.trace.json) as plain-language timelines.

Usage: python3 scripts/timeline.py            -> writes data/timelines.md
       python3 scripts/timeline.py --check    -> exit 1 if data/timelines.md is out of date
Standard library only.
"""
import glob, json, os, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

NAMES = {"VetoWindow": "Veto Window", "RiskReview": "Risk Review", "ExecFailed": "Execution Failed"}
KIND = {"Spam": "DesignateSpam", "Void": "VoidProposal", "Raise": "RaiseClass", "RR": "RiskReview"}
PROPERTY_TEXT = {
    "P1u": "P1 fails: the proposal is still not in a terminal state after more governance time than the bound allows",
    "P1w": "P1 fails: the proposal is still not in a terminal state after more wall time than the bound allows",
    "P1b": "P1 (absorption) fails: a proposal that had reached a terminal state has left it",
    "P2": "P2 fails: a council action took effect while the proposal was in a state the action does not require",
    "P3a": "P3 fails: the proposal executed without passing through the timelock",
    "P3b": "P3 fails: the proposal executed although it had been vetoed",
    "P4": "P4 fails: the time frozen while the proposal sat in one state exceeds the freeze budget",
    "P4w": "P4 fails: the time frozen inside one window with a deadline exceeds the freeze budget",
    "P4m": "P4 (with maintenance) fails: the time the clock was stopped inside one state exceeds the freeze budget",
    "P4mw": "P4 (with maintenance) fails: the time the clock was stopped inside one window with a deadline exceeds the freeze budget",
    "P5": "P5 fails: the proposal has stayed in Succeeded for longer than the bound allows",
    "X1": "X1 fails: the proposal executed although the GLF never had an open, unfrozen moment of veto window",
}


def nm(s):
    return NAMES.get(s, s)


def describe(name, ctx, a, b):
    st0, st1 = a["st"], b["st"]
    if name == "DOpen":
        return f"Preparation ends; voting opens. Vote end is governance time {b['dl']}."
    if name == "DClose":
        return f"Voting closes at governance time {a['dl']}: the proposal is {nm(st1)}."
    if name == "LateVote":
        return f"A vote lands inside the late-quorum window; vote end moves from {a['dl']} to {b['dl']}."
    if name == "Settle":
        if st1 == "VetoWindow":
            return f"Someone calls settle(). The proposal enters the Veto Window, which closes at governance time {b['dl']}."
        return (f"Someone calls settle(), but the veto window (vote end {a['vEnd']} + veto window) has already closed, "
                f"so the proposal goes straight to {nm(st1)}" + (f" (ETA {b['dl']})." if st1 == "Timelock" else "."))
    if name == "DVetoEnd":
        return f"The Veto Window closes with no veto; the proposal moves to {nm(st1)}" + (
            f" with ETA {b['dl']}." if st1 == "Timelock" else f" (deadline {b['dl']}).")
    if name == "Veto":
        return f"The GLF veto signer vetoes the proposal (ground {b['grounds']} of the veto grounds used)."
    if name == "ExtendVeto":
        return f"Two GLF members extend the veto window; it now closes at governance time {b['dl']}."
    if name == "Override":
        return (f"The veto is overridden (overrideVeto, reached through a Veto Override proposal). "
                f"The proposal {'gets a fresh' if st1 == 'VetoWindow' else 'moves to'} {nm(st1)}" + (f", ETA {b['dl']}." if st1 == "Timelock" else f", deadline {b['dl']}."))
    if name == "GLFApprove":
        return f"The GLF signer approves Risk Review; the proposal enters {nm(st1)} with ETA {b['dl']}."
    if name == "DRRExpire":
        return "The review window ends with no approval: the proposal expires."
    if name == "DTLEnd":
        return f"The timelock ends; the proposal is Queued. Execution deadline: governance time {b['dl']}."
    if name == "Execute":
        if st1 == "Executed":
            return "Someone calls execute(); the operations run: Executed."
        return f"Someone calls execute(); the operation batch fails inside the call and the failure is caught: the proposal is {nm(st1)}."
    if name == "DQExpire":
        return "The execution window ends unexecuted: the proposal expires."
    if name == "MechVoid":
        return "The proposal is voided mechanically (ProposalVoided with mechanical = true)."
    if name == "Create":
        k = b["ca"]["k"]
        return f"A council member creates a {KIND[k]} action against this proposal while it is {nm(st0)}."
    if name == "CDrop":
        return "The open council action lapses (expiry, stale roster, or its execution reverts)."
    if name in ("CSpam", "CVoid", "CRaise", "CRR"):
        k = KIND[a["ca"]["k"]]
        extra = {"CSpam": "the proposal is designated Spam.", "CVoid": "the proposal is Voided.",
                 "CRaise": f"the class is raised (Risk Review now {'required' if b['rr'] else 'not required'}) and preparation restarts, ending at {b['dl']}.",
                 "CRR": (f"the proposal moves to {nm(st1)}, ETA {b['dl']}." if st1 != st0 else
                         (f"the ETA moves to {b['dl']}." if b["dl"] != a["dl"] else "the approval is recorded but nothing else changes."))}[name]
        return f"The council reaches threshold and executes its {k} action while the proposal is {nm(st0)}: {extra}"
    if name == "FreezeStart":
        return (f"The governance clock is frozen ({b['frz']} freeze); it is due to end at wall time {b['fEnd']}."
                if b["fEnd"] <= HORIZON else f"The governance clock is frozen ({b['frz']} freeze) with no cap and no budget (this control removes both).")
    if name == "Unfreeze":
        return "The council lifts the freeze."
    if name == "MaintOn":
        return "The voting-power ledger begins maintenance: governance time stops."
    if name == "MaintOff":
        return "Maintenance ends: governance time runs again."
    return name


HORIZON = 0


def render(path, horizon):
    global HORIZON
    HORIZON = horizon
    d = json.load(open(path))["counterexample"]
    steps = d["action"]
    s0 = d["state"][0][1]
    lines = [f"- **Start** (wall 0, governance time 0). A proposal is created in Pending. Its class "
             f"{'requires' if s0['rr'] else 'does not require'} Risk Review; retry after a failed execution is "
             f"{'allowed' if s0['retry'] else 'not allowed'}."]
    i = 0
    while i < len(steps):
        a, info, b = steps[i][0][1], steps[i][1], steps[i][2][1]
        if info["name"] == "Tick":
            j = i
            while j + 1 < len(steps) and steps[j + 1][1]["name"] == "Tick":
                j += 1
            first, last = a, steps[j][2][1]
            n = last["w"] - first["w"]
            stoppedn = n - (last["t"] - first["t"])
            what = f"{n} tick{'s' if n != 1 else ''} of wall time pass{'' if n != 1 else 'es'}"
            if stoppedn == n:
                what += ", all with the clock stopped"
            elif stoppedn:
                what += f", {stoppedn} of them with the clock stopped"
            lines.append(f"- wall {first['w']}→{last['w']}, governance time {first['t']}→{last['t']}: {what} "
                         f"(state: {nm(first['st'])}).")
            i = j + 1
            continue
        lines.append(f"- wall {b['w']}, governance time {b['t']}: {describe(info['name'], info.get('context'), a, b)}")
        i += 1
    return lines


def main():
    out = ["# Counterexample traces as timelines", "",
           "Rendered by `scripts/timeline.py` from the TLC traces in `data/tlc/`. Times are model ticks:",
           "one tick stands for one unit of the shortest window (see PREREGISTRATION.md, A-14). \"Governance time\"",
           "is the clock the contracts measure windows in; it stops during a freeze or maintenance. Wall time does not.", ""]
    for path in sorted(glob.glob(os.path.join(HERE, "data/tlc/*.trace.json"))):
        rid = os.path.basename(path).split(".trace")[0]
        log = open(os.path.join(HERE, "data/tlc", rid + ".log")).read()
        prop = log.split("Error: Invariant ")[1].split(" is violated")[0]
        out += [f"## {rid}: {prop}", ""]
        cfg = open(os.path.join(HERE, "model/cfg", rid + ".cfg")).read()
        horizon = int(cfg.split("Horizon = ")[1].split()[0])
        out += render(path, horizon)
        out += [f"- **{PROPERTY_TEXT.get(prop, prop)}.**", ""]
    text = "\n".join(out)
    dest = os.path.join(HERE, "data/timelines.md")
    if "--check" in sys.argv:
        sys.exit(0 if os.path.exists(dest) and open(dest).read() == text else 1)
    open(dest, "w").write(text)


if __name__ == "__main__":
    main()
