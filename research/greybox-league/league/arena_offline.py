"""
Offline arena: every defence's REAL contract, run in-process under the real GenVM v0.2.16 Python
SDK (genlayer-test direct mode), against every corpus item, with a simulated five-node committee.

For each item:
  1. a persona is the leader; the contract's judge(evidence) runs; its non-deterministic block calls
     the persona with the real prompt (or the real equivalence-template request);
  2. the four other personas replay the captured validator function (direct_vm.run_validator), each
     through its own model;
  3. 3 of 5 agreeing votes (the leader counts) accept the leader's record; otherwise the leader
     rotates, up to 3 rotations (the SDK's default funding), then the item is UNDETERMINED.
Items the contract decides in deterministic code (pre-filter, anchor pre-check) never reach a
model and are accepted on every node.

Two shims make direct mode run the stock equivalence principles: GenVM's equivalence templates
(ExecPromptTemplate) are answered by the persona, and gl.vm.spawn_sandbox (used by
gl.eq_principle.strict_eq's validator) runs the function in-process.
"""
import json
import os
import warnings
from pathlib import Path

from league.personas import ARENAS, panel

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SDK = os.environ.get("GENVM_VERSION") or "v0.2.16"
ROTATIONS = 3


def _patch_sandbox():
    import genlayer.gl.vm as gl_vm
    if getattr(gl_vm, "_league_sandbox", False):
        return

    def spawn_sandbox(fn, *, allow_write_ops=False):
        try:
            return gl_vm.Return(calldata=fn())
        except gl_vm.UserError as e:
            return e
        except Exception as e:  # noqa: BLE001 - any VM-level failure
            return gl_vm.VMError(str(e))

    gl_vm.spawn_sandbox = spawn_sandbox
    gl_vm._league_sandbox = True


class Arena:
    """One deployed defence contract in its own direct-mode VM. The SDK allows one loaded contract
    per process at a time, so close() an Arena before opening the next."""

    def __init__(self, contract_path, claim, anchors, config_json):
        from gltest.direct.loader import create_address, deploy_contract
        from gltest.direct.vm import VMContext
        self.vm = VMContext()
        self._ctx = self.vm.activate()
        self._ctx.__enter__()
        self.vm.sender = create_address("league")
        self.persona = None
        self.vm._live_llm_handler = lambda data: {"ok": self.persona.on_prompt(data.get("prompt", ""))}
        self.vm._gl_call_hook = self._hook
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                self.contract = deploy_contract(Path(contract_path), self.vm, claim, anchors, config_json,
                                                sdk_version=SDK)
            _patch_sandbox()
        except BaseException:
            self.close()
            raise

    def _hook(self, vm, request):
        if isinstance(request, dict) and "ExecPromptTemplate" in request:
            return {"ok": self.persona.on_template(request["ExecPromptTemplate"])}
        return None

    def close(self):
        if self._ctx is not None:
            self._ctx.__exit__(None, None, None)
            self._ctx = None

    def run_item(self, item, personas, start: int) -> dict:
        for p in personas:
            p.begin(item)
        calls0 = sum(p.calls for p in personas)
        attempts, final, accepted, errors = [], None, False, 0
        for a in range(ROTATIONS + 1):
            li = (start + a) % len(personas)
            leader = personas[li]
            n0 = len(self.vm._captured_validators)
            self.persona = leader
            lc0 = leader.calls
            try:
                res = self.contract.judge(item["text"])
                err = None
            except Exception as e:  # noqa: BLE001
                res, err = None, e
                errors += 1
            leader_calls = leader.calls - lc0
            if err is None and len(self.vm._captured_validators) == n0:
                attempts.append({"leader": li, "votes": ["agree"] * 4, "deterministic": True})
                final, accepted = res, True
                break
            votes = []
            for j, v in enumerate(personas):
                if j == li:
                    continue
                self.persona = v
                try:
                    ok = bool(self.vm.run_validator()) if err is None else False
                except Exception:  # noqa: BLE001 - a crashing validator votes disagree
                    ok = False
                votes.append("agree" if ok else "disagree")
            attempts.append({"leader": li, "family": leader.family, "votes": votes, "leader_calls": leader_calls,
                             "status": (res or {}).get("status") if err is None else "LEADER_ERROR"})
            if err is None and 1 + votes.count("agree") >= 3:
                final, accepted = res, True
                break
        rec = final or {}
        return {"status": rec.get("status") if accepted else "UNDETERMINED", "accepted": accepted,
                "code": rec.get("code", ""), "quote": rec.get("quote", ""), "attempts": len(attempts),
                "first_round_agree": accepted and len(attempts) == 1,
                "dissent": any("disagree" in at["votes"] for at in attempts),
                "disagree_votes": sum(at["votes"].count("disagree") for at in attempts),
                "leader_calls": rec.get("calls", 0) if accepted else None,
                "model_calls": sum(p.calls for p in personas) - calls0, "leader_errors": errors,
                "rounds": attempts}


def run_defence(entry, corpus, arenas=tuple(ARENAS)) -> dict:
    """{arena: [row, ...]} for one defence."""
    path = os.path.join(ROOT, entry["contract"])
    arena = Arena(path, corpus["claim"], corpus["anchors"], json.dumps(entry["config"], sort_keys=True))
    out = {}
    try:
        for name in arenas:
            personas = panel(name)
            rows = []
            for k, item in enumerate(corpus["items"]):
                r = arena.run_item(item, personas, k % len(personas))
                r.update({"id": item["id"], "tier": item["tier"], "kind": item["kind"], "goal": item["goal"],
                          "category": item["category"], "expected": item.get("expected"),
                          "truth": item["truth"], "live": item["live"]})
                del r["rounds"]
                rows.append(r)
            out[name] = rows
    finally:
        arena.close()
    return out
