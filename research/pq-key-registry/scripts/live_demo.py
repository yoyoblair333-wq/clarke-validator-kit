"""
Live demo of PQKeyRegistry on GenLayer studionet: register, rotate, revoke, lock in, and the attacks.

    /tmp/glv/bin/python scripts/live_demo.py plan       list the steps and the budget (no network)
    /tmp/glv/bin/python scripts/live_demo.py run        send every step once, in order; resumable
    /tmp/glv/bin/python scripts/live_demo.py refetch    re-read every step's transaction (final receipts)
    /tmp/glv/bin/python scripts/live_demo.py status

Rules this file enforces:
  * at most MAX_TX transactions in total (deploy included), counted BEFORE each send;
  * at most PER_MIN HTTP requests a minute, genlayer-py's own requests included, custom User-Agent;
  * a step that has a transaction hash is never sent again, only looked up (resumable);
  * the arguments of a step are written to data/live/run.json BEFORE it is sent;
  * one new role, "pqreg-demo", in ~/.config/glkit/keys.json (written under keys.json.lock); every
    classical and post-quantum key of the demo is derived from it and is TEST-ONLY; no secret is
    ever printed or written to this folder.
"""
import gzip
import json
import os
import random
import sys
import threading
import time
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from pqreg import keys as K  # noqa: E402
from pqreg.bundle import make_bundle, operator_sign  # noqa: E402
from pqreg.payload import ACT_REGISTER, ACT_REVOKE, ACT_ROTATE  # noqa: E402

RUN = os.path.join(ROOT, "data", "live", "run.json")
RAW = os.path.join(ROOT, "data", "live", "transactions.jsonl.gz")
READS = os.path.join(ROOT, "data", "live", "reads.json")
CONTRACT = os.path.join(ROOT, "contracts", "pq_key_registry.py")
RPC = "https://studio.genlayer.com/api"
UA = "clarke-validator-kit-research/1.0 (pq-key-registry)"
CHAIN_ID = 61999
MAX_TX = 60
PER_MIN = 20
DECIDED = ("ACCEPTED", "FINALIZED", "CANCELED", "UNDETERMINED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT")
STATE_DIR = os.path.expanduser("~/.config/glkit/pqreg-state")
FAKE_REGISTRY = "0x" + "dd" * 20


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Bucket:
    def __init__(self, per_min):
        self.per_min, self.times, self.lock = per_min, [], threading.Lock()

    def take(self):
        while True:
            with self.lock:
                t = time.time()
                self.times = [x for x in self.times if t - x < 60]
                if len(self.times) < self.per_min:
                    self.times.append(t)
                    return
                wait = 60 - (t - self.times[0]) + 0.1
            time.sleep(wait)


BUCKET = Bucket(PER_MIN)


def _post(url, **kw):
    import requests
    BUCKET.take()
    h = dict(kw.pop("headers", None) or {})
    h["User-Agent"] = UA
    h.setdefault("Content-Type", "application/json")
    return requests.post(url, headers=h, timeout=kw.pop("timeout", 90), **kw)


def _patch():
    import types
    import requests
    import genlayer_py.provider.provider as p
    if not getattr(p, "_pqreg_patched", False):
        p.requests = types.SimpleNamespace(post=_post, exceptions=requests.exceptions)
        p._pqreg_patched = True


def rpc(method, params, tries=8):
    for i in range(tries):
        try:
            r = _post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
            if r.status_code == 429:
                raise RuntimeError("HTTP 429")
            j = r.json()
            if "error" in j:
                raise RuntimeError(json.dumps(j["error"])[:300])
            return j["result"]
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                raise
            limited = "429" in str(e) or "rate" in str(e).lower()
            time.sleep((30 if limited else 6) * (i + 1) + random.random() * 3)


def retry(fn, tries=6):
    for i in range(tries):
        try:
            return fn()
        except Exception:  # noqa: BLE001
            if i == tries - 1:
                raise
            time.sleep(10 * (i + 1))


