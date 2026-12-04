"""Walk every saved equivalence-benchmark transaction and count the LLM calls it made.

For each consensus round of each of the 408 measured studionet transactions
(../equivalence-benchmark/data/tx/*.json, joined to metrics.jsonl for task/principle/item):

  * the leader's execution (mode 'leader'),
  * the leader's own validation (Studio runs the leader as a validator too: rounds[].leader[1]),
  * each of the 4 other validators,

and, for each seat that actually ran (processing_time_ms > 0; Studio's quorum-cancelled 'idle'
seats and the zero-time 'timeout' seats ran nothing), the LLM calls that seat's code path makes
under the transaction's equivalence principle (see calls_for_seat). The prompt text of every call is
rebuilt exactly (prompts.py). Output text: the leader's own output for leader calls (reconstructed
from the receipt); for a validator re-running the task, the leader's output of that round is used
as a stand-in of the same length (ASSUMED); a judge's JSON verdict is JUDGE_OUT_TOKENS (ASSUMED).

Dollar cost uses the price of the model that seat actually ran (the receipt's model label).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import prompts as P
from . import tokens as T

ROOT = Path(__file__).resolve().parent.parent
EQ_DATA = P.EQ / "data"
JUDGE_OUT_TOKENS = 30   # ASSUMED: {"reason": "<extremely concise reason>", "result": true}


@dataclass
class Call:
    role: str            # leader | self_validation | validator
    kind: str            # task | judge
    prompt: str
    out_text: str | None
    model: str
    tin: int = 0
    tout: int = 0

    def size(self):
        self.tin = T.count(self.prompt)
        self.tout = JUDGE_OUT_TOKENS if self.kind == "judge" else T.count(self.out_text or "")
        return self


@dataclass
class TxCost:
    tx: str
    task: str
    principle: str
    item: str
    outcome: str
    rounds: int
    seats_total: int = 0
    seats_ran: int = 0
    calls: list = field(default_factory=list)


def family(label: str) -> str:
    s = str(label or "")
    s = s.split(":", 1)[1] if s.startswith("policy:") else s
    s = s[4:] if s.startswith("prd-") else s
    return s.split("/", 1)[1] if "/" in s else s


def norm(s: str) -> str:
    s = str(s or "")
    for a, b in (("‘", "'"), ("’", "'"), ("“", '"'), ("”", '"')):
        s = s.replace(a, b)
    return " ".join(s.split()).strip().lower()


def quote_ok(res, text: str) -> bool:
    """eq_bench.quote_ok, verbatim logic: decides whether the custom extract validator re-runs the LLM."""
    if not isinstance(res, dict) or not isinstance(res.get("days"), int) or res["days"] <= 0:
        return False
    q = norm(res.get("quote", ""))
    return len(q) >= 10 and q in norm(text) and str(res["days"]) in q


def _sentence_with(text: str, days: int) -> str:
    for s in re.split(r"(?<=[.])\s+", text):
        if str(days) in s:
            return s
    return ""


def leader_llm_text(task: str, principle: str, value, text: str) -> str:
    """What the leader's LLM most plausibly returned, rebuilt from the value stored in the receipt."""
    if not isinstance(value, (str, int, dict)):
        value = "" if value is None else str(value)
    if principle == "noncomparative":
        if task == "price":
            return f"{int(value) / 100:.2f}" if isinstance(value, int) else str(value)
        if task == "extract" and isinstance(value, dict):
            return f"{value.get('days')} | {value.get('quote', '')}"
        return str(value)
    if task == "classify":
        return json.dumps({"label": value})
    if task == "extract":
        if isinstance(value, dict):
            q = value.get("quote") or _sentence_with(text, value.get("days", -1))  # strict_canonical stores days only
            return json.dumps({"days": value.get("days"), "quote": q})
        return str(value)
    return str(value)


def task_prompt(task: str, text: str) -> str:
    p = P.TASK_PROMPT[task](text)
    return P.with_json_system(p) if P.TASK_IS_JSON[task] else p


