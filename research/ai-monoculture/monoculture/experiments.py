"""All runs behind the README. `python -m monoculture.experiments` writes data/*.csv and summary.json."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np

from .chains import Candidate, default_rc7_chain, greybox_release_text_chain, load_studionet
from .model import Incident, Network, run_seeds
from .observed import analyse, load_seats, registry_exposure

HERE = Path(__file__).resolve().parent.parent
DATA = HERE / "data"
N_TX = 20000
SEEDS = range(10)
SWEEP_SEEDS = range(20)
# Background noise per seat, unrelated to any incident: Bradbury's measured rates over
# 24,725 revealed votes (research/vote-independence/data/stats.json): disagree 0.97%,
# timeout 1.1%. Studionet's own disagree share is inflated by test contracts built to
# disagree, so it is used only as a sensitivity case.
NOISE_DISSENT = 0.0097
NOISE_TIMEOUT = 0.011


def _pct(m):
    return None if m is None else round(100 * m["mean"], 2)


def studionet_network(reg, noise_dissent=NOISE_DISSENT, studio_secondary=True, noise_timeout=NOISE_TIMEOUT):
    return Network(chains=[v["chain"] for v in reg.values()], weight=np.ones(len(reg)),
                   committee=5, rotations=3, noise_dissent=noise_dissent, noise_timeout=noise_timeout,
                   studio_secondary=studio_secondary, labels=list(reg))


def studionet_incidents(reg):
    fams = sorted({c.family for v in reg.values() for c in v["chain"]})
    makers = sorted({c.maker for v in reg.values() for c in v["chain"]})
    incs = []
    for g in ("llm-router", "openrouter"):
        for fb in ("fail_fast", "hang"):
            incs.append(("gateway", g, Incident(f"{g} down ({fb})", outage=lambda c, g=g: c.gateway == g, fallback=fb)))
    for f in fams:
        for fb in ("fail_fast", "hang"):
            incs.append(("family", f, Incident(f"{f} down ({fb})", outage=lambda c, f=f: c.family == f, fallback=fb)))
        incs.append(("family", f, Incident(f"{f} changes answers", changed=lambda c, f=f: c.family == f)))
    for m in makers:
        for fb in ("fail_fast", "hang"):
            incs.append(("maker", m, Incident(f"{m} down, all its models ({fb})", outage=lambda c, m=m: c.maker == m, fallback=fb)))
        incs.append(("maker", m, Incident(f"{m} changes answers, all its models", changed=lambda c, m=m: c.maker == m)))
    return incs


def run_studionet(reg, noise):
    rows = []
    for secondary in (True, False):
        net = studionet_network(reg, noise, studio_secondary=secondary)
        for kind, target, inc in studionet_incidents(reg):
            if not secondary and kind != "gateway" and "gpt-6.1-sol" not in target and target != "OpenAI":
                continue  # the no-secondary variant only for the headline incidents
            r = run_seeds(net, inc, N_TX, SEEDS)
            rows.append({"network": "studionet", "studio_secondary": secondary, "kind": kind, "target": target,
                         "incident": inc.name, "fallback": inc.fallback,
                         "seats_down_pct": _pct(r["seat_share_down"]), "seats_changed_pct": _pct(r["seat_share_changed"]),
                         "first_round_accepted_pct": _pct(r["first_round_accepted"]),
                         "undetermined_pct": _pct(r["undetermined"]),
                         "undetermined_lo": round(100 * r["undetermined"]["lo"], 2),
                         "undetermined_hi": round(100 * r["undetermined"]["hi"], 2),
                         "flipped_pct": _pct(r["accepted_changed"]),
                         "flipped_lo": round(100 * r["accepted_changed"]["lo"], 2),
                         "flipped_hi": round(100 * r["accepted_changed"]["hi"], 2),
                         "accepted_error_pct": _pct(r["accepted_error"]),
                         "mean_rounds": round(r["mean_rounds"]["mean"], 3),
                         "appeal_overturns_flip_pct": _pct(r["appeal_overturns_flip"])})
    baseline = run_seeds(studionet_network(reg, noise), Incident("no incident"), N_TX, SEEDS)
    return rows, baseline


def bradbury_weights():
    st = np.array(json.loads((DATA / "bradbury_stake.json").read_text())["stake"], float)
    st = st[st > 0]
    return np.sqrt(st)


INDEPENDENT = [Candidate(f"independent-{i}", f"independent-gw-{i}") for i in range(64)]


def sweep(weight, share, mode, committee=5, rotations=3, noise=NOISE_DISSENT, seeds=SWEEP_SEEDS, n_tx=8000,
          error_agree=False, dependent_chain=None):
    """A share `share` of validators (by count, chosen at random per seed) reach
    their model only through provider X; the rest use their own provider, which
    the incident does not touch. mode: 'down' (X fails, hang = no fallback) or
    'changed' (X's answers change)."""
    n = len(weight)
    target = Candidate("X-model", "X")
    res = []
    for s in seeds:
        rng = np.random.default_rng(7000 + s)
        k = int(round(share * n))
        dep = set(rng.choice(n, size=k, replace=False).tolist())
        chains = [(dependent_chain or [target]) if i in dep else [INDEPENDENT[i]] for i in range(n)]
        net = Network(chains=chains, weight=weight, committee=committee, rotations=rotations,
                      noise_dissent=noise, noise_timeout=NOISE_TIMEOUT, error_agree=error_agree)
        if mode == "down":
            inc = Incident("X down", outage=lambda c: c.gateway == "X", fallback="hang")
        else:
            inc = Incident("X changed", changed=lambda c: c.gateway == "X")
        r = run_seeds(net, inc, n_tx, [s])
        res.append(r)
    keys = ("undetermined", "accepted_changed", "accepted_error", "first_round_accepted")
    out = {}
    for key in keys:
        a = np.array([r[key]["mean"] for r in res])
        out[key] = (float(a.mean()), float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5)))
    ap = [r["appeal_overturns_flip"]["mean"] for r in res if r["appeal_overturns_flip"]]
    out["appeal_overturns_flip"] = float(np.mean(ap)) if ap else None
    return out


