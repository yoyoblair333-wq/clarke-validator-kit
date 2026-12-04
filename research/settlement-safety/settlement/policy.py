"""The machine-readable settlement policy, and a reference evaluator an EVM-side relay can port line by line."""
from __future__ import annotations

from dataclasses import dataclass, field

from . import risk

SCHEMA = "genlayer-settlement-policy/v1"
STATUS = {"Accepted": 5, "Undetermined": 6, "Finalized": 7, "Canceled": 8, "AppealRevealing": 9,
          "AppealCommitting": 10, "ValidatorsTimeout": 11, "LeaderTimeout": 12}
EVENTS = {  # ConsensusMain topics, as decoded by the dashboard (src/consensus/core.mjs) and full-history/collect.js
    "TransactionAccepted": "0xf250caa116f9eac0e4e82d403f131ce0a520b6c232dbcbe270b3729b0aaca09e",
    "TransactionFinalized": "0x24196ec40f90671b7144e716978686b4f3c7d6b00b23da3971ef2b52af27d87f",
    "AppealStarted": "0x08e6523db104b48b6f1a359653498b9739ec31f6e03abb21e7acf4d73f0a48ff",
    "TransactionLeaderTimeout": "0xe51a41760ba25c8a4ac33894d5eb8698cf110a90d4e6f764fa0579ec8767b466",
    "TransactionUndetermined": "0xb9f69df2250e1788b862d0715b1dad98b2a50311c017ebb71f6cd83de656b06d",
}
BRADBURY_CONSENSUS_MAIN = "0x0f4f0e05475723790e4a2ed0598370783c300926"

FAST_WAIT_S = 180         # where 30 of 31 observed appeals on Accepted verdicts had already been filed
FAST_MIN_WINDOW_S = 600   # below this window length the fast lane saves too little to be worth its risk
GUARDS = {
    "STATUS_ACCEPTED": "gen_getTransactionStatus (or lifecycle storedStatus) is Accepted (5) at the moment of acting.",
    "DECISION_ACTIVE": "gen_getTransactionLifecycle: decisionActive is true and decisionId equals the id first seen at acceptance.",
    "NO_APPEAL_ON_TX": "No AppealStarted log for this txId since the decision block (and status never 9/10).",
    "NO_OPEN_APPEAL_UPSTREAM": "No AppealStarted on any earlier, still non-finalized transaction to the same recipient contract "
                               "(a successful appeal there can send this transaction back for recomputation).",
    "RECEIPT_SUCCESS": "The receipt's execution result is a successful return; Accepted and Finalized do not mean success.",
    "WINDOW_KNOWN": "The appeal window of this network is measured or read, not assumed; the fast lane is off when it is "
                    f"under {FAST_MIN_WINDOW_S} s or unknown.",
    "FINALIZE_ACTION_OR_FINALIZED": "Stored status Finalized (7). resolutionAction 'Finalize' alone means the window has "
                                    "elapsed but finalization is not yet recorded: wait for 7.",
    "READ_LATEST_FINAL": "Read contract state with transactionHashVariant LATEST_FINAL after finality.",
}


