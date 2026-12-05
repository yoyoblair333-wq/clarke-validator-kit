"""Receipt -> the signals a bond buyer can read on a pending verdict.

Two receipt shapes occur in the kit corpus:
  * "rounds" (trimmed by the kit's fetchers): tx["rounds"][i] = {"consensus_round", "leader": [...], "validators": [...]}
  * "raw" (full gen_getTransactionByHash): tx["consensus_history"]["consensus_results"][i] =
    {"consensus_round", "leader_result": [...], "validator_results": [...]}
Both are reduced to the same per-round list of seats {"role", "vote", "model"}.

Signals (all read from the receipt; nothing here looks at the verdict's value):
  rounds        consensus rounds recorded
  rotations     tx["rotation_count"]
  disagree      disagree votes over all rounds (leader's own validator seat included)
  disagree_last disagree votes in the last round
  timeouts      timeout votes over all rounds
  families      distinct model families among seats that produced a result in the last round
  leader_only   1 if the transaction ran leader-only (no validator seats voted)
  undetermined  1 if result_name is not MAJORITY_AGREE
Standard library only."""
import re

VOTES = ("agree", "disagree", "timeout", "idle")


def family(model) -> str:
    """'policy:prd-gpt-6.1-sol' / 'openai/gpt-6.1-sol' -> 'gpt'; None -> ''."""
    if not model:
        return ""
    s = str(model).lower().split("/")[-1].split(":")[-1]
    if s.startswith("prd-"):
        s = s[4:]
    m = re.match(r"[a-z]+", s)
    return m.group(0) if m else ""


def _seat(role, x) -> dict:
    nc = x.get("node_config") or {}
    model = x.get("configured_model") or x.get("model") or nc.get("model") or (nc.get("primary_model") or {}).get("model")
    vote = x.get("vote")
    return {"role": role, "vote": str(vote).lower() if vote is not None else None, "model": model,
            "ok": str(x.get("execution_result") or "").upper() == "SUCCESS"}


def rounds_of(tx: dict) -> list:
    """List of rounds; each {"name": consensus_round, "seats": [...]}. Leader's proposing seat has vote None."""
    out = []
    if isinstance(tx.get("rounds"), list) and tx["rounds"]:
        for r in tx["rounds"]:
            seats = [_seat("leader" if (s.get("mode") == "leader" or (i == 0 and s.get("vote") is None)) else "validator", s)
                     for i, s in enumerate(r.get("leader") or [])]
            seats += [_seat("validator", s) for s in (r.get("validators") or [])]
            out.append({"name": r.get("consensus_round"), "seats": seats})
        return out
    ch = (tx.get("consensus_history") or {}).get("consensus_results") or []
    for r in ch:
        seats = [_seat("leader" if s.get("mode") == "leader" else "validator", s) for s in (r.get("leader_result") or [])]
        seats += [_seat("validator", s) for s in (r.get("validator_results") or [])]
        out.append({"name": r.get("consensus_round"), "seats": seats})
    return out


def signals(tx: dict) -> dict:
    rs = rounds_of(tx)
    cnt = {v: 0 for v in VOTES}
    last = {v: 0 for v in VOTES}
    for i, r in enumerate(rs):
        for s in r["seats"]:
            if s["vote"] in cnt:
                cnt[s["vote"]] += 1
                if i == len(rs) - 1:
                    last[s["vote"]] += 1
    fams = set()
    if rs:
        for s in rs[-1]["seats"]:
            if s["vote"] in ("agree", "disagree") or (s["role"] == "leader" and s["ok"]):
                f = family(s["model"])
                if f:
                    fams.add(f)
    leader_only = 1 if (tx.get("leader_only") is True or tx.get("execution_mode") == "LEADER_ONLY") else 0
    if not leader_only and rs and not any(s["vote"] in ("agree", "disagree", "timeout") for r in rs for s in r["seats"]):
        leader_only = 1
    leader_model = ""
    if rs:
        ld = [s for s in rs[-1]["seats"] if s["role"] == "leader"]
        leader_model = ld[0]["model"] if ld else ""
    return {
        "rounds": len(rs),
        "rotations": int(tx.get("rotation_count") or 0),
        "disagree": cnt["disagree"],
        "disagree_last": last["disagree"],
        "agree_last": last["agree"],
        "timeouts": cnt["timeout"],
        "idle": cnt["idle"],
        "families": len(fams),
        "leader_family": family(leader_model),
        "leader_only": leader_only,
        "undetermined": 0 if str(tx.get("result_name")) == "MAJORITY_AGREE" else 1,
        "result_name": str(tx.get("result_name")),
    }