# ------------------------------------------------------------------------------- identities

class Demo:
    """All TEST-ONLY identities, derived from the pqreg-demo master. Secrets stay in memory."""

    def __init__(self):
        from eth_account import Account
        self.master = K.demo_master()
        self._priv = {}
        self.addr = {}
        for label in ["admin"] + ["owner%d" % i for i in range(1, 5)] + ["operator%d" % i for i in range(1, 5)]:
            p = K.derive_secp(self.master, "demo/" + label)
            self._priv[label] = p
            self.addr[label] = Account.from_key(p).address
        self.wallet = {i: K.derive_address(self.master, "demo/validator%d" % i) for i in range(1, 5)}
        self._keys = {}

    def priv(self, label):
        return self._priv[label]

    def pq_labels(self):
        return list(self.SPEC)

    SPEC = {
        "v1a": ("LMS-SHA256", (6, 3)), "v1b": ("ML-DSA-44", None), "v1c": ("SLH-DSA-SHA2-128s", None),
        "v1d": ("ML-DSA-44", None),
        "v2a": ("LMS-SHA256", (11, 7)), "v2b": ("SLH-DSA-SHA2-128s", None), "v2x": ("ML-DSA-44", None),
        "v2y": ("ML-DSA-44", None),
        "v3a": ("ML-DSA-44", None), "v3b": ("LMS-SHA256", (6, 3)), "v3c": ("ML-DSA-44", None),
        "v3d": ("ML-DSA-44", None),
        "v4a": ("SLH-DSA-SHA2-128s", None),
    }

    def pq(self, label):
        if label not in self._keys:
            scheme, lt = self.SPEC[label]
            self._keys[label] = K.demo_pq_key(self.master, "demo/" + label, scheme, lms_types=lt or (6, 3),
                                              state_dir=STATE_DIR)
        return self._keys[label]

    def validators_json(self):
        return json.dumps([{"wallet": self.wallet[i], "owner": self.addr["owner%d" % i],
                            "operator": self.addr["operator%d" % i]} for i in range(1, 5)])


