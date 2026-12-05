"""GenLayer transaction status vocabulary. Generated from proposal/status_enum.json by proposal/gen_constants.py. Do not edit."""

from typing import Optional

VERSION = '0.1.0-proposal'

UNINITIALIZED = 0
PENDING = 1
PROPOSING = 2
COMMITTING = 3
REVEALING = 4
ACCEPTED = 5
UNDETERMINED = 6
FINALIZED = 7
CANCELED = 8
APPEAL_REVEALING = 9
APPEAL_COMMITTING = 10
VALIDATORS_TIMEOUT = 11
LEADER_TIMEOUT = 12
LEADER_REVEALING = 13

STATUSES = (
    {"code": 0, "may_change": True, "name": "UNINITIALIZED", "phase": "uninitialized", "protocol": "Uninitialized", "state": "processing"},
    {"code": 1, "may_change": True, "name": "PENDING", "phase": "pending", "protocol": "Pending", "state": "processing"},
    {"code": 2, "may_change": True, "name": "PROPOSING", "phase": "proposing", "protocol": "Proposing", "state": "processing"},
    {"code": 3, "may_change": True, "name": "COMMITTING", "phase": "committing", "protocol": "Committing", "state": "processing"},
    {"code": 4, "may_change": True, "name": "REVEALING", "phase": "revealing", "protocol": "Revealing", "state": "processing"},
    {"code": 5, "may_change": True, "name": "ACCEPTED", "outcome": "accepted", "protocol": "Accepted", "state": "decided"},
    {"code": 6, "may_change": True, "name": "UNDETERMINED", "outcome": "undetermined", "protocol": "Undetermined", "state": "decided"},
    {"code": 7, "may_change": False, "name": "FINALIZED", "protocol": "Finalized", "state": "finalized"},
    {"code": 8, "may_change": False, "name": "CANCELED", "protocol": "Canceled", "state": "canceled"},
    {"code": 9, "may_change": True, "name": "APPEAL_REVEALING", "phase": "appeal-revealing", "protocol": "AppealRevealing", "state": "processing"},
    {"code": 10, "may_change": True, "name": "APPEAL_COMMITTING", "phase": "appeal-committing", "protocol": "AppealCommitting", "state": "processing"},
    {"code": 11, "may_change": True, "name": "VALIDATORS_TIMEOUT", "outcome": "validators-timeout", "protocol": "ValidatorsTimeout", "state": "decided"},
    {"code": 12, "may_change": True, "name": "LEADER_TIMEOUT", "outcome": "leader-timeout", "protocol": "LeaderTimeout", "state": "decided"},
    {"code": 13, "may_change": True, "name": "LEADER_REVEALING", "phase": "leader-revealing", "protocol": "LeaderRevealing", "state": "processing"},
)

BY_CODE = {s['code']: s for s in STATUSES}
ALIASES = {"ACTIVATED": 2}
RETIRED = ["READY_TO_FINALIZE"]
LEGACY_DECODERS = {"genlayer-js-1.2.0": {"0": "UNINITIALIZED", "1": "PENDING", "10": "APPEAL_COMMITTING", "11": "READY_TO_FINALIZE", "12": "VALIDATORS_TIMEOUT", "13": "LEADER_TIMEOUT", "2": "PROPOSING", "3": "COMMITTING", "4": "REVEALING", "5": "ACCEPTED", "6": "UNDETERMINED", "7": "FINALIZED", "8": "CANCELED", "9": "APPEAL_REVEALING"}}
FINALIZED_OUTCOME_FROM_RESULT = {0: None, 1: "accepted", 2: "undetermined", 3: None, 4: "undetermined", 5: "undetermined"}


def _canon(x: str) -> str:
    return ''.join(c for c in str(x).upper() if c.isalnum())


_BY_CANON = {_canon(s['name']): s['code'] for s in STATUSES}


def from_code(code: int) -> dict:
    """Protocol ordinal -> status entry. Raises ValueError for unknown codes (never guesses)."""
    if isinstance(code, bool) or int(code) not in BY_CODE:
        raise ValueError(f'unknown GenLayer transaction status code: {code!r}')
    return BY_CODE[int(code)]


def from_name(name: str) -> dict:
    """Any spelling (LEADER_TIMEOUT, LeaderTimeout) or a producer alias (ACTIVATED) -> status entry."""
    if name in ALIASES:
        return BY_CODE[ALIASES[name]]
    c = _canon(name)
    if c not in _BY_CANON:
        raise ValueError(f'unknown GenLayer transaction status name: {name!r}')
    return BY_CODE[_BY_CANON[c]]


def decode_legacy(decoder: str, code: int) -> str:
    """Decode an ordinal written by an old client with that client's own table (e.g. genlayer-js-1.2.0)."""
    return LEGACY_DECODERS[decoder][str(int(code))]


def finalized_outcome(result: int) -> Optional[str]:
    """Outcome of a FINALIZED transaction from its result code, or None when the code cannot say."""
    return FINALIZED_OUTCOME_FROM_RESULT.get(int(result))
