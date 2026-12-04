"""Load a spec, run it on studionet (resumable), collect the finished transactions, report.

Output directory layout:

    run.json        deployment, every sent transaction (case, lane, hash, times)
    tx/<hash>.json  the finished transaction, trimmed to what the report needs
    report.json     every number in the report
    REPORT.md       the readable report
    chart.svg       one bar per input: agreed in round 1 / after a new leader / not accepted
"""
import hashlib
import json
import os
import queue
import threading
import time

from . import analyze, harness, lint, receipts, report
from .live import Lane, Pacer, Reader, decided, finalized, now

SPEC_KEYS = {"name", "contract", "function", "constructor_args", "method", "runs", "cases"}
CASE_KEYS = {"id", "method", "args", "runs"}


class SpecError(ValueError):
    pass


def load_spec(path, overrides=None):
    """Read a spec file; paths inside it are relative to the spec's folder."""
    spec = json.load(open(path))
    unknown = set(spec) - SPEC_KEYS
    if unknown:
        raise SpecError("unknown spec keys: %s" % ", ".join(sorted(unknown)))
    spec.update({k: v for k, v in (overrides or {}).items() if v is not None})
    base = os.path.dirname(os.path.abspath(path))
    if spec.get("contract"):
        spec["contract"] = os.path.join(base, spec["contract"])
    if spec.get("function"):
        file_, _, fn = spec["function"].rpartition(":")
        if not file_ or not fn:
            raise SpecError('"function" must look like "file.py:function_name"')
        spec["function"] = os.path.join(base, file_) + ":" + fn
    return validate_spec(spec)


def validate_spec(spec):
    if bool(spec.get("contract")) == bool(spec.get("function")):
        raise SpecError('give exactly one of "contract" (a contract file) or "function" '
                        '(file.py:function_name)')
    cases = spec.get("cases")
    if not isinstance(cases, list) or not cases:
        raise SpecError('"cases" must be a non-empty list')
    seen = set()
    for i, c in enumerate(cases):
        if not isinstance(c, dict) or not isinstance(c.get("args", []), list):
            raise SpecError("case %d: must be an object with an \"args\" list" % i)
        extra = set(c) - CASE_KEYS
        if extra:
            raise SpecError("case %d: unknown keys: %s" % (i, ", ".join(sorted(extra))))
        c.setdefault("id", "case-%d" % (i + 1))
        if c["id"] in seen:
            raise SpecError("duplicate case id %r" % c["id"])
        seen.add(c["id"])
        if "runs" in c and not (isinstance(c["runs"], int) and 1 <= c["runs"] <= 50):
            raise SpecError("case %r: \"runs\" must be between 1 and 50" % c["id"])
        if spec.get("contract") and not (c.get("method") or spec.get("method")):
            raise SpecError("case %r: no method (set \"method\" in the case or the spec)" % c["id"])
    runs = int(spec.get("runs", 3))
    if not 1 <= runs <= 50:
        raise SpecError('"runs" must be between 1 and 50')
    spec["runs"] = runs
    spec.setdefault("name", os.path.splitext(os.path.basename(
        (spec.get("contract") or spec["function"]).split(":")[0]))[0])
    return spec


def contract_source(spec):
    """(source to deploy, source to lint, focus-by-case function)."""
    if spec.get("contract"):
        src = open(spec["contract"]).read()
        return src, src, lambda c: c.get("method") or spec["method"]
    file_, _, fn = spec["function"].rpartition(":")
    src = open(file_).read()
    return harness.build(src, fn), src, lambda c: fn


def lint_findings(spec, lint_src):
    """Lint findings for what is being tested: the whole contract, or only the named function."""
    fn = spec["function"].rpartition(":")[2] if spec.get("function") else None
    return lint.lint_source(lint_src, function=fn)


def call_for(spec, case):
    """(method, args) actually sent for a case."""
    if spec.get("contract"):
        return case.get("method") or spec["method"], case.get("args", [])
    return harness.PROBE_METHOD, [json.dumps(case.get("args", []))]


def plan(spec, total=None):
    """Jobs interleaved across cases (run 1 of every case, then run 2, ...), so a slow period
    on the network does not land on one case only."""
    most = max(c.get("runs", spec["runs"]) for c in spec["cases"])
    jobs = [{"case": c["id"], "i": i} for i in range(most) for c in spec["cases"]
            if i < c.get("runs", spec["runs"])]
    return jobs[:total] if total else jobs