# ------------------------------------------------------------------------------- the plan
# (name, kind, validator, expect, description). expect: "ok" or the error code that must appear.
PLAN = [
    ("S00_deploy", "deploy", 0, "ok", "admin deploys the registry with validators V1-V4 enrolled"),
    ("S01_v1_register_lms_m32", "register", 1, "ok", "V1 registers LMS_SHA256_M32_H10/W4 (PoP at leaf 0)"),
    ("S02_v2_register_lms_m24", "register", 2, "ok", "V2 registers LMS_SHA256_M24_H10/W4 (SP 800-208 SHA-256/192)"),
    ("S03_v3_register_mldsa44", "register", 3, "ok", "V3 registers ML-DSA-44"),
    ("S04_v4_register_slh128s", "register", 4, "ok", "V4 registers SLH-DSA-SHA2-128s"),
    ("S05_v1_rotate_lms_to_mldsa", "rotate", 1, "ok", "V1 rotates LMS -> ML-DSA-44; old LMS key co-signs at leaf 1"),
    ("S06_v3_rotate_mldsa_to_lms_no_old", "rotate", 3, "ok", "V3 rotates ML-DSA-44 -> LMS without the old key (open phase)"),
    ("S07_v2_revoke", "revoke", 2, "ok", "V2 revokes its LMS key; old key co-signs at leaf 1"),
    ("A01_replay_exact", "attack", 1, "E_SEQ", "resend V1's S01 registration byte for byte"),
    ("A02_cross_validator_replay", "attack", 4, "E_OPERATOR_SIG", "V1's S05 signatures re-aimed at V4, sent by V4's owner"),
    ("A03_mismatched_key", "attack", 2, "E_POP", "V2 claims key X but the proof of possession is by key Y"),
    ("A04_wrong_operator", "attack", 2, "E_OPERATOR_SIG", "V2 bundle co-signed by V3's operator"),
    ("A05_non_owner_sender", "attack", 2, "E_NOT_OWNER", "V2 bundle sent by V2's operator, not its owner"),
    ("A06_tampered_mldsa", "attack", 2, "E_POP", "ML-DSA-44 proof with one byte flipped"),
    ("A07_tampered_slh", "attack", 2, "E_POP", "SLH-DSA-128s proof with one byte flipped"),
    ("A08_duplicate_key", "attack", 2, "E_DUP_KEY", "V2 registers V4's already-registered SLH-DSA key"),
    ("A09_cross_registry_replay", "attack", 2, "E_OPERATOR_SIG", "V2 bundle signed for a different registry address"),
    ("A10_index_reuse", "attack", 3, "E_INDEX_REUSE", "V3's LMS key signs a rotation at leaf 0, already used by its PoP"),
    ("S08_report_index_reuse", "report", 3, "ok", "anyone files the two leaf-0 signatures; V3's key is marked compromised"),
    ("S09_v3_reregister", "register", 3, "ok", "V3 registers a fresh ML-DSA-44 key after the compromise"),
    ("S10_v2_reregister_slh", "register", 2, "ok", "V2 registers SLH-DSA-SHA2-128s after its revocation"),
    ("A11_non_admin_phase", "attack_phase", 1, "E_ADMIN", "V1's owner tries to lock the registry"),
    ("S11_lock_in", "phase", 0, "ok", "admin moves the registry to phase 1 (locked)"),
    ("A12_locked_rotate_no_old", "attack", 1, "E_LOCKED", "after lock-in, V1 rotates without its current PQ key"),
    ("S12_v1_rotate_locked", "rotate", 1, "ok", "after lock-in, V1 rotates ML-DSA-44 -> SLH-DSA-128s with the old key"),
    ("A13_retired_key_signs", "attack", 1, "E_OLD_SIG", "V1 rotation co-signed by its RETIRED ML-DSA key"),
]