def run_sweeps(noise):
    w = bradbury_weights()
    rows = []
    for committee in (5, 7):
        for mode in ("down", "changed"):
            for share in np.round(np.arange(0, 1.0001, 0.05), 2):
                r = sweep(w, share, mode, committee=committee, noise=noise)
                rows.append({"population": "bradbury_sqrt_stake", "committee": committee, "mode": mode,
                             "share_dependent": float(share),
                             "undetermined_pct": round(100 * r["undetermined"][0], 2),
                             "undetermined_lo": round(100 * r["undetermined"][1], 2),
                             "undetermined_hi": round(100 * r["undetermined"][2], 2),
                             "flipped_pct": round(100 * r["accepted_changed"][0], 2),
                             "flipped_lo": round(100 * r["accepted_changed"][1], 2),
                             "flipped_hi": round(100 * r["accepted_changed"][2], 2),
                             "first_round_accepted_pct": round(100 * r["first_round_accepted"][0], 2),
                             "appeal_overturns_flip_pct": None if r["appeal_overturns_flip"] is None
                             else round(100 * r["appeal_overturns_flip"], 1)})
    return rows


def threshold(rows, committee, mode, col, limit=1.0):
    """Largest swept share with metric below `limit` percent."""
    ok = [r["share_dependent"] for r in rows
          if r["committee"] == committee and r["mode"] == mode and r[col] < limit]
    xs = sorted(r["share_dependent"] for r in rows if r["committee"] == committee and r["mode"] == mode)
    best = 0.0
    for x in xs:
        if x in ok:
            best = x
        else:
            break
    return best


