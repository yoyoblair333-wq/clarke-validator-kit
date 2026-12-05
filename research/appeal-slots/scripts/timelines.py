#!/usr/bin/env python3
"""Turn every TLC counterexample in data/tlc/*.trace.json into a plain-language timeline.

Writes data/timelines.md.   python3 scripts/timelines.py
"""
import glob, json, os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = json.load(open(os.path.join(HERE, "prereg.json")))
RUNS = {r["id"]: r for r in P["runs"]}
WHY = {
    "P1a": "a present actor wanted to appeal, and no appeal was admitted before the window closed",
    "P1b": "every actor wanted to appeal and not all were absent, yet no appeal was admitted",
    "P2": "two appeals were admitted for the same decision",
    "P2s": "a protocol-following submission was rejected because another appeal had already been admitted",
    "P4b": "funds were left stranded in a bond lock after settlement",
    "P3": "the adversary could choose among more slot-1 holders than its reveal/withhold choices allow",
    "P3r": "the slot-1 holder that was drawn lies outside the commit design's influence set",
}


def states(tr):
    c = tr["counterexample"]
    seq = [c["action"][0][0][1]] + [step[2][1] for step in c["action"]]
    names = [step[1]["name"] for step in c["action"]]
    return seq, names


def actor(a, K):
    return "the pool (actor 1)" if a == 1 else f"actor {a}"


def appeal_timeline(rid, inv, tr):
    seq, names = states(tr)
    cfg = dict(P["slot_appeal_base"]); cfg.update(RUNS[rid]["config"])
    K, L, W = cfg["K"], cfg["L"], cfg["W"]
    s0 = seq[0]
    order = s0["order"]
    lines = [f"**{rid} / {inv}** ({RUNS[rid]['role']}; K = {K}, F = {cfg['F']}, L = {L}, W = {W}, "
             f"latency up to {cfg['MaxLat']}, rule {cfg['Rule']}"
             + ("" if cfg["Guard"] else ", no admit-once guard")
             + (", payout without remainder rule" if cfg["PayoutRule"] == "floor" else "") + ")", ""]
    slots = ", ".join(f"slot {j + 1}: {actor(a, K)}" for j, a in enumerate(order))
    lines.append(f"- Lottery: {slots}. Wants to appeal: {', '.join(actor(a, K) for a in s0['willing']) or 'nobody'}. "
                 f"Absent: {', '.join(actor(a, K) for a in s0['absent']) or 'nobody'}.")
    for prev, cur, nm in zip(seq, seq[1:], names):
        t = cur["t"]
        if nm == "Tick":
            continue
        if nm == "Submit":
            a = next(x for x in range(1, K + 1) if cur["sub"][x - 1] >= 0 and prev["sub"][x - 1] < 0)
            j = order.index(a) + 1
            lines.append(f"- t = {t}: {actor(a, K)} (slot {j}) sends its appeal with the bond.")
        elif nm == "Land":
            a = next(x for x in range(1, K + 1) if cur["sub"][x - 1] < 0 and prev["sub"][x - 1] >= 0)
            if len(cur["admitted"]) > len(prev["admitted"]):
                lines.append(f"- t = {t}: {actor(a, K)}'s appeal is included and admitted.")
            elif cur["dup"] > prev["dup"]:
                lines.append(f"- t = {t}: {actor(a, K)}'s appeal is included after another was admitted: "
                             f"rejected as a duplicate, bond refunded.")
            else:
                lines.append(f"- t = {t}: {actor(a, K)}'s appeal is included outside its right "
                             f"(slot closed or window over): rejected, bond refunded.")
        elif nm == "Settle":
            lines.append(f"- t = {t}: the window closes; outcome: {cur['outcome']}. "
                         f"Admitted: {', '.join(actor(a, K) for a in cur['admitted']) or 'none'}. "
                         + (f"Bond locks left: {cur['locked']}." if any(cur["locked"]) else ""))
    lines.append(f"- Violation: {WHY[inv]}.")
    return lines