def build(inp: dict) -> dict:
    acc = risk.accepted_cohort(inp)
    neg = risk.no_result_cohort(inp)
    rows = {r.wait_s: r for r in risk.residual_table(inp, acc)}
    fast = rows[FAST_WAIT_S] if FAST_WAIT_S in rows else risk.residual_table(inp, acc, [FAST_WAIT_S])[0]
    zero = rows[0]
    b = inp["bradbury"]
    sa, sf, of = b["submit_to_accepted_s"], b["submit_to_finalized_s"], b["other_submit_to_finalized_s"]
    r6 = lambda x: float(f"{x:.6g}")  # noqa: E731

    def resid(r):
        return {"pAppealLater": r6(r.p_appeal_later), "pAppealLaterU95": r6(r.p_appeal_later_u95),
                "pChangePoint": r6(r.p_change_point), "pChangePlanningU95": r6(r.p_change_planning),
                "pChangeWorstU95": r6(r.p_change_worst)}

    tiers = [
        {"id": "T0_PROVISIONAL", "use": "Display and notifications that are visibly provisional and cost nothing to undo.",
         "valueGuidance": "No value moves.",
         "waitFor": "ACCEPTED", "minSecondsAfterDecision": 0,
         "guards": ["STATUS_ACCEPTED", "RECEIPT_SUCCESS"],
         "residualRisk": resid(zero),
         "latencyFromSubmissionSeconds": {"p50": sa["p50"], "p99": sa["p99"]},
         "onAppealAfterAct": "Mark provisional again; show 'under appeal'; re-render on the new decision."},
        {"id": "T1_FAST_REVERSIBLE", "use": "Low-value, reversible or capped effects: points, quotas, off-chain credits, "
                                           "accounting entries you can claw back.",
         "valueGuidance": "Per-transaction value at most 'maxValuePerTx' and total value acted on but not yet finalized at "
                          "most 'maxUnfinalizedExposure' (both in the consumer's own asset; set them to a loss you can absorb). "
                          "An adversary chooses when to appeal, so treat the whole unfinalized exposure as attackable.",
         "waitFor": "ACCEPTED_PLUS", "minSecondsAfterDecision": FAST_WAIT_S,
         "guards": ["STATUS_ACCEPTED", "DECISION_ACTIVE", "NO_APPEAL_ON_TX", "NO_OPEN_APPEAL_UPSTREAM",
                    "RECEIPT_SUCCESS", "WINDOW_KNOWN"],
         "residualRisk": resid(fast),
         "latencyFromSubmissionSeconds": {"p50": sa["p50"] + FAST_WAIT_S, "p99": sa["p99"] + FAST_WAIT_S},
         "onAppealAfterAct": "Freeze the credited effect; claw back if the decision changes; keep it if the appeal fails."},
        {"id": "T2_IRREVERSIBLE", "use": "Anything irreversible that a third party could profit from reversing: DeFi "
                                        "settlement, liquidations, loan or insurance payouts, token mints.",
         "valueGuidance": "Any value above the T1 caps.",
         "waitFor": "FINALIZED", "minSecondsAfterDecision": None,
         "guards": ["FINALIZE_ACTION_OR_FINALIZED", "RECEIPT_SUCCESS", "READ_LATEST_FINAL"],
         "residualRisk": {"pChangeProtocol": 0.0, "basis": "docs (no appeal after finality) and the formal-model study's "
                          "A01_FinalIsStable over 30.9M states; residual risks are outside consensus (chain or contract bugs)."},
         "latencyFromSubmissionSeconds": {"p50": sf["p50"], "p99": sf["p99"], "max_observed": sf["max"],
                                          "appealed_or_unusual_p90": of["p90"], "appealed_or_unusual_max": of["max"]},
         "onAppealAfterAct": "Not applicable: nothing can be appealed after finality."},
        {"id": "T3_BRIDGE", "use": "Cross-chain release, mint or unlock on another chain (bridges).",
         "valueGuidance": "All values.",
         "waitFor": "FINALIZED", "minSecondsAfterDecision": None,
         "guards": ["FINALIZE_ACTION_OR_FINALIZED", "RECEIPT_SUCCESS", "READ_LATEST_FINAL"],
         "extra": "GenLayer external messages are emitted only on finalization. For withdrawals to Ethereum, also wait for "
                  "the parent-chain assertion to be confirmed after its challenge period (rollup-integration page).",
         "residualRisk": {"pChangeProtocol": 0.0},
         "latencyFromSubmissionSeconds": {"p50": sf["p50"], "p99": sf["p99"]},
         "onAppealAfterAct": "Not applicable."},
    ]
    curve = [{"waitSeconds": r.wait_s, **resid(r)} for r in risk.residual_table(inp, acc)]
    o = risk.overturn_rates(inp, acc)
    return {
        "schema": SCHEMA,
        "source": "research/settlement-safety (clarke-validator-kit)",
        "dataThrough": "Bradbury (chain 4221) consensus events to block 807,454 (2026-12-03)",
        "network": {"name": "bradbury", "chainId": 4221, "consensusMain": BRADBURY_CONSENSUS_MAIN,
                    "observedAppealWindowSeconds": risk.WINDOW_OBSERVED_S,
                    "windowNote": "Observed from timing; the docs make it a governance parameter. Read lifecycle "
                                  "resolutionAction instead of assuming it. Studio/studionet uses 30 s."},
        "statusCodes": STATUS, "events": EVENTS, "guards": GUARDS,
        "tiers": tiers,
        "noResultVerdicts": {
            "statuses": ["LeaderTimeout", "Undetermined", "ValidatorsTimeout"],
            "rule": "Never act early on a 'no result' verdict (for example refunding a request as failed). Wait for FINALIZED.",
            "evidence": {"decisions": neg["n"], "appeals": len(neg["appeal_times"]), "appealSeconds": neg["appeal_times"],
                         "changed": len(neg["change_times_conservative"]),
                         "changeSeconds": neg["change_times_conservative"]},
        },
        "riskCurveAccepted": curve,
        "overturnGivenAppeal": {"bradburyChanges": o["changes"], "bradburyAppeals": o["appeals"],
                                "bradburyPoint": r6(o["point"]), "bradburyU95": r6(o["u95"]),
                                "retiredDeploymentScriptedPoint": r6(o["d3_point"])},
        "fallbacks": {
            "notFinalizedAfterSeconds": 3 * risk.WINDOW_OBSERVED_S,
            "action": "Hold, alert an operator, and re-read the lifecycle; observed worst accepted-to-finalized was 2,404 s.",
            "statusRegressed": "If the stored status leaves Accepted (9, 10, 2..4) or decisionId changes, treat everything "
                               "acted on under T0/T1 as provisional again.",
        },
        "defaultTier": "T2_IRREVERSIBLE",
    }


