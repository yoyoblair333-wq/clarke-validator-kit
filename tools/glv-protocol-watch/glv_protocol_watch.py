#!/usr/bin/env python3
"""glv-protocol-watch: hear about a protocol upgrade on Bradbury or Clarke before your next duty.

Run by a systemd timer (every 10 minutes). Each run reads the chain from where the
last run stopped and decodes 15 events from every contract in the deployment books
that can change the rules: Upgraded, AdminChanged, BeaconUpgraded, Initialized,
OwnershipTransferStarted, OwnershipTransferred, RoleGranted, RoleRevoked,
AddressUpdated, ProtocolSealed, ProtocolPauseBound, FacetSet, FacetBatchApplied,
Paused, Unpaused. Any of them is a change: it prints it and sends the kit's phone
alert (ntfy, the topic in /root/.ntfy_topic). Once a day, and on the first run, it
also reads every proxy's ERC-1967 implementation and admin slot, the address book's
seal and manifest commitment and the pause state, and alerts on drift from the book.

The decoder and the rules are the ones of the dashboard's Protocol Change Explorer
(clarke-network-dashboard docs/PROTOCOL_CHANGES.md); the addresses and event
definitions are in watchlist.json, written by make_watchlist.py from genlayer-networks.

Read-only: five read methods (eth_blockNumber, eth_getLogs, eth_getStorageAt, eth_call,
eth_getBlockByNumber), no transaction, no key. It writes one file: its state file.

Python standard library only. Usage: glv_protocol_watch.py [--json] [--state] [--no-alert]
Exit codes: 0 nothing changed, 1 a change or drift was found, 2 bad arguments or
configuration, 3 the chain RPC did not answer (nothing is marked as read).
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

VERSION = "0.1.0"
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_RPC = "https://rpc.testnet-chain.genlayer.com"
ALLOWED_METHODS = {"eth_blockNumber", "eth_getLogs", "eth_getStorageAt", "eth_call", "eth_getBlockByNumber"}
ZERO = "0x" + "0" * 40
NAMES = {"clarke": "Clarke", "bradbury": "Bradbury"}
# Events that change what the contracts do; the rest change who may do it.
HIGH = {"Upgraded", "AdminChanged", "BeaconUpgraded", "AddressUpdated", "FacetSet", "FacetBatchApplied", "Paused", "ProtocolSealed", "ProtocolPauseBound"}
VIEW = {"owner": "0x8da5cb5b", "isSealed": "0x631f9852", "manifestCommitment": "0xeeb9bc2a", "protocolPause": "0x37269db1", "paused": "0x5c975abb", "implementation": "0x5c60da1b"}


# ---------------------------------------------------------------- Keccak-256 (FIPS 202 permutation, pad 0x01)
_RC = [0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000, 0x000000000000808B,
       0x0000000080000001, 0x8000000080008081, 0x8000000000008009, 0x000000000000008A, 0x0000000000000088,
       0x0000000080008009, 0x000000008000000A, 0x000000008000808B, 0x800000000000008B, 0x8000000000008089,
       0x8000000000008003, 0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
       0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008]
_ROT = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61], [28, 55, 25, 21, 56], [27, 20, 39, 8, 14]]
_MASK = (1 << 64) - 1


def _rotl(v, n):
    return ((v << n) | (v >> (64 - n))) & _MASK if n else v


def _permute(a):
    for rc in _RC:
        c = [a[x][0] ^ a[x][1] ^ a[x][2] ^ a[x][3] ^ a[x][4] for x in range(5)]
        d = [c[(x - 1) % 5] ^ _rotl(c[(x + 1) % 5], 1) for x in range(5)]
        a = [[a[x][y] ^ d[x] for y in range(5)] for x in range(5)]
        b = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                b[y][(2 * x + 3 * y) % 5] = _rotl(a[x][y], _ROT[x][y])
        a = [[b[x][y] ^ ((~b[(x + 1) % 5][y]) & b[(x + 2) % 5][y]) for y in range(5)] for x in range(5)]
        a[0][0] ^= rc
    return a


def keccak256(data):
    rate = 136
    msg = bytearray(data) + b"\x01"
    while len(msg) % rate:
        msg += b"\x00"
    msg[-1] |= 0x80
    a = [[0] * 5 for _ in range(5)]
    for off in range(0, len(msg), rate):
        block = msg[off:off + rate]
        for i in range(rate // 8):
            a[i % 5][i // 5] ^= int.from_bytes(block[8 * i:8 * i + 8], "little")
        a = _permute(a)
    return b"".join(a[i % 5][i // 5].to_bytes(8, "little") for i in range(4))


def khex(s):
    return "0x" + keccak256(s.encode()).hex()


def erc1967_slot(label):
    return "0x%064x" % (int(keccak256(label.encode()).hex(), 16) - 1)


SLOTS = {"implementation": erc1967_slot("eip1967.proxy.implementation"), "admin": erc1967_slot("eip1967.proxy.admin")}


def signature(name, inputs):
    return "%s(%s)" % (name, ",".join(i["type"] for i in inputs))


# ---------------------------------------------------------------- watchlist and decoder
class Refused(Exception):
    pass


class RpcError(Exception):
    pass


class Watchlist:
    """Roles, addresses and fragments from watchlist.json; every topic0 recomputed here."""

    def __init__(self, doc):
        self.doc = doc
        self.events = doc["events"]
        self.topic = {n: khex(signature(n, f["inputs"])) for n, f in self.events.items()}
        for n, t in self.topic.items():
            if t != self.events[n]["topic0"]:
                raise ValueError("watchlist topic0 for %s does not match its signature" % n)
        self.name_of = {t: n for n, t in self.topic.items()}
        self.table = {}
        for dep, d in doc["deployments"].items():
            for role, items in (("proxy", d["proxies"]), ("admin", d["admins"]), ("beacon", d["beacons"]), ("plain", d["plain"])):
                for x in items:
                    by = {self.topic[n]: (n, self._inputs(n, x.get("fieldNames"))) for n in x["events"]}
                    if x["address"] in self.table:
                        raise ValueError("address in two roles: " + x["address"])
                    self.table[x["address"]] = {"dep": dep, "role": role, "key": x["key"], "by": by}

    def _inputs(self, name, field_names):
        ins = [dict(i) for i in self.events[name]["inputs"]]
        if field_names and name in field_names:
            for k, n in enumerate(field_names[name]):
                ins[k]["name"] = n
        return ins

    def register_slot_admin(self, dep, address, proxy_key):
        a = address.lower()
        if a == ZERO or a in self.table:
            return False
        n = "OwnershipTransferred"
        self.table[a] = {"dep": dep, "role": "admin-slot", "key": proxy_key + " admin (from slot)", "by": {self.topic[n]: (n, self._inputs(n, None))}}
        return True

    def addresses(self, dep):
        return sorted(a for a, e in self.table.items() if e["dep"] == dep)

    def topics(self):
        return [self.topic[n] for n in self.doc["watched"]]

    def book_name(self, dep, a):
        d = self.doc["deployments"][dep]
        if a == d["deployer"]:
            return "deployer"
        for x in d["proxies"] + d["admins"] + d["beacons"] + d["plain"]:
            if x["address"] == a:
                return x["key"]
        ks = sorted(k for k, v in d["book"].items() if v == a)
        return " = ".join(ks) if ks else None


def _word(typ, w, indexed):
    if typ in ("string", "bytes"):
        if not indexed:
            raise ValueError("dynamic type in data")
        return "0x" + w.lower()
    v = int(w, 16)
    if typ == "address":
        if v >> 160:
            raise ValueError("address word has high bits")
        return "0x" + w[24:].lower()
    if typ == "bytes32":
        return "0x" + w.lower()
    m = re.fullmatch(r"bytes(\d+)", typ)
    if m:
        n = int(m.group(1)) * 2
        if int(w[n:] or "0", 16):
            raise ValueError("%s has a non-zero tail" % typ)
        return "0x" + w[:n].lower()
    m = re.fullmatch(r"uint(\d+)", typ)
    if m:
        if v >> int(m.group(1)):
            raise ValueError("%s overflows" % typ)
        return str(v)
    raise ValueError("type %s not supported" % typ)


def _decode_with(inputs, log):
    idx = [i for i in inputs if i["indexed"]]
    plain = [i for i in inputs if not i["indexed"]]
    if len(log["topics"]) != len(idx) + 1:
        raise ValueError("expected %d topics, got %d" % (len(idx) + 1, len(log["topics"])))
    args = {}
    for k, inp in enumerate(idx):
        t = log["topics"][k + 1]
        if not re.fullmatch(r"0x[0-9a-fA-F]{64}", t or ""):
            raise ValueError("topic %d is not 32 bytes" % (k + 1))
        args[inp["name"]] = _word(inp["type"], t[2:], True)
    raw = (log.get("data") or "0x")[2:]
    if len(raw) % 64 or len(raw) // 64 != len(plain):
        raise ValueError("data does not fit the fields")
    for k, inp in enumerate(plain):
        args[inp["name"]] = _word(inp["type"], raw[64 * k:64 * k + 64], False)
    return args


def decode(wl, log):
    """One eth_getLogs entry -> ("ev", event) | ("unknown", event) | ("skip", reason)."""
    if not log.get("topics"):
        return "skip", "no topics"
    at = (log.get("address") or "").lower()
    t0 = log["topics"][0].lower()
    base = {"at": at, "block": int(log["blockNumber"], 16), "log": int(log.get("logIndex") or "0x0", 16), "tx": (log.get("transactionHash") or "").lower()}
    em = wl.table.get(at)
    if em is None:
        n = wl.name_of.get(t0)
        if n in ("Upgraded", "AdminChanged", "BeaconUpgraded"):
            try:
                return "unknown", dict(base, event=n, args=_decode_with(wl.events[n]["inputs"], log))
            except ValueError as e:
                return "skip", str(e)
        return "skip", "%s from an address in neither book" % n if n else "topic0 is not watched"
    if t0 not in em["by"]:
        n = wl.name_of.get(t0)
        return "skip", ("%s is not declared by %s %s" % (n, em["dep"], em["key"])) if n else "topic0 is not watched"
    name, inputs = em["by"][t0]
    try:
        args = _decode_with(inputs, log)
    except ValueError as e:
        return "skip", "%s: %s" % (name, e)
    return "ev", dict(base, dep=em["dep"], role=em["role"], key=em["key"], event=name, args=args)


def describe(wl, ev):
    """(priority, title, lines) for one decoded event, with book names beside raw values."""
    dep, a, n = ev["dep"], ev["args"], ev["event"]
    d = wl.doc["deployments"][dep]
    who = wl.book_name(dep, ev["at"]) or ev["key"]
    nm = lambda x: ("%s (%s)" % (x, wl.book_name(dep, x))) if wl.book_name(dep, x) else x  # noqa: E731
    lines = []
    if n == "Upgraded":
        if ev["at"] == d["reserve"]["proxy"] and a["implementation"] != d["reserve"]["placeholder"]:
            title = "reserve upgraded from the placeholder (%s)" % who
        else:
            title = "implementation upgraded: %s" % who
        book = [e["implementation"] for p in d["proxies"] if p["address"] == ev["at"] for e in p["entries"]]
        lines.append("new implementation %s" % nm(a["implementation"]))
        if book:
            lines.append("book implementation %s%s" % (book[0], "" if a["implementation"] not in book else " (the new one equals the book)"))
    elif n == "AdminChanged":
        title = "proxy admin changed: %s" % who
        lines.append("%s -> %s" % (nm(a["previousAdmin"]), nm(a["newAdmin"])))
    elif n == "BeaconUpgraded":
        k = list(a)[0]
        title = "beacon changed: %s" % who
        lines.append("%s %s" % (k, nm(a[k])))
    elif n in ("OwnershipTransferStarted", "OwnershipTransferred"):
        handoff = ev["role"] in ("admin", "admin-slot") or ev["at"] in (d["addressManager"], d.get("governancePause"))
        step = "started" if n == "OwnershipTransferStarted" else "moved"
        title = ("%s ownership %s (%s)" % (who, step, "governance handoff step" if handoff and a["previousOwner"] == d["deployer"] else "owner change"))
        new = a["newOwner"]
        lines.append("%s -> %s%s" % (nm(a["previousOwner"]), nm(new), " (Governance)" if new == d["book"].get("Governance") else ""))
    elif n in ("RoleGranted", "RoleRevoked"):
        role = d["roles"].get(a["role"], a["role"])
        title = "%s %s on %s" % ("role granted" if n == "RoleGranted" else "role revoked", role, who)
        lines.append("account %s, by %s" % (nm(a["account"]), nm(a["sender"])))
    elif n == "AddressUpdated":
        key = d["keyHashes"].get(a["key"], "unnamed key " + a["key"])
        title = "address book entry changed: %s" % key
        lines.append("%s -> %s" % (nm(a["oldAddr"]), nm(a["newAddr"])))
    elif n == "FacetSet":
        fns = d["selectors"].get(a["selector"], [])
        title = "staking facet changed for %s" % (" / ".join(fns) if fns else a["selector"])
        lines.append("selector %s now routed to %s" % (a["selector"], nm(a["facet"])))
    elif n == "FacetBatchApplied":
        title = "staking facet batch applied (%s selectors)" % a["count"]
    elif n in ("Paused", "Unpaused"):
        title = "%s %s" % (who, n.lower())
        lines.append("by %s" % nm(a["account"]))
    elif n == "ProtocolSealed":
        title = "address book sealed (version %s)" % a["version"]
        lines.append("commitment %s%s" % (a["commitment"], " (README value)" if a["commitment"] == d["manifestCommitment"] else " (not the README value)"))
    elif n == "ProtocolPauseBound":
        title = "protocol pause contract bound: %s" % nm(a["pause"])
    else:
        title = "%s on %s (version %s)" % (n, who, a.get("version"))
    lines.append("%s %s, block %d, tx %s" % (n, ev["at"], ev["block"], ev["tx"]))
    return ("high" if n in HIGH or title.startswith("reserve") or "handoff" in title else "default"), "GenLayer %s: %s" % (NAMES[dep], title), lines


# ---------------------------------------------------------------- host: network and files
class Host:
    def post(self, url, data, headers=None, timeout=20):
        hdr = {"User-Agent": "glv-protocol-watch/" + VERSION}
        hdr.update(headers or {})
        req = urllib.request.Request(url, data=data, headers=hdr)
        local = re.match(r"https?://(127\.0\.0\.1|localhost)[:/]", url)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({})) if local else urllib.request.build_opener()
        try:
            with opener.open(req, timeout=timeout) as r:
                return r.status, r.read(50_000_000).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, ""
        except Exception as e:  # refused, timeout, DNS, TLS
            return None, type(e).__name__

    def read_topic(self, path):
        """The ntfy topic is a capability: read it for sending, never print it."""
        try:
            with open(path, encoding="utf-8") as fh:
                return fh.read().strip() or None
        except OSError:
            return None


class Rpc:
    def __init__(self, host, url, retries=2, pace=0.25):
        self.h, self.url, self.retries, self.pace, self.calls = host, url, retries, pace, 0

    def call(self, method, *params):
        if method not in ALLOWED_METHODS:
            raise Refused("RPC method not on the read-only allowlist: %s" % method)
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": list(params)}).encode()
        last = "no answer"
        for attempt in range(self.retries + 1):
            if self.calls and self.pace:
                time.sleep(self.pace * (1 + 4 * attempt))
            self.calls += 1
            st, text = self.h.post(self.url, body, {"Content-Type": "application/json"})
            if st != 200:
                last = "HTTP %s" % st if st else "no answer (%s)" % text
                continue
            try:
                doc = json.loads(text)
            except ValueError:
                last = "reply was not JSON"
                continue
            if isinstance(doc, dict) and "result" in doc:
                return doc["result"]
            last = "%s returned an error" % method
        raise RpcError(last)

    def logs(self, a, b, address, topics, chunk):
        out, lo = [], a
        while lo <= b:
            hi = min(b, lo + chunk - 1)
            try:
                got = self.call("eth_getLogs", {"fromBlock": hex(lo), "toBlock": hex(hi), "address": address, "topics": topics})
            except RpcError:
                if chunk <= 250:
                    raise
                chunk //= 2
                continue
            if not isinstance(got, list):
                raise RpcError("eth_getLogs: unexpected answer")
            out.extend(got)
            lo = hi + 1
        return out


def _addr_word(w):
    return "0x" + w[-40:].lower() if isinstance(w, str) and re.fullmatch(r"0x[0-9a-fA-F]{64}", w) else None


# ---------------------------------------------------------------- state check (P1, P2, P4, P5 of the dashboard)
def state_check(wl, rpc, dep):
    """Read the slots and views; return (findings, slot admins {address: proxy key}, reads)."""
    d = wl.doc["deployments"][dep]
    findings, admins, reads = [], {}, 0
    for p in d["proxies"]:
        impl = _addr_word(rpc.call("eth_getStorageAt", p["address"], SLOTS["implementation"], "latest"))
        adm = _addr_word(rpc.call("eth_getStorageAt", p["address"], SLOTS["admin"], "latest"))
        reads += 2
        book_impl = [e["implementation"] for e in p["entries"]]
        if impl and impl not in book_impl:
            findings.append(("high", "GenLayer %s: implementation differs from the book: %s" % (NAMES[dep], p["key"]), ["slot %s, book %s" % (impl, " or ".join(sorted(set(book_impl))))]))
        book_adm = [e["admin"] for e in p["entries"] if e["admin"]]
        if adm and book_adm and adm not in book_adm:
            findings.append(("high", "GenLayer %s: proxy admin differs from the book: %s" % (NAMES[dep], p["key"]), ["slot %s, book %s" % (adm, " or ".join(sorted(set(book_adm))))]))
        if adm and adm != ZERO and not book_adm and not any(a["address"] == adm for a in d["admins"]):
            admins[adm] = p["key"]
    sealed = rpc.call("eth_call", {"to": d["addressManager"], "data": VIEW["isSealed"]}, "latest")
    commitment = rpc.call("eth_call", {"to": d["addressManager"], "data": VIEW["manifestCommitment"]}, "latest")
    reads += 2
    if sealed and int(sealed, 16) != 1:
        findings.append(("high", "GenLayer %s: address book is not sealed" % NAMES[dep], ["isSealed() = false (README says sealed)"]))
    if commitment and commitment.lower() != d["manifestCommitment"]:
        findings.append(("high", "GenLayer %s: manifest commitment differs from the README" % NAMES[dep], ["%s, README %s" % (commitment.lower(), d["manifestCommitment"])]))
    for k in ("governancePause", "feeManager"):
        if not d.get(k):
            continue
        v = rpc.call("eth_call", {"to": d[k], "data": VIEW["paused"]}, "latest")
        reads += 1
        if v and int(v, 16) == 1:
            findings.append(("high", "GenLayer %s: %s is paused" % (NAMES[dep], "GovernancePause" if k == "governancePause" else "FeeManager"), ["paused() = true"]))
    return findings, admins, reads


# ---------------------------------------------------------------- one run
def load_state(path):
    try:
        with open(path, encoding="utf-8") as fh:
            s = json.load(fh)
        return s if isinstance(s, dict) and s.get("version") == 1 else {"version": 1, "deployments": {}}
    except (OSError, ValueError):
        return {"version": 1, "deployments": {}}


def save_state(path, s):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(s, fh, indent=1, sort_keys=True)
    os.replace(tmp, path)


def run(args, host=None, now=None):
    host = host or Host()
    now = time.time() if now is None else now
    with open(args.watchlist, encoding="utf-8") as fh:
        wl = Watchlist(json.load(fh))
    rpc = Rpc(host, args.rpc, pace=args.pace)
    st = load_state(args.state_file)
    rep = {"tool": "glv-protocol-watch", "version": VERSION, "rpc_host": re.sub(r"^https?://([^/]+).*$", r"\1", args.rpc), "deployments": {}, "changes": [], "findings": [], "skipped": {}, "unknown": []}
    try:
        head = int(rpc.call("eth_blockNumber"), 16) - args.confirmations
    except (RpcError, ValueError) as e:
        rep["rpc_error"] = str(e)
        return rep, 3
    rep["head"] = head
    for dep in args.deployments:
        ds = st["deployments"].setdefault(dep, {"last_block": None, "slot_admins": {}, "state_checked_at": None})
        for a, k in ds.get("slot_admins", {}).items():
            wl.register_slot_admin(dep, a, k)
        first = ds["last_block"] is None
        start = args.from_block if args.from_block is not None else (head + 1 if first else ds["last_block"] + 1)
        r = {"first_run": first, "from_block": start, "to_block": head, "events": 0, "state_check": False}
        try:
            due = first or args.state or (ds["state_checked_at"] or 0) < now - args.state_every * 3600
            if due:
                findings, admins, reads = state_check(wl, rpc, dep)
                for a, k in admins.items():
                    wl.register_slot_admin(dep, a, k)
                ds["slot_admins"] = dict(ds.get("slot_admins", {}), **admins)
                r.update(state_check=True, state_reads=reads, slot_admins=len(ds["slot_admins"]))
                rep["findings"] += [{"dep": dep, "priority": p, "title": t, "lines": ls} for p, t, ls in findings]
            if start <= head:
                logs = rpc.logs(start, head, wl.addresses(dep), [wl.topics()], args.chunk)
                for log in logs:
                    kind, x = decode(wl, log)
                    if kind == "ev":
                        if x["dep"] != dep:
                            continue
                        p, t, ls = describe(wl, x)
                        rep["changes"].append({"dep": dep, "priority": p, "title": t, "lines": ls, "event": x})
                        r["events"] += 1
                    elif kind == "unknown":
                        rep["unknown"].append(x)
                    else:
                        rep["skipped"][x] = rep["skipped"].get(x, 0) + 1
        except (RpcError, ValueError) as e:
            rep["rpc_error"] = "%s: %s" % (dep, e)
            rep["deployments"][dep] = r
            return rep, 3  # nothing marked as read for this deployment
        ds["last_block"] = max(head, ds["last_block"] or 0) if args.from_block is None else head
        if r["state_check"]:
            ds["state_checked_at"] = now
        rep["deployments"][dep] = r
        if not args.dry_run:
            save_state(args.state_file, st)
    rep["rpc_calls"] = rpc.calls
    rep["alerts_sent"] = send_alerts(host, args, rep)
    return rep, 1 if rep["changes"] or rep["findings"] else 0


def send_alerts(host, args, rep):
    items = rep["findings"] + rep["changes"]
    if not items or args.no_alert:
        return 0
    topic = os.environ.get("NTFY_TOPIC") or host.read_topic(args.ntfy_topic_file)
    if not topic:
        return 0
    sent = 0
    url = "%s/%s" % (args.ntfy_url.rstrip("/"), topic)
    for it in items[:args.max_alerts]:
        stt, _ = host.post(url, "\n".join(it["lines"]).encode(), {"Title": it["title"], "Priority": it["priority"], "Tags": "warning"})
        sent += stt == 200
    if len(items) > args.max_alerts:
        rest = items[args.max_alerts:]
        stt, _ = host.post(url, "\n".join(x["title"] for x in rest[:30]).encode(), {"Title": "GenLayer: %d more protocol changes" % len(rest), "Priority": "high"})
        sent += stt == 200
    return sent


def render_text(rep):
    lines = ["glv-protocol-watch %s - did anyone change the rules?" % VERSION, ""]
    if rep.get("head") is not None:
        lines.append("Chain head %d (%s)" % (rep["head"], rep["rpc_host"]))
    for dep, r in rep["deployments"].items():
        lines.append("%s: blocks %d to %d, %d watched event%s%s%s" % (
            NAMES[dep], r["from_block"], r["to_block"], r["events"], "" if r["events"] == 1 else "s",
            ", first run (baseline at the head)" if r["first_run"] else "",
            ", state checked (%d reads)" % r.get("state_reads", 0) if r["state_check"] else ""))
    for it in rep["findings"] + rep["changes"]:
        lines.append("  [%s] %s" % (it["priority"], it["title"]))
        lines += ["      " + x for x in it["lines"]]
    if rep["unknown"]:
        lines.append("ERC-1967 events from addresses in neither book: %d (not joined to any book key)" % len(rep["unknown"]))
    if rep["skipped"]:
        lines.append("Skipped logs: " + "; ".join("%d x %s" % (v, k) for k, v in rep["skipped"].items()))
    if rep.get("rpc_error"):
        lines.append("Chain RPC problem: %s (nothing was marked as read)" % rep["rpc_error"])
    if not rep["changes"] and not rep["findings"] and not rep.get("rpc_error"):
        lines.append("No change.")
    if rep.get("alerts_sent"):
        lines.append("Phone alerts sent: %d" % rep["alerts_sent"])
    lines += ["", "Read-only: nothing was sent to the chain and no key was read."]
    return "\n".join(lines)


def parse_args(argv=None):
    p = argparse.ArgumentParser(prog="glv-protocol-watch", description=__doc__.split("\n\n")[0])
    p.add_argument("--json", action="store_true", help="print machine-readable JSON")
    p.add_argument("--rpc", default=os.environ.get("GLV_RPC", DEFAULT_RPC), help="chain RPC URL (default: %s)" % DEFAULT_RPC)
    p.add_argument("--deployments", default="clarke,bradbury", help="comma-separated: clarke, bradbury (default both)")
    p.add_argument("--watchlist", default=os.path.join(HERE, "watchlist.json"), help="default: watchlist.json beside this file")
    p.add_argument("--state-file", default="/var/lib/glv-protocol-watch/state.json", help="default: /var/lib/glv-protocol-watch/state.json")
    p.add_argument("--state", action="store_true", help="read the slots and views now, not only once a day")
    p.add_argument("--state-every", type=float, default=24, help="hours between slot and view reads (default 24)")
    p.add_argument("--from-block", type=int, help="read from this block (backfill); default: where the last run stopped")
    p.add_argument("--confirmations", type=int, default=2, help="stay this many blocks behind the head (default 2)")
    p.add_argument("--chunk", type=int, default=5000, help="blocks per eth_getLogs call (default 5000)")
    p.add_argument("--pace", type=float, default=0.25, help="seconds between RPC calls (default 0.25)")
    p.add_argument("--max-alerts", type=int, default=5, help="phone alerts per run before one summary alert (default 5)")
    p.add_argument("--ntfy-topic-file", default="/root/.ntfy_topic", help="kit's ntfy topic file (default /root/.ntfy_topic)")
    p.add_argument("--ntfy-url", default="https://ntfy.sh", help=argparse.SUPPRESS)
    p.add_argument("--no-alert", action="store_true", help="do not send phone alerts")
    p.add_argument("--dry-run", action="store_true", help="do not write the state file")
    p.add_argument("--version", action="version", version="glv-protocol-watch " + VERSION)
    a = p.parse_args(argv)
    a.deployments = [x.strip() for x in a.deployments.split(",") if x.strip()]
    for d in a.deployments:
        if d not in NAMES:
            p.error("unknown deployment %r (clarke or bradbury)" % d)
    if not re.match(r"https?://", a.rpc):
        p.error("--rpc must be an http(s) URL")
    return a


def main(argv=None, host=None):
    try:
        args = parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if not os.path.exists(args.watchlist):
        print("watchlist not found: %s" % args.watchlist, file=sys.stderr)
        return 2
    rep, code = run(args, host)
    print(json.dumps(rep, indent=1) if args.json else render_text(rep))
    return code


if __name__ == "__main__":
    sys.exit(main())
