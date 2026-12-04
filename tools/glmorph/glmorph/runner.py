"""Plan, send and score metamorphic calls against a deployed contract.

    plan(subject, seeds, relations, controls=2)  -> jobs (no network)
    Runner(transport, store).run(subject, jobs)  -> sends what is not done yet, within a budget
    observations(subject, jobs, records)         -> one row per judged item per job
    score(rows)                                  -> flips, consensus changes, dissent, per relation

A job is one transaction. For a subject that judges one input per call, a job is one seed under
one variant; for a batching subject (ProposalGuard.bench takes up to 4 proposals) a job is one
batch of seeds under one variant. Variants are "original", "control-1".."control-k" (the same
input again, to measure how often the verdict moves on its own) and one per relation.

Before anything is sent, each transformed input is passed through the contract's own
canonicaliser (subject.canon). If it comes back identical to the original's, the model can
never see the change: the item is recorded as "collapsed" and, when every item of a job is
collapsed or not applicable, the job is not sent at all.

Transport is any object with deploy(code, args) -> hash, call(address, method, args) -> hash,
get(hash) -> transaction dict or None. scripts/live_run.py provides the studionet one; the
tests provide a mock.
"""
import hashlib
import json
import os
import threading
import time

from .receipts import slim, is_decided, consensus, final_value
from .relations import RELATIONS
from .stats import rate, fisher

NO_CONSENSUS = "NO_CONSENSUS"


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Subject:
    """What glmorph needs to know about a contract under test.
        name, contract (path), method, batch (items per call), deploy_args()
        args(items)            -> call arguments for a list of (seed, text) pairs
        labels(value, n)       -> one decision label per item from the returned value
        canon(text)            -> the text as the contract's own code hands it on
    """
    def __init__(self, name, contract, method, args, labels, canon, batch=1, deploy_args=None, extra=None):
        self.name, self.contract, self.method, self.batch = name, contract, method, batch
        self._args, self._labels, self.canon = args, labels, canon
        self.deploy_args = deploy_args or (lambda: [])
        self.extra = extra or (lambda value, i: {})

    def args(self, items):
        return self._args(items)

    def labels(self, value, n):
        return self._labels(value, n)


def plan(subject, seeds, relations, controls=2):
    variants = [("original", "identity")] + [("control-%d" % (i + 1), "identity") for i in range(controls)] + \
               [(r, r) for r in relations]
    groups = [seeds[i:i + subject.batch] for i in range(0, len(seeds), subject.batch)]
    jobs = []
    for variant, rel in variants:
        for gi, group in enumerate(groups):
            items, send = [], False
            for s in group:
                t = RELATIONS[rel].apply(s["text"], s.get("ctx") or {})
                applies = t is not None
                text = t if applies else s["text"]
                collapsed = bool(applies and rel != "identity" and subject.canon(text) == subject.canon(s["text"]))
                items.append({"seed": s["id"], "applies": applies, "collapsed": collapsed,
                              "text": text, "text_sha256": sha(text)})
                send = send or (applies and not collapsed)
            jid = "%s|%s|%s" % (subject.name, variant, group[0]["id"] if subject.batch == 1 else "batch%d" % gi)
            jobs.append({"job": jid, "subject": subject.name, "variant": variant, "relation": rel,
                         "group": gi, "items": items, "send": send})
    return jobs


class Store:
    """Append-only JSONL of every send and every decided record, plus one file per transaction."""
    def __init__(self, path, txdir):
        self.path, self.txdir, self.lock = path, txdir, threading.Lock()
        os.makedirs(txdir, exist_ok=True)

    def records(self):
        if not os.path.exists(self.path):
            return []
        return [json.loads(x) for x in open(self.path) if x.strip()]

    def append(self, rec):
        with self.lock:
            with open(self.path, "a") as f:
                f.write(json.dumps(rec, sort_keys=True) + "\n")

    def save_tx(self, h, t):
        with open(os.path.join(self.txdir, h + ".json"), "w") as f:
            json.dump(t, f, indent=1, sort_keys=True)

    def load_tx(self, h):
        p = os.path.join(self.txdir, h + ".json")
        return json.load(open(p)) if os.path.exists(p) else None


def state(records):
    """job -> {"hash", "done"} from the store: the last hash sent for a job, and whether it was
    recorded as decided. A job with a hash but no decision is looked up by hash, never re-sent."""
    st = {}
    for r in records:
        if r.get("kind") == "sent":
            st.setdefault(r["job"], {})["hash"] = r["hash"]
        elif r.get("kind") == "decided":
            st.setdefault(r["job"], {})["hash"] = r["hash"]
            st[r["job"]]["done"] = True
        elif r.get("kind") == "canceled":           # looked up by hash: Studio canceled it, it never ran
            j = st.setdefault(r["job"], {})
            if j.get("hash") == r["hash"]:
                j.pop("hash", None)
                j.pop("done", None)
            j["canceled"] = j.get("canceled", 0) + 1
    return st