def calls_for_seat(role: str, task: str, principle: str, text: str, leader_value, leader_text: str,
                   model: str) -> list[Call]:
    """The LLM calls one seat makes. role 'leader' executes; every other role validates."""
    out: list[Call] = []
    if role == "leader":
        if task == "price":
            if principle == "noncomparative":
                body = P.PRICE_BODY_TEMPLATE % (f"{int(leader_value) / 100:.2f}" if isinstance(leader_value, int) else "52190.32")
                task_s, crit = P.NONCOMP["price"]
                out.append(Call(role, "task", P.fill("eq_non_comparative_leader", task=task_s, criteria=crit, input=body), leader_text, model))
            return out           # strict / canonical / custom / comparative: the leader only reads the web
        if principle == "noncomparative":
            task_s, crit = P.NONCOMP[task]
            out.append(Call(role, "task", P.fill("eq_non_comparative_leader", task=task_s, criteria=crit, input=text), leader_text, model))
        else:
            out.append(Call(role, "task", task_prompt(task, text), leader_text, model))
        return out

    # ---- validating seats ----
    if principle in ("strict", "strict_canonical"):
        if task != "price":
            out.append(Call(role, "task", task_prompt(task, text), leader_text, model))
    elif principle == "custom":
        if task == "extract" and quote_ok(leader_value, text):
            out.append(Call(role, "task", task_prompt(task, text), leader_text, model))
        # price: tolerance in code; summarize: checks in code -> no LLM
    elif principle == "comparative":
        if task == "price":
            mine = leader_value
        else:
            out.append(Call(role, "task", task_prompt(task, text), leader_text, model))
            mine = leader_value
        out.append(Call(role, "judge", P.fill("eq_comparative", leader_answer=format_calldata(leader_value),
                                              validator_answer=format_calldata(mine),
                                              principle=P.COMPARATIVE_PRINCIPLE[task]), None, model))
    elif principle == "noncomparative":
        task_s, crit = P.NONCOMP[task]
        inp = P.PRICE_BODY_TEMPLATE % (leader_text or "0") if task == "price" else text
        out.append(Call(role, "judge", P.fill("eq_non_comparative_validator", task=task_s, input=inp,
                                              criteria=crit, output=leader_text), None, model))
    return out


def format_calldata(v) -> str:
    """Python's format() of a decoded calldata value, as prompt_comparative passes it."""
    return format(v)


def _value(rec: dict):
    r = rec.get("result") or {}
    if r.get("status") == "return":
        return r.get("value")
    return r.get("text", "")


def load_metrics() -> dict:
    out = {}
    for line in (EQ_DATA / "metrics.jsonl").read_text().splitlines():
        if line.strip():
            m = json.loads(line)
            out[m["tx"]] = m
    return out


def measure_all() -> list[TxCost]:
    metrics = load_metrics()
    texts = P.corpus()
    res = []
    for tx, m in sorted(metrics.items()):
        d = json.loads((EQ_DATA / "tx" / f"{tx}.json").read_text())
        text = texts.get(m["item"], "")
        tc = TxCost(tx, m["task"], m["principle"], m["item"], m["outcome"], len(d["rounds"]))
        for rnd in d["rounds"]:
            lead = rnd["leader"][0]
            lv = _value(lead)
            ltext = leader_llm_text(m["task"], m["principle"], lv, text)
            seats = [("leader", lead)] + [("self_validation", x) for x in rnd["leader"][1:]] + \
                    [("validator", x) for x in rnd["validators"]]
            for role, rec in seats:
                tc.seats_total += 1
                ran = role == "leader" or (rec.get("processing_time_ms") or 0) > 0
                if not ran:
                    continue
                tc.seats_ran += 1
                for c in calls_for_seat(role, m["task"], m["principle"], text, lv, ltext, family(rec.get("model"))):
                    tc.calls.append(c)
        res.append(tc)
    return res


def all_texts(txs: list[TxCost]) -> list[str]:
    s = set()
    for t in txs:
        for c in t.calls:
            s.add(c.prompt)
            if c.out_text is not None:
                s.add(c.out_text)
    return sorted(s)


if __name__ == "__main__":   # emit every text to count: python -m verdictcost.measure out.json
    import sys
    txs = measure_all()
    extra = [P.fill("eq_comparative", leader_answer="", validator_answer="", principle=""),
             P.fill("eq_non_comparative_leader", task="", criteria="", input=""),
             P.fill("eq_non_comparative_validator", task="", input="", criteria="", output="")]
    extra += list(P.corpus().values())
    extra += [P.TASK_PROMPT[k](t) for k in P.TASK_PROMPT for t in P.corpus().values()]
    Path(sys.argv[1]).write_text(json.dumps(sorted(set(all_texts(txs) + extra))))
    print(len(txs), "transactions,", sum(len(t.calls) for t in txs), "calls")
