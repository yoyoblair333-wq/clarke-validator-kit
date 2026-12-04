"""Turn the surviving discoveries into on-chain claims: sentence + machine-readable hypothesis + pinned slice.

    python -m atlas.claims   -> data/claims.json, data/slices/early_quorum.csv, data/slices/rotations.csv
Sentences are written from templates filled with the recomputed numbers, so wording and numbers agree.
Two false controls are included on purpose (F1 wrong direction, F2 overstated wording)."""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data")
ATLAS_FILES = ("atlas_tx.csv.gz", "atlas_rounds.csv.gz", "atlas_seats.csv.gz", "atlas_sources.csv.gz")


def sha256_file(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def atlas_root(data=DATA):
    """SHA-256 over the sorted lines '<sha256>  <file>' of the four atlas tables."""
    lines = sorted(f"{sha256_file(os.path.join(data, n))}  {n}" for n in ATLAS_FILES)
    return hashlib.sha256(("\n".join(lines) + "\n").encode()).hexdigest()


def write_slice(name, text, data=DATA):
    p = os.path.join(data, "slices", name + ".csv")
    with open(p, "w", newline="") as f:
        f.write(text)
    return {"path": "data/slices/" + name + ".csv", "sha256": hashlib.sha256(text.encode()).hexdigest(),
            "bytes": len(text.encode())}


def pct(x):
    return f"{100 * x:.1f}%"


def build(data=DATA):
    disc = json.load(open(os.path.join(data, "discoveries.json")))
    sl = disc["slices"]
    eq = disc["early_quorum"]["all"]
    rot = disc["rotations"]
    sl["early_quorum"] = write_slice("early_quorum", f"k,n\n{eq['exactly_two_cancelled']},{eq['rounds']}\n", data)
    sl["rotations"] = write_slice("rotations", f"k,n\n{rot['rotation_equals_rounds_minus_1']},{rot['with_both_fields']}\n", data)

    def st(key):
        return sl[key]["stats"]

    def share(s, side):
        return s[f"{side}_events"] / s[f"{side}_n"]

    a = st("same_family_affinity")
    t = st("timeout_claude_sonnet")
    r = st("idle_router")
    g = st("idle_grok")
    o = st("disagree_top_raw_family")
    claims = [
        {"id": "C1", "slice": "same_family_affinity", "test": "cmh", "params": {"direction": "less", "alpha": 0.05},
         "truth": True, "discovery": "same_family_affinity",
         "claim": (f"On studionet, a validator disagreed less often with a leader of its own model family than with "
                   f"other leaders on the same contract: {pct(share(a, 'exposed'))} vs {pct(share(a, 'unexposed'))} "
                   f"of votes, stratified odds ratio {a['or_mh']:.2f}.")},
        {"id": "C2", "slice": "timeout_claude_sonnet", "test": "cmh", "params": {"direction": "greater", "alpha": 0.05},
         "truth": True, "discovery": "timeout_by_family",
         "claim": (f"Validator seats configured with claude-sonnet-5.5 timed out more often than the other seats in the "
                   f"same consensus round: {t['exposed_events']} of {t['exposed_n']} seats vs {t['unexposed_events']} "
                   f"of {t['unexposed_n']}, odds ratio about {t['or_mh']:.0f}.")},
        {"id": "C3", "slice": "idle_router", "test": "cmh", "params": {"direction": "greater", "alpha": 0.05},
         "truth": True, "discovery": "idle_by_gateway",
         "claim": (f"Validators that reach their model through the LLM router had their vote cancelled at early quorum "
                   f"more often than OpenRouter validators in the same round: {pct(share(r, 'exposed'))} vs "
                   f"{pct(share(r, 'unexposed'))}, odds ratio {r['or_mh']:.2f}.")},
        {"id": "C4", "slice": "idle_grok", "test": "cmh", "params": {"direction": "greater", "alpha": 0.05},
         "truth": True, "discovery": "idle_by_family",
         "claim": (f"grok-4.3 validator seats were cancelled before voting more often than other seats in the same "
                   f"round: {g['exposed_events']} of {g['exposed_n']} vs {g['unexposed_events']} of "
                   f"{g['unexposed_n']}, odds ratio {g['or_mh']:.2f}.")},
        {"id": "C5", "slice": "disagree_top_raw_family", "test": "cmh", "params": {"direction": "none", "alpha": 0.05},
         "truth": True, "discovery": "disagree_by_validator_family",
         "claim": (f"{sl['disagree_top_raw_family']['family']} validators disagreed with the leader in "
                   f"{o['exposed_events']} of {o['exposed_n']} votes ({pct(share(o, 'exposed'))}), but compared with "
                   f"other validators judging the same round they did not disagree significantly more often "
                   f"(odds ratio {o['or_mh']:.2f}, p = {o['p']:.2f}).")},
        {"id": "C6", "slice": "early_quorum", "test": "prop", "params": {"low": 0.70, "high": 0.78},
         "truth": True, "discovery": "early_quorum",
         "claim": (f"In {eq['rounds']} complete single-round accepted transactions, {eq['exactly_two_cancelled']} "
                   f"({pct(eq['share_two'])}) recorded exactly two cancelled (idle) validator votes, so only three "
                   f"of five opinions were kept.")},
        {"id": "C7", "slice": "rotations", "test": "prop", "params": {"low": 0.99, "high": 1.0},
         "truth": True, "discovery": "rotations",
         "claim": (f"In {rot['rotation_equals_rounds_minus_1']} of {rot['with_both_fields']} transactions the "
                   f"receipt's rotation count equals the number of consensus rounds minus one.")},
        {"id": "F1", "slice": "same_family_affinity", "test": "cmh", "params": {"direction": "greater", "alpha": 0.05},
         "truth": False, "control": "wrong direction (machine hypothesis and sentence both say 'more')",
         "claim": (f"On studionet, a validator disagreed more often with a leader of its own model family than with "
                   f"other leaders on the same contract (stratified odds ratio {a['or_mh']:.2f}).")},
        {"id": "F2", "slice": "timeout_claude_sonnet", "test": "cmh", "params": {"direction": "greater", "alpha": 0.05},
         "truth": False, "control": "overstated wording (hypothesis right, sentence says 'every')",
         "claim": "Every validator timeout on studionet came from a seat configured with claude-sonnet-5.5."},
    ]
    root = atlas_root(data)
    for c in claims:
        c.update({"slice_path": sl[c["slice"]]["path"], "slice_sha256": sl[c["slice"]]["sha256"],
                  "slice_bytes": sl[c["slice"]]["bytes"], "atlas_sha256": root})
    out = {"atlas_sha256": root, "atlas_files": list(ATLAS_FILES), "claims": claims, "repeats": ["C1", "C5"]}
    with open(os.path.join(data, "claims.json"), "w") as f:
        json.dump(out, f, indent=1)
    return out


if __name__ == "__main__":
    o = build()
    for c in o["claims"]:
        print(c["id"], c["slice_bytes"], c["claim"])
    sys.exit(0)