def run_defaults(noise):
    """Whole-network outcomes if every validator ran one of the default setups."""
    w = bradbury_weights()
    n = len(w)
    setups = {
        "rc7_default_all_four_keys_bool": default_rc7_chain({"HEURISTKEY", "ANTHROPICKEY", "XAIKEY", "GEMINIKEY"}, "bool"),
        "rc7_default_all_four_keys_text": default_rc7_chain({"HEURISTKEY", "ANTHROPICKEY", "XAIKEY", "GEMINIKEY"}, "text"),
        "rc7_default_heurist_key_only": default_rc7_chain({"HEURISTKEY"}, "bool"),
        "greybox_release_openrouter_key_only": greybox_release_text_chain({"OPENROUTERKEY"}),
        "greybox_release_openrouter_heurist_ionet": greybox_release_text_chain({"OPENROUTERKEY", "HEURISTKEY", "IOINTELLIGENCEKEY"}),
    }
    rows = []
    for name, chain in setups.items():
        first = chain[0]
        gws = sorted({c.gateway for c in chain})
        incs = [Incident(f"{first.family} changes answers", changed=lambda c, f=first.family: c.family == f)]
        for g in gws:
            for fb in ("fail_fast", "hang"):
                incs.append(Incident(f"{g} down ({fb})", outage=lambda c, g=g: c.gateway == g, fallback=fb))
        for inc in incs:
            net = Network(chains=[chain] * n, weight=w, committee=5, rotations=3,
                          noise_dissent=NOISE_DISSENT, noise_timeout=NOISE_TIMEOUT)
            r = run_seeds(net, inc, 5000, range(5))
            rows.append({"setup": name, "chain": " > ".join(f"{c.family}@{c.gateway}" for c in chain),
                         "incident": inc.name, "undetermined_pct": _pct(r["undetermined"]),
                         "flipped_pct": _pct(r["accepted_changed"]),
                         "accepted_base_pct": _pct(r["accepted_base"])})
    return rows, {k: [f"{c.family}@{c.gateway}" for c in v] for k, v in setups.items()}


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    reg = load_studionet(DATA / "studionet_validators_raw.json")
    txs = load_seats(DATA / "seats.jsonl")
    obs = analyse(txs, reg)
    exp = registry_exposure(reg)
    v = obs["votes"]
    studio_noise = v.get("disagree", 0) / max(1, v.get("agree", 0) + v.get("disagree", 0))
    noise = NOISE_DISSENT
    stud, baseline = run_studionet(reg, noise)
    write_csv(DATA / "studionet_incidents.csv", stud)
    sw = run_sweeps(noise)
    write_csv(DATA / "share_sweep.csv", sw)
    sens = run_sensitivity(reg, noise, studio_noise)
    write_csv(DATA / "sensitivity.csv", sens)
    fb = run_fallback_checks()
    write_csv(DATA / "fallback_checks.csv", fb)
    dflt, chains = run_defaults(noise)
    write_csv(DATA / "default_setups.csv", dflt)
    summary = {
        "observed": obs, "studionet_exposure": exp, "noise_dissent_used": noise, "noise_timeout_used": NOISE_TIMEOUT,
        "studionet_observed_disagree_share": studio_noise,
        "studionet_baseline": baseline, "default_chains": chains,
        "thresholds": {f"c{c}_{m}": {"max_share_below_1pct": threshold(sw, c, m, col)}
                       for c in (5, 7) for m, col in (("down", "undetermined_pct"), ("changed", "flipped_pct"))},
        "params": {"n_tx": N_TX, "seeds": list(SEEDS), "sweep_seeds": len(SWEEP_SEEDS), "seed_base": 20261204},
    }
    (DATA / "summary.json").write_text(json.dumps(summary, indent=1, default=str))
    print("wrote", len(stud), "incident rows,", len(sw), "sweep rows,", len(sens), "sensitivity rows")