# ------------------------------------------------------------------------------------------------
# Reference evaluator
# ------------------------------------------------------------------------------------------------
@dataclass
class TxView:
    """What a relay knows about one GenLayer transaction at time `now` (unix seconds)."""
    status: int
    decision_ts: int | None = None            # block time of the decision the consumer saw
    decision_id: str | None = None
    first_decision_id: str | None = None
    decision_active: bool = True
    appeal_seen: bool = False
    upstream_open_appeal: bool = False
    receipt_success: bool = True
    window_seconds: int | None = None
    flags: set = field(default_factory=set)


def decide(policy: dict, tier_id: str, tx: TxView, now: int, value: float = 0.0, unfinalized_exposure: float = 0.0,
           caps: dict | None = None) -> tuple[bool, str]:
    """Return (act, reason) for one transaction under one tier."""
    tier = next((t for t in policy["tiers"] if t["id"] == tier_id), None)
    if tier is None:
        raise KeyError(tier_id)
    s = policy["statusCodes"]
    if not tx.receipt_success:
        return False, "receipt is not a successful return"
    if tier["waitFor"] == "FINALIZED":
        return (tx.status == s["Finalized"], "finalized" if tx.status == s["Finalized"] else "waiting for Finalized")
    if tx.status != s["Accepted"]:
        return False, "not Accepted (no-result verdicts and appeals in progress wait for Finalized)"
    if tier["waitFor"] == "ACCEPTED":
        return True, "accepted (provisional)"
    # ACCEPTED_PLUS
    caps = caps or {}
    if tx.window_seconds is None or tx.window_seconds < FAST_MIN_WINDOW_S:
        return False, "window unknown or short: fast lane off"
    if not tx.decision_active or (tx.first_decision_id is not None and tx.decision_id != tx.first_decision_id):
        return False, "decision changed or inactive"
    if tx.appeal_seen:
        return False, "appeal on this transaction"
    if tx.upstream_open_appeal:
        return False, "open appeal upstream in the same contract"
    if tx.decision_ts is None:
        return False, "decision time unknown"
    wait = min(tier["minSecondsAfterDecision"], tx.window_seconds)
    if now - tx.decision_ts < wait:
        return False, f"waiting {wait - (now - tx.decision_ts)} s more"
    if "maxValuePerTx" in caps and value > caps["maxValuePerTx"]:
        return False, "value above maxValuePerTx: use T2"
    if "maxUnfinalizedExposure" in caps and unfinalized_exposure + value > caps["maxUnfinalizedExposure"]:
        return False, "unfinalized exposure cap reached"
    return True, f"accepted + {wait} s, guards passed"
