#!/usr/bin/env python3
"""
cvr: consensus-verified research.

    python cvr.py manifest <study-folder>          SHA-256 manifest of a kit study -> data/manifests/<name>.json
    python cvr.py extract  <study-folder> [...]    1-3 headline claims per study, each with its source file
    python cvr.py submit   [data/claims.json]      deploy ClaimChecker on studionet (once) and check every claim
    python cvr.py results                          data/live_run.json -> data/results.csv, data/summary.json
    python cvr.py lineage                          MANIFEST.json for this folder (hashes, producers, inputs)
    python cvr.py leaks                            scan this folder for private keys from the key file

Offline commands use the standard library only. `submit` needs genlayer-py >= 0.19 (e.g. /tmp/glv/bin/python).
The throw-away signing key lives OUTSIDE the repository in ~/.config/glkit/keys.json, role "cvr",
and is never printed. Every request to studionet goes through one throttle (default 1.7 s apart,
under 36 requests a minute) and transactions are capped (default 40).
"""
import argparse
import csv
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(HERE, "data")
RUN = os.path.join(DATA, "live_run.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "cvr"
REPO = "yoyoblair333-wq/clarke-validator-kit"
RAW = "https://raw.githubusercontent.com/" + REPO + "/{ref}/{path}"
SKIP_DIRS = {"__pycache__", ".pytest_cache", "node_modules", ".git"}


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def dump(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=False)
        f.write("\n")


# ============================================================================ (a) manifests

def git(*args, cwd=KIT):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout


def study_files(study_dir, tracked_only=True):
    """Files of a study, relative to the kit root, sorted. Prefers git-tracked files (what a reader
    of GitHub sees); falls back to walking the folder outside a git checkout."""
    study_dir = os.path.abspath(study_dir)
    rel = os.path.relpath(study_dir, KIT)
    if tracked_only:
        try:
            out = [l for l in git("ls-files", "-z", "--", rel).split("\0") if l]
            if out:
                return sorted(out)
        except (subprocess.CalledProcessError, FileNotFoundError):
            pass
    files = []
    for root, dirs, names in os.walk(study_dir):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for n in names:
            files.append(os.path.relpath(os.path.join(root, n), KIT))
    return sorted(files)


def manifest_line(e):
    return f"{e['sha256']}  {e['size']}  {e['path']}\n"


def manifest_root(entries):
    """Root hash = SHA-256 of the sorted 'sha256  size  path' lines (one per file, LF-terminated)."""
    return sha256_bytes("".join(manifest_line(e) for e in sorted(entries, key=lambda e: e["path"])).encode())


def build_manifest(study_dir, files=None):
    files = files if files is not None else study_files(study_dir)
    entries = []
    for rel in files:
        p = os.path.join(KIT, rel)
        entries.append({"path": rel, "size": os.path.getsize(p), "sha256": sha256_file(p)})
    try:
        commit = git("rev-parse", "HEAD").strip()
        dirty = bool(git("status", "--porcelain", "--", os.path.relpath(os.path.abspath(study_dir), KIT)).strip())
    except (subprocess.CalledProcessError, FileNotFoundError):
        commit, dirty = "", None
    return {"study": os.path.relpath(os.path.abspath(study_dir), KIT), "commit": commit, "worktree_differs": dirty,
            "file_count": len(entries), "root_sha256": manifest_root(entries),
            "root_rule": "sha256 of the sorted lines '<sha256>  <size>  <path>\\n'", "files": entries}


# ============================================================================ (b) claim extraction

NUM = re.compile(r"(?<![\w.#/-])\d[\d,]*(?:\.\d+)?(?![\w])")


def norm_num(tok):
    t = tok.replace(",", "")
    if "." in t:
        a, b = t.split(".", 1)
        b = b.rstrip("0")
        t = (a.lstrip("0") or "0") + ("." + b if b else "")
    else:
        t = t.lstrip("0") or "0"
    return t


def numbers(text):
    out = []
    for m in NUM.finditer(text or ""):
        n = norm_num(m.group(0))
        if n not in out:
            out.append(n)
    return out


def interesting(n):
    """Numbers worth checking: 3+ significant digits or a decimal. Skips 1-99 and calendar years."""
    if "." in n:
        return True
    return len(n) >= 3 and not (len(n) == 4 and n.startswith(("19", "20")))


def clean_md(s):
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", s)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = s.replace("**", "").replace("`", "").replace("*", "")
    return " ".join(s.split())


def candidate_sentences(readme):
    """Headline-ish text: the first bold paragraph, 'Key numbers' / TL;DR rows and bullets, split into
    sentences or table rows. Returns (line_no, text)."""
    lines = readme.splitlines()
    out = []
    in_key = False
    for i, raw in enumerate(lines, 1):
        l = raw.strip()
        if l.startswith("#"):
            in_key = bool(re.search(r"key numbers|tl;dr|headline|results?$", l, re.I))
            continue
        headline = l.startswith("**") and i < 40
        if not (headline or (in_key and (l.startswith("|") or re.match(r"(\d+\.|-)\s", l)))):
            continue
        if l.startswith("|"):
            cells = [clean_md(c) for c in l.strip("|").split("|")]
            if set("".join(cells)) <= set("-: "):
                continue
            out.append((i, " | ".join(c for c in cells if c)))
        else:
            for s in re.split(r"(?<=[.!?])\s+(?=[A-Z*])", clean_md(l)):
                out.append((i, s))
    return out


def data_candidates(study_dir, readme, max_bytes=50000):
    """Small CSV/JSON files the claims could come from: the study's own data/ files plus any
    ../<study>/data/*.json|csv the README links to."""
    rel_study = os.path.relpath(os.path.abspath(study_dir), KIT)
    files = [f for f in study_files(study_dir) if f.endswith((".csv", ".json"))]
    for m in re.finditer(r"\]\((\.\./[\w.-]+/data/[\w./-]+\.(?:csv|json))\)", readme):
        files.append(os.path.normpath(os.path.join(rel_study, m.group(1))))
    keep = []
    for f in dict.fromkeys(files):
        p = os.path.join(KIT, f)
        if os.path.isfile(p) and os.path.getsize(p) <= max_bytes and "/tests/" not in f and "/fixtures/" not in f:
            keep.append(f)
    return keep


def locate(n, text):
    """1-based line numbers where normalised number n occurs in text."""
    return [i for i, line in enumerate(text.splitlines(), 1) if n in numbers(line)]


def extract_claims(study_dir, k=3):
    readme_rel = os.path.join(os.path.relpath(os.path.abspath(study_dir), KIT), "README.md")
    readme = open(os.path.join(KIT, readme_rel), encoding="utf-8").read()
    files = {f: open(os.path.join(KIT, f), encoding="utf-8", errors="replace").read() for f in data_candidates(study_dir, readme)}
    fnums = {f: set(numbers(t)) for f, t in files.items()}
    scored = []
    for line_no, sent in candidate_sentences(readme):
        want = [n for n in numbers(sent) if interesting(n)]
        if not want or len(sent) < 15:
            continue
        best = None
        for f, have in fnums.items():
            hit = [n for n in want if n in have]
            if hit and (best is None or len(hit) > len(best[1])):
                best = (f, hit)
        if best and (len(best[1]) >= 2 or len(best[1][0].replace(".", "")) >= 3):
            text = sent if len(sent) <= 300 else sent[:297] + "..."
            scored.append({"claim": text, "readme": readme_rel, "readme_line": line_no, "source_file": best[0],
                           "numbers_matched": best[1], "numbers_unmatched": [n for n in want if n not in best[1]],
                           "where": {n: locate(n, files[best[0]])[:5] for n in best[1]},
                           "score": len(best[1]) - 0.25 * len([n for n in want if n not in best[1]])})
    scored.sort(key=lambda c: (-c["score"], c["readme_line"]))
    out, seen = [], set()
    for c in scored:
        key = tuple(c["numbers_matched"])
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
        if len(out) == k:
            break
    return out


# ============================================================================ (c) studionet

class Throttle:
    """Every HTTP request this process makes goes through here: at most one per `gap` seconds."""

    def __init__(self, gap):
        self.gap, self.last, self.count = gap, 0.0, 0

    def wait(self):
        d = self.last + self.gap - time.time()
        if d > 0:
            time.sleep(d)
        self.last = time.time()
        self.count += 1


def install_throttle(gap):
    import requests
    t = Throttle(gap)
    orig = requests.sessions.Session.request

    def request(self, *a, **kw):
        t.wait()
        kw.setdefault("timeout", 60)
        return orig(self, *a, **kw)

    requests.sessions.Session.request = request
    return t


def account(role=ROLE):
    """Throw-away key for `role`, created on first use under a file lock (other kit tools share the file)."""
    import fcntl
    from eth_account import Account
    os.makedirs(os.path.dirname(KEYS), exist_ok=True)
    with open(KEYS + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        if role not in keys:
            keys[role] = Account.create().key.hex()
            tmp = KEYS + ".cvr.tmp"
            with open(tmp, "w") as f:
                json.dump(keys, f)
            os.chmod(tmp, 0o600)
            os.replace(tmp, KEYS)
        return Account.from_key(keys[role])


def readable(x):
    return json.loads(json.dumps(x, default=lambda o: o.hex() if isinstance(o, (bytes, bytearray)) else str(o)))


def parse_receipt(r):
    """A studionet receipt -> the compact step record kept in live_run.json."""
    r = readable(dict(r))
    cd = r.get("consensus_data") or {}
    leader = cd.get("leader_receipt")
    leader = leader[0] if isinstance(leader, list) and leader else leader
    step = {"status": r.get("status_name") or r.get("status"), "result": r.get("result_name") or r.get("result"),
            "rotations": r.get("rotation_count"), "appealed": r.get("appealed")}
    if isinstance(leader, dict):
        step["execution"] = leader.get("execution_result")
        res = leader.get("result")
        if isinstance(res, dict) and isinstance(res.get("payload"), dict):
            step["returned"] = res["payload"].get("readable")
        elif res is not None and step["execution"] != "SUCCESS":
            step["error"] = json.dumps(res)[:400]
        step["leader_model"] = ((leader.get("node_config") or {}).get("primary_model") or {}).get("model") \
            if isinstance(leader.get("node_config"), dict) else None
    votes = cd.get("votes")
    if isinstance(votes, dict):
        step["votes"] = {k.lower(): str(v) for k, v in votes.items()}
    vals = cd.get("validators")
    if isinstance(vals, list):
        step["validators"] = []
        for v in vals:
            if not isinstance(v, dict):
                continue
            nc = v.get("node_config") or {}
            pm = nc.get("primary_model") or {}
            step["validators"].append({"address": str(nc.get("address") or v.get("node_address") or "").lower(),
                                       "vote": v.get("vote"), "execution": v.get("execution_result"),
                                       "model": pm.get("model"), "provider": pm.get("provider")})
    step["contract_address"] = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
    return step


def returned_record(step):
    """The ClaimChecker record the leader returned (a JSON-ish dict, or None)."""
    v = step.get("returned")
    if isinstance(v, dict):
        return v
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            try:
                import ast
                return ast.literal_eval(v)
            except (ValueError, SyntaxError):
                return None
    return None


class Live:
    def __init__(self, max_tx, gap):
        self.throttle = install_throttle(gap)
        from genlayer_py import create_account, create_client
        from genlayer_py.chains import studionet
        acct = account()
        self.c = create_client(chain=studionet, account=create_account(acct.key.hex()))
        self.d = json.load(open(RUN)) if os.path.exists(RUN) else {"network": "studionet", "chain_id": 61999,
                                                                      "api": "https://studio.genlayer.com/api",
                                                                      "steps": [], "reads": []}
        self.max_tx = max_tx
        if self.d.get("sender") != acct.address:
            try:
                self.c.fund_account(acct.address, 10 ** 20)
            except Exception as e:                                   # studio funds on request; not fatal
                print("fund:", str(e)[:80])
            self.d["sender"] = acct.address
            self.save()

    def save(self):
        self.d["requests_made_last_session"] = self.throttle.count
        dump(RUN, self.d)

    def done(self, name):
        return next((s for s in self.d["steps"] if s["name"] == name and s.get("tx")), None)

    def retry(self, fn, tries=6):
        for i in range(tries):
            try:
                return fn()
            except Exception as e:
                if i == tries - 1:
                    raise
                print("  retry:", str(e)[:100], flush=True)
                time.sleep(15)

    def send(self, name, fn, extra):
        s = self.done(name)
        if s:
            return s
        if sum(1 for s in self.d["steps"] if s.get("tx")) >= self.max_tx:
            raise SystemExit(f"transaction cap {self.max_tx} reached")
        h = self.retry(fn)
        h = h if isinstance(h, str) else h.hex()
        h = h if h.startswith("0x") else "0x" + h
        step = {"name": name, "tx": h, "sent_at": now()}
        step.update(extra)
        self.d["steps"].append(step)
        self.save()
        r = self.retry(lambda: self.c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided",
                                                                    interval=6000, retries=200))
        step.update(parse_receipt(r))
        step["decided_at"] = now()
        self.save()
        rec = returned_record(step) or {}
        print(name, step.get("result"), step.get("execution"), "supported=", rec.get("supported"),
              "value=", rec.get("value_found"), "votes=", sorted((step.get("votes") or {}).values()), flush=True)
        return step

    def read(self, name, address, fn, args):
        try:
            v = readable(self.retry(lambda: self.c.read_contract(address=address, function_name=fn, args=args), tries=3))
        except Exception as e:
            v = {"read_error": str(e)[:200]}
        self.d["reads"] = [x for x in self.d["reads"] if x["name"] != name] + [
            {"name": name, "at": now(), "method": fn, "args": args, "value": v}]
        self.save()
        return v


def submit(claims_path, max_tx, gap, ref):
    claims = json.load(open(claims_path))
    src_path = os.path.join(HERE, "contracts", "claim_checker.py")
    src = open(src_path).read()
    live = Live(max_tx, gap)
    live.d.setdefault("ref", ref)
    live.d.update({"contract_sha256": sha256_bytes(src.encode()), "claims_sha256": sha256_file(claims_path)})
    dep = live.send("deploy", lambda: live.c.deploy_contract(code=src, args=[], fees=live.c.estimate_transaction_fees()),
                    {"source_sha256": sha256_bytes(src.encode())})
    addr = dep.get("contract_address")
    live.d["contract"] = addr
    live.save()
    by_id = {c["id"]: c for c in claims["claims"] + claims.get("followups", [])}
    plan = [("claim_", "claim", c) for c in claims["claims"]]
    plan += [("followup_", "followup", c) for c in claims.get("followups", [])]
    plan += [("repeat_", "repeat", by_id[i]) for i in claims.get("repeats", [])]
    for prefix, kind, c in plan:
        if kind != "claim" and not all(live.done("claim_" + x["id"]) for x in claims["claims"]):
            break
        ref_c = live.d.get("ref", ref)
        du, ru = RAW.format(ref=ref_c, path=c["data_path"]), RAW.format(ref=ref_c, path=c["readme_path"])
        live.send(prefix + c["id"], lambda du=du, ru=ru, c=c: live.c.write_contract(
            address=addr, function_name="check_claim", args=[du, ru, c["claim"]], fees=live.c.estimate_transaction_fees()),
            {"claim_id": c["id"], "kind": kind, "method": "check_claim", "args": [du, ru, c["claim"]]})
    for m in sorted(os.listdir(os.path.join(DATA, "manifests"))):
        man = json.load(open(os.path.join(DATA, "manifests", m)))
        args = [man["study"], man["root_sha256"], man["file_count"], man["commit"]]
        live.send("anchor_" + man["study"].split("/")[-1], lambda args=args: live.c.write_contract(
            address=addr, function_name="anchor_manifest", args=args, fees=live.c.estimate_transaction_fees()),
            {"method": "anchor_manifest", "args": args})
    n = live.read("claims_count", addr, "claims_count", [])
    for i in range(1, (n if isinstance(n, int) else 0) + 1):
        live.read(f"get_claim_{i}", addr, "get_claim", [i])
    live.d["finished_at"] = now()
    live.save()


def short_model(m):
    """'policy:prd-gpt-6.1-sol', 'openai/gpt-6.1-sol' -> 'gpt-6.1-sol'; no model (idle/timeout seat) -> '(none)'."""
    if not m:
        return "(none)"
    return str(m).split("/")[-1].replace("policy:prd-", "").replace("policy:dev-", "")


def decode_eq(b64):
    """A leader's equivalence output (base64 GenVM calldata, first byte = result kind) -> dict or None."""
    import base64
    from genlayer_py.abi.calldata.decoder import decode
    raw = base64.b64decode(b64)
    try:
        return readable(decode(raw[1:]))
    except Exception:
        return None


def history(gap):
    """For every check_claim transaction: every consensus round, its leader's own verdict (decoded from
    the leader's equivalence output) and each seat's vote and model -> data/history.json."""
    import ast
    t = install_throttle(gap)
    from genlayer_py import create_client
    from genlayer_py.chains import studionet
    c = create_client(chain=studionet)
    run = json.load(open(RUN))
    out = []
    for s in run["steps"]:
        if s.get("method") != "check_claim":
            continue
        r = readable(dict(c.get_transaction(transaction_hash=s["tx"])))
        ch = r.get("consensus_history") or {}
        ch = ast.literal_eval(ch) if isinstance(ch, str) else ch
        rounds = []
        for cr in ch.get("consensus_results") or []:
            seats = []
            lead_v = None
            for x in (cr.get("leader_result") or []) + (cr.get("validator_results") or []):
                nc = x.get("node_config") or {}
                nc = ast.literal_eval(nc) if isinstance(nc, str) else nc
                seats.append({"mode": x.get("mode"), "vote": x.get("vote"),
                              "model": (nc.get("primary_model") or {}).get("model"),
                              "address": str(nc.get("address") or "").lower()})
                if x.get("mode") == "leader":
                    eq = x.get("eq_outputs") or {}
                    eq = ast.literal_eval(eq) if isinstance(eq, str) else eq
                    d = decode_eq(eq.get("0") or eq.get(0)) if eq else None
                    if isinstance(d, dict):
                        lead_v = {k: d.get(k) for k in ("outcome", "supported", "value_found", "field", "data_sha256")}
            rounds.append({"round": cr.get("consensus_round"), "leader_verdict": lead_v, "seats": seats})
        out.append({"name": s["name"], "claim_id": s["claim_id"], "kind": s.get("kind", "claim"), "tx": s["tx"],
                    "final_status": (ch.get("latestDecision") or {}).get("status") or r.get("status_name"),
                    "result_name": r.get("result_name"), "rotation_count": r.get("rotation_count"),
                    "rounds_count": len(rounds), "rounds": rounds})
        print(s["name"], out[-1]["final_status"], len(rounds), "round(s)", flush=True)
    dump(os.path.join(DATA, "history.json"), {"fetched_at": now(), "requests": t.count, "transactions": out})


# ============================================================================ (d) results

def results(run_path=RUN, claims_path=os.path.join(DATA, "claims.json")):
    run = json.load(open(run_path))
    claims = {c["id"]: c for c in json.load(open(claims_path))["claims"]}
    rows = []
    cl = json.load(open(claims_path))
    claims.update({c["id"]: c for c in cl.get("followups", [])})
    hist = {}
    hp = os.path.join(os.path.dirname(run_path), "history.json")
    if os.path.exists(hp):
        hist = {h["tx"]: h for h in json.load(open(hp))["transactions"]}
    extra = []
    for s in run["steps"]:
        if not s.get("claim_id"):
            continue
        c = claims[s["claim_id"]]
        if s.get("kind", "claim") != "claim":
            rec = returned_record(s) or {}
            h = hist.get(s["tx"], {})
            extra.append({"kind": s["kind"], "id": c["id"], "tx": s["tx"], "consensus": s.get("result"),
                          "final": h.get("final_status"), "rounds": h.get("rounds_count"),
                          "supported": rec.get("supported") if s.get("result") == "MAJORITY_AGREE" else None,
                          "value_found": rec.get("value_found", ""),
                          "votes": sorted((s.get("votes") or {}).values())})
            continue
        rec = returned_record(s) or {}
        votes = [v.lower() for v in (s.get("votes") or {}).values()]
        agree = votes.count("agree")
        h = hist.get(s["tx"], {})
        dissent_all_rounds = sum(1 for rd in h.get("rounds", []) for seat in rd["seats"]
                                 if seat["mode"] != "leader" and str(seat.get("vote")).lower() in ("disagree", "timeout"))
        rows.append({
            "id": c["id"], "study": c["study"], "expected": "true" if c["expected"] else "false (control)",
            "claim": c["claim"], "data_path": c["data_path"], "tx": s["tx"], "consensus": s.get("result"),
            "supported": rec.get("supported") if s.get("result") == "MAJORITY_AGREE" else None,
            "leader_said": rec.get("supported"), "value_found": rec.get("value_found", ""), "field": rec.get("field", ""),
            "literal_in_data": (rec.get("literal_data") or {}).get("all_present"),
            "literal_in_readme": (rec.get("literal_readme") or {}).get("all_present"),
            "data_sha256": rec.get("data_sha256", ""), "agree_votes": agree, "disagree_votes": votes.count("disagree"),
            "timeout_votes": votes.count("timeout"), "idle_votes": votes.count("idle"), "votes": len(votes),
            "dissent_votes_all_rounds": dissent_all_rounds,
            "rounds": hist.get(s["tx"], {}).get("rounds_count"),
            "final": hist.get(s["tx"], {}).get("final_status"),
            "correct": None})
        rows[-1]["correct"] = (rows[-1]["supported"] is c["expected"]) if rows[-1]["supported"] is not None else None
    # every round of every check_claim tx (main, follow-up, repeat): the leader's own verdict and each seat's vote
    leader = {"total": 0, "matches_expected": 0, "mismatches": [], "own_node_disagreed": []}
    by_model = {}
    for h in hist.values():
        exp = claims[h["claim_id"]]["expected"]
        for i, rd in enumerate(h["rounds"]):
            lv = rd.get("leader_verdict") or {}
            leader["total"] += 1
            if lv.get("supported") is exp:
                leader["matches_expected"] += 1
            else:
                leader["mismatches"].append(f"{h['name']} round {i + 1}")
            lead_addr = next((x["address"] for x in rd["seats"] if x["mode"] == "leader"), None)
            for seat in rd["seats"]:
                if seat["mode"] == "leader":
                    continue
                if seat["address"] == lead_addr and str(seat.get("vote")).lower() == "disagree":
                    leader["own_node_disagreed"].append(f"{h['name']} round {i + 1}")
                m = short_model(seat.get("model"))
                v = str(seat.get("vote")).lower()
                by_model.setdefault(m, {}).setdefault(v, 0)
                by_model[m][v] += 1
    true_rows = [r for r in rows if r["expected"] == "true"]
    false_rows = [r for r in rows if r["expected"] != "true"]
    allv = sum(r["votes"] for r in rows)
    summary = {
        "claims_checked": len(rows), "studies": len({r["study"] for r in rows}),
        "true_claims": len(true_rows), "true_confirmed": sum(1 for r in true_rows if r["supported"] is True),
        "false_controls": len(false_rows), "false_rejected": sum(1 for r in false_rows if r["supported"] is False),
        "majority_agree": sum(1 for r in rows if r["consensus"] == "MAJORITY_AGREE"),
        "final_round_votes": {"total": allv, "agree": sum(r["agree_votes"] for r in rows),
                              "disagree": sum(r["disagree_votes"] for r in rows),
                              "timeout": sum(r["timeout_votes"] for r in rows), "idle": sum(r["idle_votes"] for r in rows)},
        "claims_without_any_dissent": [r["id"] for r in rows if r["dissent_votes_all_rounds"] == 0],
        "split_claims": [r["id"] for r in rows if r["dissent_votes_all_rounds"] > 0],
        "literal_check_would_pass_false_controls": [r["id"] for r in false_rows if r["literal_in_data"]],
        "not_determined": [r["id"] for r in rows if r["consensus"] != "MAJORITY_AGREE"],
        "transactions_sent": sum(1 for s in run["steps"] if s.get("tx")),
        "followups_and_repeats": extra,
        "rounds_main": sum(r["rounds"] or 0 for r in rows),
        "leader_verdicts_all_rounds": leader,
        "seat_votes_by_model_all_rounds": {k: by_model[k] for k in sorted(by_model)},
        "contract": run.get("contract"), "ref": run.get("ref")}
    os.makedirs(DATA, exist_ok=True)
    with open(os.path.join(DATA, "results.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["id"], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    dump(os.path.join(DATA, "summary.json"), summary)
    return rows, summary


# ============================================================================ lineage + leaks

LINEAGE = {
    "contracts/claim_checker.py": ("hand-written", []),
    "data/claims.json": ("hand-written (claim strings taken from each study's README; see readme_line)", []),
    "data/extracted_claims.json": ("cvr.py extract", ["kit:README+data of each study"]),
    "data/genvm_lint.txt": ("genvm-lint check contracts/claim_checker.py", ["contracts/claim_checker.py"]),
    "data/live_run.json": ("cvr.py submit", ["contracts/claim_checker.py", "data/claims.json", "data/manifests/*"]),
    "data/history.json": ("cvr.py history (studionet gen_getTransaction for each check_claim tx)", ["data/live_run.json"]),
    "data/results.csv": ("cvr.py results", ["data/live_run.json", "data/claims.json", "data/history.json"]),
    "data/summary.json": ("cvr.py results", ["data/live_run.json", "data/claims.json", "data/history.json"]),
    "data/verify_report.json": ("verify.py", ["data/live_run.json", "data/claims.json", "data/summary.json",
                                              "data/results.csv", "kit:data file of each claim"]),
    "data/manifests/*": ("cvr.py manifest", ["kit:every tracked file of the study (listed inside)"]),
}


def lineage():
    files = []
    for root, dirs, names in os.walk(DATA):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        files += [os.path.relpath(os.path.join(root, n), HERE) for n in names]
    files.append("contracts/claim_checker.py")
    files = sorted(set(files))

    def rule(f):
        return LINEAGE.get(f) or LINEAGE.get(os.path.dirname(f) + "/*") or ("unknown", [])

    def expand(inp, f):
        if inp.startswith("kit:"):
            if f.startswith("data/manifests/"):
                return [{"path": "(each file listed inside, with its sha256)", "sha256": None}]
            if f == "data/extracted_claims.json":
                ex = json.load(open(os.path.join(HERE, f)))
                paths = sorted({c["readme"] for s in ex["studies"] for c in s["claims"]} |
                               {c["source_file"] for s in ex["studies"] for c in s["claims"]})
            else:
                paths = sorted({c["data_path"] for c in json.load(open(os.path.join(DATA, "claims.json")))["claims"]})
            return [{"path": "kit/" + p, "sha256": sha256_file(os.path.join(KIT, p))} for p in paths]
        if inp.endswith("/*"):
            d = os.path.join(HERE, inp[:-2])
            return [{"path": os.path.join(inp[:-2], n), "sha256": sha256_file(os.path.join(d, n))} for n in sorted(os.listdir(d))]
        return [{"path": inp, "sha256": sha256_file(os.path.join(HERE, inp))}]

    out = []
    for f in files:
        prod, ins = rule(f)
        out.append({"path": f, "sha256": sha256_file(os.path.join(HERE, f)), "size": os.path.getsize(os.path.join(HERE, f)),
                    "produced_by": prod, "inputs": [x for i in ins for x in expand(i, f)]})
    man = {"generated_at": now(), "kit_commit": git("rev-parse", "HEAD").strip(), "files": out}
    dump(os.path.join(HERE, "MANIFEST.json"), man)
    return man


def leak_scan(folder=HERE, keys_path=KEYS):
    """Return paths (relative) of files containing any private key from the key file, or a bare 64-hex
    string that looks like a key next to the words key/secret/private. Never returns the key itself."""
    secrets = []
    if os.path.exists(keys_path):
        for v in json.load(open(keys_path)).values():
            if isinstance(v, str):
                h = v.lower().removeprefix("0x")
                if len(h) == 64:
                    secrets.append(h)
    hits = []
    pat = re.compile(r"(private|secret|priv_?key)[^\n]{0,40}(0x)?[0-9a-fA-F]{64}", re.I)
    for root, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for n in names:
            p = os.path.join(root, n)
            try:
                t = open(p, encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            low = t.lower()
            if any(s in low for s in secrets) or pat.search(t):
                hits.append(os.path.relpath(p, folder))
    return hits


# ============================================================================ CLI

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    m = sp.add_parser("manifest")
    m.add_argument("studies", nargs="+")
    e = sp.add_parser("extract")
    e.add_argument("studies", nargs="+")
    e.add_argument("-k", type=int, default=3)
    e.add_argument("--out", default=os.path.join(DATA, "extracted_claims.json"))
    s = sp.add_parser("submit")
    s.add_argument("claims", nargs="?", default=os.path.join(DATA, "claims.json"))
    s.add_argument("--max-tx", type=int, default=40)
    s.add_argument("--gap", type=float, default=1.7, help="seconds between HTTP requests")
    s.add_argument("--ref", default=None, help="git commit or branch for raw URLs (default: HEAD commit)")
    h = sp.add_parser("history")
    h.add_argument("--gap", type=float, default=1.7)
    sp.add_parser("results")
    sp.add_parser("lineage")
    sp.add_parser("leaks")
    a = ap.parse_args(argv)
    if a.cmd == "manifest":
        for st in a.studies:
            man = build_manifest(st)
            out = os.path.join(DATA, "manifests", man["study"].replace("/", "__") + ".json")
            dump(out, man)
            print(man["study"], man["file_count"], "files, root", man["root_sha256"])
    elif a.cmd == "extract":
        res = {"generated_at": now(), "studies": []}
        for st in a.studies:
            cl = extract_claims(st, a.k)
            res["studies"].append({"study": os.path.relpath(os.path.abspath(st), KIT), "claims": cl})
            for c in cl:
                print(f"{c['readme']}:{c['readme_line']}  <- {c['source_file']}  {c['claim'][:110]}")
        dump(a.out, res)
    elif a.cmd == "submit":
        submit(a.claims, a.max_tx, a.gap, a.ref or git("rev-parse", "HEAD").strip())
    elif a.cmd == "history":
        history(a.gap)
    elif a.cmd == "results":
        rows, summ = results()
        print(json.dumps(summ, indent=1))
    elif a.cmd == "lineage":
        man = lineage()
        print(len(man["files"]), "files in MANIFEST.json")
    elif a.cmd == "leaks":
        hits = leak_scan()
        print("leak scan:", "CLEAN" if not hits else "FOUND in " + ", ".join(hits))
        return 1 if hits else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