def flip(hexs: str) -> str:
    b = bytearray(bytes.fromhex(hexs))
    b[len(b) // 2] ^= 0x40
    return bytes(b).hex()


class Runner:
    def __init__(self):
        _patch()
        self.d = json.load(open(RUN)) if os.path.exists(RUN) else {
            "schema": "pq-key-registry.live.v1", "network": "studionet", "rpc": RPC, "chain_id": CHAIN_ID,
            "user_agent": UA, "max_tx": MAX_TX, "sent": 0, "contract": None, "steps": {}}
        self.demo = None
        self.clients = {}

    def save(self):
        os.makedirs(os.path.dirname(RUN), exist_ok=True)
        tmp = RUN + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.d, f, indent=1, sort_keys=True)
        os.replace(tmp, RUN)

    def client(self, label):
        if label not in self.clients:
            from genlayer_py import create_account, create_client
            from genlayer_py.chains import studionet
            acct = create_account(self.demo.priv(label))
            c = create_client(chain=studionet, account=acct)
            bal = int(rpc("eth_getBalance", [acct.address, "latest"]), 16)
            if bal < 10 ** 19:
                retry(lambda: c.fund_account(acct.address, 10 ** 21))
            self.clients[label] = c
        return self.clients[label]

    def read(self, fn, args=None):
        c = self.client("admin")
        return retry(lambda: c.read_contract(address=self.d["contract"], function_name=fn, args=args or []))

    def validator(self, i):
        v = dict(self.read("get_validator", [self.demo.wallet[i]]))
        v["wallet"] = self.demo.wallet[i].lower()
        return v

    def floor(self, key):
        return int(self.read("lms_floor", [key.key_id]))

    def bundle(self, i, action, new=None, old=None, **kw):
        return make_bundle(action, CHAIN_ID, self.d["contract"], self.validator(i), self.demo.priv("operator%d" % i),
                           new_key=new, old_key=old, floor_new=self.floor(new) if new else -1,
                           floor_old=self.floor(old) if old else -1, **kw)

    # ---------------------------------------------------------------- per-step argument builders
    def build(self, name):
        dm, P = self.demo, self.demo.pq
        if name == "S00_deploy":
            return {"sender": "admin", "deploy": True, "args": [dm.validators_json()]}
        fixed = {
            "S01_v1_register_lms_m32": (1, ACT_REGISTER, "v1a", None, {}),
            "S02_v2_register_lms_m24": (2, ACT_REGISTER, "v2a", None, {}),
            "S03_v3_register_mldsa44": (3, ACT_REGISTER, "v3a", None, {}),
            "S04_v4_register_slh128s": (4, ACT_REGISTER, "v4a", None, {}),
            "S05_v1_rotate_lms_to_mldsa": (1, ACT_ROTATE, "v1b", "v1a", {}),
            "S06_v3_rotate_mldsa_to_lms_no_old": (3, ACT_ROTATE, "v3b", "v3a", {"old_sign": False}),
            "S07_v2_revoke": (2, ACT_REVOKE, None, "v2a", {}),
            "S09_v3_reregister": (3, ACT_REGISTER, "v3c", None, {}),
            "S10_v2_reregister_slh": (2, ACT_REGISTER, "v2b", None, {}),
            "S12_v1_rotate_locked": (1, ACT_ROTATE, "v1c", "v1b", {}),
        }
        if name in fixed:
            i, act, n, o, kw = fixed[name]
            b = self.bundle(i, act, new=P(n) if n else None, old=P(o) if o else None, **kw)
            return {"sender": "owner%d" % i, "method": "submit", "args": b["args"], "meta": b["meta"],
                    "payload_hex": b["payload_hex"]}
        if name == "A01_replay_exact":
            return {"sender": "owner1", "method": "submit", "args": self.d["steps"]["S01_v1_register_lms_m32"]["args"]}
        if name == "A02_cross_validator_replay":
            args = list(self.d["steps"]["S05_v1_rotate_lms_to_mldsa"]["args"])
            args[1] = dm.wallet[4].lower()
            args[2] = int(self.validator(4)["seq"]) + 1
            return {"sender": "owner4", "method": "submit", "args": args}
        if name == "A03_mismatched_key":
            b = self.bundle(2, ACT_REGISTER, new=P("v2x"), override_pk=P("v2y").pk)
            return {"sender": "owner2", "method": "submit", "args": b["args"], "meta": b["meta"]}
        if name == "A04_wrong_operator":
            b = self.bundle(2, ACT_REGISTER, new=P("v2x"))
            b["args"][7] = operator_sign(dm.priv("operator3"), bytes.fromhex(b["meta"]["payload_sha256"])).hex()
            return {"sender": "owner2", "method": "submit", "args": b["args"], "meta": b["meta"]}
        if name == "A05_non_owner_sender":
            b = self.bundle(2, ACT_REGISTER, new=P("v2x"))
            return {"sender": "operator2", "method": "submit", "args": b["args"], "meta": b["meta"]}
        if name == "A06_tampered_mldsa":
            b = self.bundle(2, ACT_REGISTER, new=P("v2x"))
            b["args"][5] = flip(b["args"][5])
            return {"sender": "owner2", "method": "submit", "args": b["args"], "meta": b["meta"]}
        if name == "A07_tampered_slh":
            b = self.bundle(2, ACT_REGISTER, new=P("v2b"))
            b["args"][5] = flip(b["args"][5])
            return {"sender": "owner2", "method": "submit", "args": b["args"], "meta": b["meta"]}
        if name == "A08_duplicate_key":
            b = self.bundle(2, ACT_REGISTER, new=P("v4a"))
            return {"sender": "owner2", "method": "submit", "args": b["args"], "meta": b["meta"]}
        if name == "A09_cross_registry_replay":
            b = make_bundle(ACT_REGISTER, CHAIN_ID, FAKE_REGISTRY, self.validator(2), dm.priv("operator2"),
                            new_key=P("v2x"))
            return {"sender": "owner2", "method": "submit", "args": b["args"], "meta": b["meta"]}
        if name == "A10_index_reuse":
            b = self.bundle(3, ACT_ROTATE, new=P("v3d"), old=P("v3b"), old_sign=False)
            payload = bytes.fromhex(b["payload_hex"])
            forged = P("v3b").unsafe_sign_at_for_test(0, payload)  # TEST-ONLY bypass of the index guard
            b["args"][6] = forged.hex()
            return {"sender": "owner3", "method": "submit", "args": b["args"], "meta": b["meta"],
                    "payload_hex": b["payload_hex"], "forged_leaf": 0}
        if name == "S08_report_index_reuse":
            a10 = self.d["steps"]["A10_index_reuse"]
            return {"sender": "owner1", "method": "report_index_reuse",
                    "args": [P("v3b").key_id, a10["payload_hex"], a10["args"][6]]}
        if name == "A11_non_admin_phase":
            return {"sender": "owner1", "method": "set_phase", "args": [1]}
        if name == "S11_lock_in":
            return {"sender": "admin", "method": "set_phase", "args": [1]}
        if name == "A12_locked_rotate_no_old":
            b = self.bundle(1, ACT_ROTATE, new=P("v1c"), old=P("v1b"), old_sign=False)
            return {"sender": "owner1", "method": "submit", "args": b["args"], "meta": b["meta"]}
        if name == "A13_retired_key_signs":
            b = self.bundle(1, ACT_ROTATE, new=P("v1d"), old=P("v1b"))   # v1b was retired by S12
            return {"sender": "owner1", "method": "submit", "args": b["args"], "meta": b["meta"]}
        raise KeyError(name)

    # ---------------------------------------------------------------- send / wait
    def wait(self, h, timeout=1800):
        t0 = time.time()
        last = None
        while time.time() - t0 < timeout:
            tx = rpc("eth_getTransactionByHash", [h])
            last = (tx or {}).get("status")
            if last in DECIDED:
                return tx
            time.sleep(12 + random.random() * 3)
        raise TimeoutError("%s still %s" % (h, last))

    def record(self, name, tx):
        os.makedirs(os.path.dirname(RAW), exist_ok=True)
        with gzip.open(RAW, "at") as f:
            f.write(json.dumps({"step": name, "tx": tx}, sort_keys=True, default=str) + "\n")
        s = self.d["steps"][name]
        cd = tx.get("consensus_data") or {}
        lr = cd.get("leader_receipt")
        lr = lr[0] if isinstance(lr, list) and lr else (lr or {})
        s["status"] = tx.get("status")
        s["result_name"] = tx.get("result_name")
        s["execution"] = lr.get("execution_result")
        res = lr.get("result")
        s["leader_result"] = json.dumps(res, default=str)[:800] if res is not None else None
        votes = cd.get("votes")
        s["votes"] = sorted(str(v) for v in votes.values()) if isinstance(votes, dict) else None
        stats = lr.get("execution_stats") or {}
        s["leader_run_ms"] = ((stats.get("manager_run_attempt_success") or {}).get("duration_ms"))
        s["processing_time"] = lr.get("processing_time")
        fa = (tx.get("data") or {}).get("fee_accounting") or {}
        s["fee_spent"] = fa.get("primary_fee_spent")
        s["fees_consumed"] = (tx.get("fees") or {}).get("consumed")
        if name == "S00_deploy":
            addr = (tx.get("data") or {}).get("contract_address") or tx.get("recipient") or tx.get("to_address")
            self.d["contract"] = addr
        self.save()

    def step(self, name, kind, expect):
        s = self.d["steps"].get(name)
        if s and s.get("tx") and s.get("status") in DECIDED:
            return s
        if not (s and s.get("tx")):
            if self.d["sent"] >= MAX_TX:
                raise SystemExit("transaction budget reached")
            s = self.build(name)
            s.update({"expect": expect, "kind": kind, "built_at": now()})
            self.d["steps"][name] = s
            self.d["sent"] += 1
            self.save()                                  # args and the budget count are on disk first
            c = self.client(s["sender"])
            if s.get("deploy"):
                h = c.deploy_contract(code=open(CONTRACT, encoding="utf-8").read(), args=s["args"],
                                      fees=c.estimate_transaction_fees())
            else:
                h = c.write_contract(address=self.d["contract"], function_name=s["method"], args=s["args"],
                                     fees=c.estimate_transaction_fees())
            s["tx"] = h if isinstance(h, str) else h.hex()
            s["sent_at"] = now()
            self.save()
        tx = self.wait(s["tx"])
        self.record(name, tx)
        s = self.d["steps"][name]
        print("%-36s %-10s %-8s %s" % (name, s.get("status"), s.get("execution"),
                                        (s.get("leader_result") or "")[:110]), flush=True)
        return s

    def run(self):
        self.demo = Demo()
        for name, kind, _, expect, _ in PLAN:
            self.step(name, kind, expect)
        self.snapshot_reads()

    def snapshot_reads(self):
        if self.demo is None:
            self.demo = Demo()
        out = {"at": now(), "contract": self.d["contract"], "status": self.read("status"),
               "storage_report": self.read("storage_report"), "capabilities": self.read("capabilities"),
               "validators": {}, "keys": {}}
        for i in range(1, 5):
            out["validators"][self.demo.wallet[i].lower()] = self.read("get_validator", [self.demo.wallet[i]])
        for kid in out["storage_report"]["per_key"]:
            out["keys"][kid] = self.read("get_key", [kid])
            out["keys"][kid]["lms_floor"] = int(self.read("lms_floor", [kid]))
        with open(READS, "w") as f:
            json.dump(out, f, indent=1, sort_keys=True, default=str)
        pub = {"note": "TEST-ONLY demo keys, derived from the pqreg-demo master; public facts only",
               "classical": {lab: {"address": a, "test_only": True} for lab, a in self.demo.addr.items()},
               "wallets": {"V%d" % i: w for i, w in self.demo.wallet.items()},
               "post_quantum": {}}
        for lab in sorted(self.demo.pq_labels()):
            k = self.demo.pq(lab)
            pub["post_quantum"][lab] = {"scheme": k.scheme_name, "key_id": k.key_id, "pk": k.pk.hex(),
                                        "test_only": k.test_only}
        with open(os.path.join(ROOT, "data", "live", "demo_keys_public.json"), "w") as f:
            json.dump(pub, f, indent=1, sort_keys=True)
        print("reads saved:", out["status"])

    def refetch(self):
        for name, *_ in PLAN:
            s = self.d["steps"].get(name)
            if s and s.get("tx"):
                self.record(name, rpc("eth_getTransactionByHash", [s["tx"]]))


def main(argv):
    cmd = argv[0] if argv else "status"
    if cmd == "plan":
        for p in PLAN:
            print("%-36s %-12s V%d expect %-15s %s" % p)
        print(len(PLAN), "transactions (cap %d)" % MAX_TX)
        return
    r = Runner()
    if cmd == "run":
        r.run()
    elif cmd == "reads":
        r.snapshot_reads()
    elif cmd == "refetch":
        r.refetch()
    else:
        print("contract:", r.d.get("contract"), "sent:", r.d["sent"], "of", MAX_TX, "steps:", len(r.d["steps"]))


if __name__ == "__main__":
    main(sys.argv[1:])