class Run:
    def __init__(self, spec, out, rpm=60, lanes=2, log=print):
        self.spec, self.out, self.log = spec, out, log
        self.pacer = Pacer(rpm=rpm, log=log)
        self.n_lanes = max(1, lanes)
        self.path = os.path.join(out, "run.json")
        self.lock = threading.Lock()
        os.makedirs(os.path.join(out, "tx"), exist_ok=True)
        self.state = json.load(open(self.path)) if os.path.exists(self.path) else {
            "network": "studionet", "name": spec["name"], "sent": []}

    def save(self):
        with self.lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w") as fh:
                json.dump(self.state, fh, indent=1)
            os.replace(tmp, self.path)

    def deploy(self, lane, src):
        sha = hashlib.sha256(src.encode()).hexdigest()
        if self.state.get("source_sha256") == sha and self.state.get("address"):
            return self.state["address"]
        if self.state.get("source_sha256") not in (None, sha):
            raise SpecError("this output folder holds a run of a different contract source; "
                            "use a new --out folder")
        self.log("deploying %s …" % self.spec["name"])
        h, addr, d = lane.deploy(src, self.spec.get("constructor_args") or [])
        if not addr or (d.get("lifecycle") or {}).get("outcome") != "accepted":
            raise RuntimeError("deployment %s did not succeed (%s)" % (h, d.get("result_name")))
        self.state.update({"source_sha256": sha, "address": addr, "deploy_tx": h,
                           "deployed_at": now()})
        self.save()
        self.log("deployed at %s (tx %s)" % (addr, h))
        return addr

    def send_all(self, limit=None):
        src, _, _ = contract_source(self.spec)
        lanes = [Lane(i, self.pacer, self.log) for i in range(self.n_lanes)]
        for ln in lanes:
            ln.fund()
        address = self.deploy(lanes[0], src)
        done = {(s["case"], s["i"]) for s in self.state["sent"] if s.get("tx")}
        jobs = [j for j in plan(self.spec, limit) if (j["case"], j["i"]) not in done]
        self.log("%d transaction(s) to send over %d lane(s)" % (len(jobs), len(lanes)))
        q = queue.Queue()
        for j in jobs:
            q.put(j)
        cases = {c["id"]: c for c in self.spec["cases"]}

        def work(lane):
            while True:
                try:
                    job = q.get_nowait()
                except queue.Empty:
                    return
                method, args = call_for(self.spec, cases[job["case"]])
                rec = dict(job, lane=lane.idx, sent_at=now())
                try:
                    rec["tx"] = lane.send(address, method, args)
                    d = lane.wait(rec["tx"], decided)
                    rec["decided_at"] = now()
                    rec["result_name"] = d.get("result_name")
                except Exception as e:              # noqa: BLE001 - recorded, run continues
                    rec["error"] = str(e)[:200]
                with self.lock:
                    self.state["sent"].append(rec)
                self.save()
                self.log("[lane %d] %-28s run %d  %s  %s" % (
                    lane.idx, job["case"][:28], job["i"] + 1,
                    rec.get("result_name") or rec.get("error", "")[:60], rec.get("tx", "")[:12]))

        threads = [threading.Thread(target=work, args=(ln,)) for ln in lanes]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

    def collect(self, timeout=900.0):
        """Fetch every sent transaction once it is finalized; keep a trimmed copy."""
        reader = Reader(self.pacer)
        pending = [s["tx"] for s in self.state["sent"] if s.get("tx")
                   and not os.path.exists(os.path.join(self.out, "tx", s["tx"] + ".json"))]
        t0 = time.monotonic()
        while pending:
            left = []
            for h in pending:
                d = reader.get(h)
                if finalized(d):
                    with open(os.path.join(self.out, "tx", h + ".json"), "w") as fh:
                        json.dump(receipts.slim(d), fh, indent=1)
                else:
                    left.append(h)
            pending = left
            if pending:
                if time.monotonic() - t0 > timeout:
                    self.log("%d transaction(s) not finalized yet; run `report` later" % len(pending))
                    break
                time.sleep(15)


def build_report(spec, out):
    """Read run.json + tx/ and write report.json, REPORT.md and chart.svg."""
    state = json.load(open(os.path.join(out, "run.json")))
    _, lint_src, focus = contract_source(spec)
    findings = lint_findings(spec, lint_src)
    sites = lint.principle_sites(lint_src)
    by_case = {c["id"]: [] for c in spec["cases"]}
    for s in state["sent"]:
        p = os.path.join(out, "tx", "%s.json" % s.get("tx"))
        if s.get("tx") and os.path.exists(p) and s["case"] in by_case:
            m = receipts.tx_metrics(json.load(open(p)))
            by_case[s["case"]].append(receipts.unwrap_harness(m) if spec.get("function") else m)
    all_runs = [r for runs in by_case.values() for r in runs]
    one_round = [r["fee"] for r in all_runs if r["rounds"] == 1 and r["fee"]]
    one_round_fee = sum(one_round) / len(one_round) if one_round else None
    cases = []
    for c in spec["cases"]:
        runs = by_case[c["id"]]
        if not runs:
            continue
        fn = focus(c)
        cases.append(analyze.summarise_case(
            c["id"], fn, c.get("args", []), runs,
            findings=[f for f in findings if f.method == fn],
            one_round_fee=one_round_fee,
            principles=[p for _, m, p in sites if m == fn]))
    sent = sorted(s["sent_at"] for s in state["sent"] if s.get("sent_at"))
    meta = {"name": spec["name"], "network": state.get("network"),
            "source_sha256": state.get("source_sha256", ""), "address": state.get("address"),
            "deploy_tx": state.get("deploy_tx"), "runs": spec["runs"],
            "first_sent": sent[0] if sent else None, "last_sent": sent[-1] if sent else None}
    fd = [f.as_dict() for f in findings]
    with open(os.path.join(out, "report.json"), "w") as fh:
        json.dump({"meta": meta, "findings": fd, "cases": cases}, fh, indent=1, default=str)
    with open(os.path.join(out, "REPORT.md"), "w") as fh:
        fh.write(report.markdown(meta, cases, fd))
    with open(os.path.join(out, "chart.svg"), "w") as fh:
        fh.write(report.svg_chart(cases))
    return meta, cases, fd