def run_fallback_checks():
    """Does a second provider help? Half of Bradbury's validators depend on X."""
    w = bradbury_weights()
    n = len(w)
    X = Candidate("X-model", "X")
    out = []
    cases = [("X only", lambda i: [X]),
             ("X, then the validator's own second provider", lambda i: [X, INDEPENDENT[i]]),
             ("X, then one second provider shared by all of them (Y)", lambda i: [X, Candidate("Y-model", "Y")])]
    incs = [("X down, calls fail fast", Incident("X down", outage=lambda c: c.gateway == "X")),
            ("X down, calls hang past the deadline", Incident("X down", outage=lambda c: c.gateway == "X", fallback="hang")),
            ("X and Y down together, fail fast", Incident("X+Y down", outage=lambda c: c.gateway in ("X", "Y"))),
            ("X changes its answers", Incident("X changed", changed=lambda c: c.gateway == "X"))]
    for cname, mk in cases:
        for iname, inc in incs:
            vals = []
            for s_ in range(10):
                rng = np.random.default_rng(9000 + s_)
                dep = set(rng.choice(n, size=n // 2, replace=False).tolist())
                chains = [mk(i) if i in dep else [INDEPENDENT[i]] for i in range(n)]
                net = Network(chains=chains, weight=w, noise_dissent=NOISE_DISSENT, noise_timeout=NOISE_TIMEOUT)
                vals.append(run_seeds(net, inc, 8000, [s_]))
            out.append({"dependents_50pct_use": cname, "incident": iname,
                        "undetermined_pct": round(float(100 * np.mean([v["undetermined"]["mean"] for v in vals])), 2),
                        "flipped_pct": round(float(100 * np.mean([v["accepted_changed"]["mean"] for v in vals])), 2)})
    return out


def run_sensitivity(reg, noise, studio_noise):
    """Headline studionet incidents under changed assumptions."""
    rows = []
    heads = [("llm-router down", lambda c: c.gateway == "llm-router", None),
             ("gpt-6.1-sol down", lambda c: c.family == "gpt-6.1-sol", None),
             ("gpt-6.1-sol changes answers", None, lambda c: c.family == "gpt-6.1-sol"),
             ("OpenAI changes answers (gpt-6.1-sol and gpt-oss-120b)", None, lambda c: c.maker == "OpenAI")]
    variants = []
    for sev in (1.0, 0.5, 0.2):
        for fb in ("fail_fast", "hang"):
            variants.append((f"severity {sev}, {fb}", dict(severity=sev, fallback=fb), {}))
    variants += [
        ("no background noise", dict(), {"noise_dissent": 0.0, "noise_timeout": 0.0}),
        ("background dissent x3 (2.9%)", dict(), {"noise_dissent": 3 * noise}),
        (f"background dissent = studionet's observed {100 * studio_noise:.1f}%", dict(), {"noise_dissent": studio_noise}),
        ("no rotations", dict(), {"rotations": 0}),
        ("no Studio secondary", dict(), {"studio_secondary": False}),
        ("DOWN seats agree on an error (Studio error results)", dict(), {"error_agree": True}),
        ("committee 7", dict(), {"committee": 7}),
    ]
    for hname, outage, changed in heads:
        for vname, ikw, nkw in variants:
            if changed is not None and vname.startswith("severity") and vname != "severity 1.0, fail_fast":
                continue  # severity and fallback timing only apply to outages
            net = studionet_network(reg, noise)
            for k, val in nkw.items():
                setattr(net, k, val)
            kw = {"severity": 1.0, "fallback": "fail_fast", **ikw}
            inc = Incident(hname, outage=outage, **kw) if changed is None else Incident(hname, changed=changed)
            r = run_seeds(net, inc, 10000, range(5))
            rows.append({"incident": hname, "variant": vname,
                         "undetermined_pct": _pct(r["undetermined"]), "flipped_pct": _pct(r["accepted_changed"]),
                         "accepted_error_pct": _pct(r["accepted_error"]),
                         "first_round_accepted_pct": _pct(r["first_round_accepted"])})
    return rows


if __name__ == "__main__":
    main()
