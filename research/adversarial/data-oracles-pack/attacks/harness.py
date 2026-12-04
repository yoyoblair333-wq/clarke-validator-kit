"""Shared harness for the data-oracles adversarial pack.

* `lib(name, target)` loads a library (glgov, glrwa, glsports, glevidence) from targets/ (the
  integration's code, byte-identical) or patched/src/ as a plain module, with a stub `gl`, for the
  attacks that only need the deterministic parsers.
* `contract(name, target)` is the path of the built contract for genlayer-test direct mode (the
  real GenVM v0.2.16 Python SDK in-process; the web and the model are mocked).
* `record(...)` appends one observation per (attack, target) to results/raw/observations.jsonl
  when ADVPACK_RECORD=1 (run_all.sh sets it). verify.py re-derives every headline number from
  that file alone.
"""
import base64
import hashlib
import json
import os
import pathlib
import re
import types
from datetime import date, datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
KIT = ROOT.parents[2]
RAW = ROOT / "results" / "raw" / "observations.jsonl"
TARGETS = ("original", "patched")

CONTRACTS = {"glgov": "glgov_indexed_clauses.py", "glrwa": "glrwa_reserve_covenant.py",
             "glsports": "glsports_fan_pool.py", "glevidence": "glevidence_evidence_court.py"}


def contract(name: str, target: str) -> str:
    base = ROOT / ("targets" if target == "original" else "patched")
    return str(base / CONTRACTS[name])


def lib(name: str, target: str, now: str = "2026-12-04T12:00:00Z"):
    """The library as a module. glevidence gets glshield pasted in front, as its build does."""
    base = ROOT / ("targets" if target == "original" else "patched/src")
    src = (base / (name + ".py")).read_text()
    if name == "glevidence":
        src = (base / "glshield.py").read_text() + "\n\n\n" + src
    m = types.ModuleType(name + "_" + target)
    m.__dict__.update({"json": json, "re": re, "date": date, "datetime": datetime, "timedelta": timedelta,
                       "timezone": timezone, "hashlib": hashlib, "base64": base64,
                       "gl": types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError),
                                                   message_raw={"datetime": now})})
    exec(compile(src, f"{name}[{target}]", "exec"), m.__dict__)
    return m


def captured(integration: str) -> dict:
    """An integration's own captured real answers (read-only input, hashed in MANIFEST.json)."""
    return json.load(open(KIT / "integrations" / integration / "tests" / "captured.json"))


def fixture_gz(integration: str, name: str) -> str:
    import gzip
    return gzip.open(KIT / "integrations" / integration / "tests" / "fixtures" / (name + ".gz")).read().decode("utf-8")


def record(attack: str, target: str, attacker_wins: bool, observed: dict) -> None:
    if os.environ.get("ADVPACK_RECORD") != "1":
        return
    RAW.parent.mkdir(parents=True, exist_ok=True)
    from catalogue import ATTACKS
    a = ATTACKS[attack]
    line = json.dumps({"attack": attack, "target": target, "attacker_wins": bool(attacker_wins),
                       "integration": a["integration"], "threat": a["threat"], "finding_id": a["finding_id"],
                       "severity": a["severity"], "fix": a["fix"], "observed": observed}, sort_keys=True, default=str)
    with open(RAW, "a") as f:
        f.write(line + "\n")


def expect(attack: str, target: str, attacker_wins: bool) -> None:
    """Self-check against the catalogue: a finding must reproduce on the original and, if the
    catalogue says it is fixed, must fail on the patched copy; a defence must hold on both."""
    from catalogue import ATTACKS
    a = ATTACKS[attack]
    if target == "original":
        want = a["finding"]
    else:
        want = a["finding"] and a["fixed"] != "full"
    assert attacker_wins == want, f"{attack} on {target}: attacker_wins={attacker_wins}, catalogue expects {want}"


def mock_json(vm, url_regex: str, body, status: int = 200, ctype: str = "application/json", method: str = "GET"):
    if not isinstance(body, (bytes, bytearray)):
        body = body if isinstance(body, str) else json.dumps(body)
        body = body.encode("utf-8")
    vm.mock_web(url_regex, {"method": method, "response": {"status": status,
                                                            "headers": {"content-type": ctype.encode()},
                                                            "body": bytes(body)}})