def seed_timeline(rid, inv, tr):
    seq, names = states(tr)
    cfg = RUNS[rid]["config"]
    s0 = seq[0]
    lines = [f"**{rid} / {inv}** ({RUNS[rid]['role']}; {cfg['N']} revealers, values mod {cfg['M']}, "
             f"{cfg['K']} honest eligible ids, up to {cfg['S']} sybil ids, design {cfg['Design']}"
             + (", registration guard missing" if cfg["GuardBug"] else "") + ")", ""]
    lines.append(f"- Committed values: {s0['val']}; adversarial revealer(s): {s0['adv']}.")
    for prev, cur, nm in zip(seq, seq[1:], names):
        if nm == "Register":
            lines.append(f"- The adversary registers sybil id {cfg['K'] + cur['nsyb']} (phase: {prev['phase']}).")
        elif nm == "Close":
            lines.append(f"- Registration closes with {cur['nclose']} sybil id(s); reveals begin.")
        elif nm in ("Reveal", "RevealFree"):
            r = next(i + 1 for i in range(cfg["N"]) if cur["acted"][i] != prev["acted"][i])
            v = cur["rv"][r - 1]
            note = "" if v == s0["val"][r - 1] else f" (not its committed value {s0['val'][r - 1]})"
            lines.append(f"- Revealer {r} reveals {v}{note}.")
        elif nm == "Withhold":
            r = next(i + 1 for i in range(cfg["N"]) if cur["acted"][i] != prev["acted"][i])
            lines.append(f"- Revealer {r} withholds (counts as 0, and is struck).")
        elif nm == "Draw":
            n = cfg["K"] + cur["nsyb"]
            seed = sum(x for x in cur["rv"] if x >= 0) % cfg["M"]
            lines.append(f"- Draw: seed = {seed}, eligible ids 1..{n}, slot 1 goes to id {cur['holder']}.")
    last = seq[-1]
    adv = set(last["adv"])
    honest = sum(v for i, v in enumerate(last["val"]) if i + 1 not in adv)
    advvals = [last["val"][r - 1] for r in sorted(adv)]
    commit = {sum(c) for m in range(len(advvals) + 1) for c in __import__("itertools").combinations(advvals, m)}
    choices = set(range(cfg["M"])) if cfg["Design"] == "free" else commit
    syb = range(last["nclose"], cfg["S"] + 1) if (cfg["Design"] == "late" or cfg["GuardBug"]) else [last["nclose"]]
    hold = lambda xs, ns: sorted({(honest + x) % cfg["M"] % (cfg["K"] + n) + 1 for x in xs for n in ns})
    if inv == "P3":
        lines.append(f"- What the adversary controls under this design: added value in {sorted(choices)}, "
                     f"sybil count in {list(syb)}. Reachable slot-1 holders: {hold(choices, syb)} "
                     f"-- {len(hold(choices, syb))} > 2^{cfg['AdvN']}.")
    else:
        lines.append(f"- The commit design allows only: added value in {sorted(commit)}, sybil count {last['nclose']}, "
                     f"so slot 1 in {hold(commit, [last['nclose']])}; id {last['holder']} is outside it.")
    lines.append(f"- Violation: {WHY[inv]}.")
    return lines


def build():
    out = ["# Counterexamples as timelines", "",
           "Every TLC counterexample in `data/tlc/`, in time order. `t` is the tick (one second in the sizing). "
           "Steps where only the clock moves are left out.", ""]
    for p in sorted(glob.glob(os.path.join(HERE, "data", "tlc", "*.trace.json"))):
        rid, inv = os.path.basename(p).split(".")[:2]
        tr = json.load(open(p))
        lines = appeal_timeline(rid, inv, tr) if RUNS[rid]["module"] == "SlotAppeal" else seed_timeline(rid, inv, tr)
        out += lines + [""]
    return "\n".join(out)


def main():
    text = build()
    open(os.path.join(HERE, "data", "timelines.md"), "w").write(text)
    print(text)


if __name__ == "__main__":
    main()