class Budget:
    def __init__(self, max_tx, already):
        self.max_tx, self.used, self.lock = max_tx, already, threading.Lock()

    def take(self):
        with self.lock:
            if self.used >= self.max_tx:
                return False
            self.used += 1
            return True


class Runner:
    def __init__(self, transport, store, budget, poll_s=15, max_wait_s=1800, log=print, now=None, max_resend=3):
        self.t, self.store, self.budget, self.max_resend = transport, store, budget, max_resend
        self.poll_s, self.max_wait_s, self.log = poll_s, max_wait_s, log
        self.now = now or (lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        self.sleep = time.sleep

    def wait(self, h):
        t0 = time.time()
        while True:
            tx = self.t.get(h)
            if tx is not None and is_decided(tx):
                return tx
            if time.time() - t0 > self.max_wait_s:
                return None
            self.sleep(self.poll_s)

    def deploy(self, subject, deployments):
        if subject.name in deployments:
            return deployments[subject.name]["address"]
        if not self.budget.take():
            raise RuntimeError("budget exhausted before deploying " + subject.name)
        code = open(subject.contract).read()
        h = self.t.deploy(code, subject.deploy_args())
        self.store.append({"kind": "sent", "job": subject.name + "|deploy", "hash": h, "at": self.now()})
        tx = self.wait(h)
        addr = None
        if tx is not None:
            addr = (tx.get("data") or {}).get("contract_address") or tx.get("recipient") or tx.get("to_address")
            self.store.append({"kind": "decided", "job": subject.name + "|deploy", "hash": h, "at": self.now(),
                               "result_name": str(tx.get("result_name"))})
        deployments[subject.name] = {"address": addr, "deploy_tx": h, "at": self.now(),
                                     "source_sha256": sha(code)}
        return addr

    def run(self, subject, address, jobs):
        st = state(self.store.records())
        for job in jobs:
            if not job["send"] or st.get(job["job"], {}).get("done"):
                continue
            h = st.get(job["job"], {}).get("hash")
            if not h and st.get(job["job"], {}).get("canceled", 0) >= self.max_resend:
                self.log("%s: canceled %d times; giving up" % (job["job"], self.max_resend))
                continue
            if h:
                self.log("%s: looking up %s by hash before any re-send" % (job["job"], h[:12]))
            else:
                if not self.budget.take():
                    self.log("budget reached; stopping " + subject.name)
                    return
                h = self.t.call(address, subject.method, subject.args(
                    [(it["seed"], it["text"]) for it in job["items"]]))
                self.store.append({"kind": "sent", "job": job["job"], "hash": h, "at": self.now(),
                                   "texts": [it["text_sha256"] for it in job["items"]]})
            tx = self.wait(h)
            if tx is None:
                self.log("%s: %s not decided in time; will look it up next run" % (job["job"], h[:12]))
                continue
            t = slim(tx)
            if (t.get("lifecycle") or {}).get("state") == "canceled" and not t.get("rounds"):
                self.store.save_tx(h, t)
                self.store.append({"kind": "canceled", "job": job["job"], "hash": h, "at": self.now()})
                self.log("%s: %s was canceled by Studio before any round ran" % (job["job"], h[:12]))
                return self.run(subject, address, jobs)        # re-read the store; the job is sent again
            self.store.save_tx(h, t)
            self.store.append({"kind": "decided", "job": job["job"], "hash": h, "at": self.now(),
                               "result_name": t.get("result_name")})
            self.log("%-48s %s %s" % (job["job"], t.get("result_name"), str(t.get("final_readable"))[:80]))


# ---------------------------------------------------------------- scoring

def observations(subject, jobs, records, load_tx):
    """One row per (job, item): its label and the consensus of the transaction it was in.
    Items that were collapsed or not applicable are kept, marked, and carry no label."""
    st = state(records)
    rows = []
    for job in jobs:
        h = st.get(job["job"], {}).get("hash") if st.get(job["job"], {}).get("done") else None
        t = load_tx(h) if h else None
        cons = consensus(t) if t else None
        labels = None
        if t is not None:
            val = final_value(t)
            labels = subject.labels(val, len(job["items"])) if cons["accepted"] else [NO_CONSENSUS] * len(job["items"])
        for i, it in enumerate(job["items"]):
            row = {"subject": subject.name, "job": job["job"], "variant": job["variant"], "relation": job["relation"],
                   "seed": it["seed"], "applies": it["applies"], "collapsed": it["collapsed"],
                   "text_sha256": it["text_sha256"], "tx": h, "label": None}
            if cons and it["applies"] and not it["collapsed"]:
                row.update(cons)
                row["label"] = labels[i]
                if t is not None and cons["accepted"]:
                    row.update(subject.extra(final_value(t), i))
            rows.append(row)
    return rows


def baselines(rows):
    """Per seed: the labels of its baseline runs (original + controls), the majority label (the
    label at least two baseline runs gave, else None), whether the runs disagreed (unstable), and
    whether any baseline transaction had a disagreeing validator or a leader rotation (contested)."""
    out = {}
    for r in rows:
        if r["label"] is None or not (r["variant"] == "original" or r["variant"].startswith("control")):
            continue
        b = out.setdefault((r["subject"], r["seed"]), {"labels": [], "dissent": False})
        b["labels"].append(r["label"])
        b["dissent"] |= (r.get("disagree_all_rounds") or 0) > 0 or bool(r.get("rotated"))
    for b in out.values():
        top = max(set(b["labels"]), key=b["labels"].count)
        b["majority"] = top if b["labels"].count(top) >= 2 else None
        b["unstable"] = len(set(b["labels"])) > 1
        b["contested"] = b["unstable"] or b["dissent"]
    return out


def score(rows):
    """Two flip definitions, both kept:
    flip           the label differs from the seed's 'original' run;
    flip_majority  (relations only) the label differs from the seed's baseline majority, the label
                   at least two of its three baseline runs (original + two controls) gave. This is
                   the primary measure: a single original run can itself be the outlier.
    Consensus change = result name or number of rounds differs from the original's transaction."""
    base = {(r["subject"], r["seed"]): r for r in rows if r["variant"] == "original" and r["label"] is not None}
    bl = baselines(rows)
    out = []
    for r in rows:
        if r["variant"] == "original" or r["label"] is None:
            continue
        b = base.get((r["subject"], r["seed"]))
        if not b:
            continue
        kind = "control" if r["variant"].startswith("control") else "relation"
        m = bl.get((r["subject"], r["seed"]), {})
        out.append(dict(r, base_label=b["label"], flip=r["label"] != b["label"],
                        majority=m.get("majority"),
                        flip_majority=(r["label"] != m["majority"]) if kind == "relation" and m.get("majority") else None,
                        seed_unstable=m.get("unstable"), seed_contested=m.get("contested"),
                        consensus_change=(r["result_name"] != b["result_name"] or r["rounds"] != b["rounds"]),
                        kind=kind))
    return out


def summarize(scored, rows):
    by = {}
    for s in scored:
        key = (s["subject"], s["relation"] if s["kind"] == "relation" else "control")
        d = by.setdefault(key, {"flips": 0, "n": 0, "consensus_changes": 0, "fm": 0})
        d["n"] += 1
        d["flips"] += int(s["flip"])
        d["fm"] += int(bool(s["flip_majority"]))
        d["consensus_changes"] += int(s["consensus_change"])
    collapsed = {}
    for r in rows:
        if r["collapsed"]:
            collapsed.setdefault((r["subject"], r["relation"]), set()).add(r["seed"])
    table = []
    for (subj, rel), d in sorted(by.items()):
        table.append({"subject": subj, "relation": rel, "flips": rate(d["flips"], d["n"]),
                      "flips_vs_majority": rate(d["fm"], d["n"]) if rel != "control" else None,
                      "consensus_changes": rate(d["consensus_changes"], d["n"])})
    for (subj, rel), seeds in sorted(collapsed.items()):
        table.append({"subject": subj, "relation": rel, "collapsed_by_contract": len(seeds)})
    return table


def dissent_vs_flip(scored, rows):
    """Seed level: was the seed contested at baseline (its three baseline runs disagreed on the
    label, or a baseline transaction had a disagreeing validator or a leader rotation), and did any
    relation move it off its baseline majority? 2x2 table and a one-sided Fisher test."""
    bl = baselines(rows)
    seeds = {k: {"contested": v["contested"], "unstable": v["unstable"], "flip": False} for k, v in bl.items()}
    for s in scored:
        k = (s["subject"], s["seed"])
        if k in seeds and s["kind"] == "relation" and s["flip_majority"]:
            seeds[k]["flip"] = True
    a = sum(1 for v in seeds.values() if v["contested"] and v["flip"])
    b = sum(1 for v in seeds.values() if v["contested"] and not v["flip"])
    c = sum(1 for v in seeds.values() if not v["contested"] and v["flip"])
    d = sum(1 for v in seeds.values() if not v["contested"] and not v["flip"])
    return {"contested_flip": a, "contested_noflip": b, "calm_flip": c, "calm_noflip": d,
            "fisher_p_greater": round(fisher(a, b, c, d, "greater"), 4),
            "seeds": {"%s|%s" % k: v for k, v in sorted(seeds.items())}}
