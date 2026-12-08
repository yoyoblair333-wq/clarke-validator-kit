#!/usr/bin/env python3
"""glv-migrate: move a GenLayer validator to a new server without ever running two copies.

Run it ON THE NEW SERVER. It reaches the old server over SSH.

  plan      read-only preflight of both servers plus the exact step list.
  run       the move, one confirmed step at a time, resumable:
              1 backup   encrypted snapshot on OLD (glv-backup), pulled to NEW
              2 restore  keys/config/env restored on NEW, node still stopped
              3 freeze   OLD node stopped, disabled and MASKED (cannot restart)
              4 gate     prove nothing signs for the validator (glv-doppelganger,
                         or an operator-nonce watch if it is not installed)
              5 start    NEW node unmasked, enabled, started
              6 verify   NEW running and making progress, OLD still masked
  rollback  stop NEW, unmask and start OLD. Refuses if OLD is not reachable.
  status    show saved progress.

The one rule it enforces: the old node is masked and verified stopped, and the
chain shows no signing in the validator's name, before the new node starts.
Never the other way round.

Secrets never leave encryption in transit: the snapshot is an age archive
made for a one-time key created in /dev/shm on the new server and deleted
after restore. Python 3 standard library; needs ssh, scp, age and glv-backup.
"""
import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import urllib.request

VERSION = "1.0.0"
STATE = "/var/lib/glv-migrate/state.json"
SERVICE = "genlayer-node"
CONFIG = "/opt/genlayer/current/configs/node/config.yaml"
DEFAULT_RPC = "https://rpc.testnet-chain.genlayer.com"
STEPS = ["backup", "restore", "freeze", "gate", "start", "verify"]

# Every command this tool can run, as (program, first-arg) prefixes. Anything
# else is refused before it starts. Tests check hostile commands are refused.
ALLOW = {
    ("systemctl", "is-active"), ("systemctl", "is-enabled"), ("systemctl", "show"),
    ("systemctl", "stop"), ("systemctl", "start"), ("systemctl", "disable"),
    ("systemctl", "enable"), ("systemctl", "mask"), ("systemctl", "unmask"),
    ("readlink", "-f"), ("df", "-Pk"), ("nproc", None), ("free", "-b"),
    ("timedatectl", "show"), ("grep", "-E"), ("test", "-f"), ("mkdir", "-p"),
    ("journalctl", "-u"), ("hostname", None),
    ("glv-backup", "create"), ("glv-backup", "restore"), ("glv-backup", "verify"),
    ("glv-doppelganger", None), ("rm", "-f"), ("age-keygen", "-o"),
}


class Refused(Exception):
    pass


def allowed(argv):
    if not argv:
        return False
    prog = os.path.basename(argv[0])
    first = argv[1] if len(argv) > 1 else None
    if (prog, first) in ALLOW or (prog, None) in ALLOW:
        if prog == "rm" and not all(a.startswith("/dev/shm/glv-migrate") or a.startswith("/var/tmp/glv-migrate") for a in argv[2:]):
            return False
        if prog == "systemctl" and argv[-1] != SERVICE and first not in ("show",):
            return False
        return True
    return False


class Hosts:
    """Runs allow-listed commands locally (NEW) or over ssh (OLD)."""

    def __init__(self, old, ssh_opts=()):
        self.old = old
        self.ssh_opts = list(ssh_opts)

    def run(self, where, argv, check=False, timeout=120):
        if not allowed(argv):
            raise Refused(f"command not on the allowlist: {' '.join(argv)}")
        if where == "old":
            full = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", *self.ssh_opts,
                    self.old, " ".join(shlex.quote(a) for a in argv)]
        else:
            full = argv
        p = subprocess.run(full, capture_output=True, text=True, timeout=timeout)
        if check and p.returncode:
            raise RuntimeError(f"{where}: {' '.join(argv)} failed ({p.returncode}): {p.stderr.strip()[:300]}")
        return p.returncode, p.stdout, p.stderr

    def pull(self, remote_path, local_path):
        if not (remote_path.startswith("/var/tmp/glv-migrate/") and local_path.startswith("/var/tmp/glv-migrate/")):
            raise Refused("scp limited to /var/tmp/glv-migrate/")
        p = subprocess.run(["scp", "-q", "-o", "BatchMode=yes", *self.ssh_opts,
                            f"{self.old}:{remote_path}", local_path], capture_output=True, text=True)
        if p.returncode:
            raise RuntimeError("scp failed: " + p.stderr.strip()[:300])

    def push(self, local_path, remote_path):
        if not (remote_path.startswith("/dev/shm/glv-migrate") or remote_path.startswith("/var/tmp/glv-migrate/")):
            raise Refused("scp limited to /dev/shm/glv-migrate* and /var/tmp/glv-migrate/")
        p = subprocess.run(["scp", "-q", "-o", "BatchMode=yes", *self.ssh_opts,
                            local_path, f"{self.old}:{remote_path}"], capture_output=True, text=True)
        if p.returncode:
            raise RuntimeError("scp failed: " + p.stderr.strip()[:300])


# ------------------------------------------------------------------ facts
def facts(h, where):
    f = {"where": where}
    rc, out, _ = h.run(where, ["hostname"])
    f["reachable"] = rc == 0
    if rc:
        return f
    f["hostname"] = out.strip()
    f["active"] = h.run(where, ["systemctl", "is-active", SERVICE])[1].strip()
    f["enabled"] = h.run(where, ["systemctl", "is-enabled", SERVICE])[1].strip()
    rc, out, _ = h.run(where, ["readlink", "-f", "/opt/genlayer/current"])
    f["release"] = os.path.basename(out.strip()) if rc == 0 else None
    rc, out, _ = h.run(where, ["grep", "-E", "^\\s*(validatorWalletAddress|operatorAddress)\\s*:", CONFIG])
    addrs = {}
    for line in out.splitlines():
        m = re.search(r"(validatorWalletAddress|operatorAddress)\s*:\s*['\"]?(0x[0-9a-fA-F]{40})", line)
        if m:
            addrs[m.group(1)] = m.group(2).lower()
    f["addresses"] = addrs
    rc, out, _ = h.run(where, ["df", "-Pk", "/opt"])
    try:
        f["disk_free_gb"] = round(int(out.splitlines()[1].split()[3]) / 1024 / 1024, 1)
    except Exception:
        f["disk_free_gb"] = None
    rc, out, _ = h.run(where, ["free", "-b"])
    try:
        f["ram_gb"] = round(int(out.splitlines()[1].split()[1]) / 2**30, 1)
    except Exception:
        f["ram_gb"] = None
    rc, out, _ = h.run(where, ["nproc"])
    f["cpus"] = int(out.strip()) if rc == 0 and out.strip().isdigit() else None
    rc, out, _ = h.run(where, ["timedatectl", "show"])
    f["ntp_synced"] = "NTPSynchronized=yes" in out
    f["glv_backup"] = h.run(where, ["test", "-f", "/usr/local/bin/glv-backup"])[0] == 0
    return f


def preflight(old, new):
    """Return list of (level, message). FAIL blocks `run`."""
    r = []

    def add(level, msg):
        r.append((level, msg))

    if not old.get("reachable"):
        add("FAIL", "old server not reachable over ssh (key login, BatchMode)")
        return r
    add("PASS" if old["active"] == "active" else "WARN",
        f"old node is {old['active']} (expected active before a planned move)")
    add("PASS" if new["active"] != "active" else "FAIL",
        f"new node is {new['active']}" + ("" if new["active"] != "active" else ": stop it, two copies must never run"))
    oa, na = old.get("addresses", {}), new.get("addresses", {})
    if not oa.get("operatorAddress"):
        add("FAIL", "old config.yaml has no operatorAddress")
    if na and oa and na != oa:
        add("WARN", "new config.yaml has different addresses; restore will replace it")
    add("PASS" if old.get("release") and old.get("release") == new.get("release") else "FAIL",
        f"node release old={old.get('release')} new={new.get('release')} (install the same release on the new server first)")
    for f in (old, new):
        add("PASS" if f.get("glv_backup") else "FAIL",
            f"{f['where']}: glv-backup {'installed' if f.get('glv_backup') else 'missing'} at /usr/local/bin/glv-backup")
    if new.get("ram_gb") is not None and old.get("ram_gb") is not None:
        add("PASS" if new["ram_gb"] >= min(old["ram_gb"], 15) else "WARN",
            f"RAM old={old['ram_gb']} GB new={new['ram_gb']} GB")
    if new.get("disk_free_gb") is not None:
        add("PASS" if new["disk_free_gb"] >= 40 else "WARN", f"new free disk {new['disk_free_gb']} GB")
    for f in (old, new):
        add("PASS" if f.get("ntp_synced") else "WARN", f"{f['where']}: clock {'synced' if f.get('ntp_synced') else 'NOT synced'} (NTP)")
    return r


# ------------------------------------------------------------------ state
def load_state(path):
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return {"done": [], "log": []}


def save_state(path, st):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f, indent=2)
    os.replace(tmp, path)


def confirm(msg, yes):
    print(f"\n>>> {msg}")
    if yes:
        print("    (--yes given)")
        return True
    return input("    Type YES to continue: ").strip() == "YES"


# ------------------------------------------------------------------ chain
def rpc_nonce(rpc, addr):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getTransactionCount", "params": [addr, "latest"]}).encode()
    req = urllib.request.Request(rpc, body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return int(json.load(r)["result"], 16)


def nonce_watch(rpc, operator, seconds, interval=15, nonce_fn=rpc_nonce, sleep=time.sleep):
    """Fallback gate: the operator's nonce must not move while both nodes are down."""
    n0 = nonce_fn(rpc, operator)
    waited = 0
    while waited < seconds:
        sleep(interval)
        waited += interval
        n = nonce_fn(rpc, operator)
        if n != n0:
            return False, f"operator nonce moved {n0} -> {n} while both nodes were stopped"
    return True, f"operator nonce stayed at {n0} for {seconds}s"


# ------------------------------------------------------------------ steps
def step_backup(h, a, st):
    h.run("new", ["mkdir", "-p", "/var/tmp/glv-migrate"], check=True)
    h.run("old", ["mkdir", "-p", "/var/tmp/glv-migrate"], check=True)
    ident = "/dev/shm/glv-migrate-id.txt"
    h.run("new", ["rm", "-f", ident])
    h.run("new", ["age-keygen", "-o", ident], check=True)
    with open(ident) as f:
        pub = [l for l in f.read().splitlines() if l.startswith("# public key:")][0].split(": ")[1]
    rc, out, err = h.run("old", ["glv-backup", "create", "--out", "/var/tmp/glv-migrate", "-r", pub, "--label", "migrate"], check=True)
    arc = re.search(r"wrote (\S+\.tar\.gz\.age)", out).group(1)
    local = "/var/tmp/glv-migrate/" + os.path.basename(arc)
    h.pull(arc, local)
    h.pull(arc.replace(".tar.gz.age", ".manifest.json"), local.replace(".tar.gz.age", ".manifest.json"))
    h.run("new", ["glv-backup", "verify", local, "-i", ident], check=True)
    st["archive"] = local
    st["identity"] = ident
    return f"snapshot of OLD pulled and verified: {local}"


def step_restore(h, a, st):
    h.run("new", ["glv-backup", "restore", st["archive"], "-i", st["identity"], "--force"], check=True)
    h.run("new", ["rm", "-f", st["identity"]])
    rc, out, _ = h.run("new", ["systemctl", "is-active", SERVICE])
    if out.strip() == "active":
        raise RuntimeError("new node became active during restore; stop it")
    return "restored on NEW; one-time key deleted; NEW node still stopped"


def step_freeze(h, a, st):
    for verb in ("stop", "disable", "mask"):
        h.run("old", ["systemctl", verb, SERVICE], check=verb == "stop")
    time.sleep(a.settle)
    act = h.run("old", ["systemctl", "is-active", SERVICE])[1].strip()
    en = h.run("old", ["systemctl", "is-enabled", SERVICE])[1].strip()
    if act == "active" or en != "masked":
        raise RuntimeError(f"OLD not frozen (is-active={act}, is-enabled={en})")
    st["frozen_at"] = time.time()
    return f"OLD stopped and masked (is-active={act}, is-enabled={en})"


def step_gate(h, a, st, nonce_fn=rpc_nonce, sleep=time.sleep):
    if shutil.which("glv-doppelganger") and not a.nonce_gate:
        rc, out, err = h.run("new", ["glv-doppelganger"], timeout=1800)
        print(out)
        if rc != 0:
            raise RuntimeError(f"glv-doppelganger did not answer START (exit {rc}); NEW stays stopped")
        return "glv-doppelganger answered START"
    op = st.get("operator")
    ok, msg = nonce_watch(a.rpc, op, a.window, nonce_fn=nonce_fn, sleep=sleep)
    if not ok:
        raise RuntimeError(msg + "; something else is signing. NEW stays stopped")
    return msg


def step_start(h, a, st):
    for verb in ("unmask", "enable", "start"):
        h.run("new", ["systemctl", verb, SERVICE], check=True)
    return "NEW unmasked, enabled and started"


def step_verify(h, a, st):
    time.sleep(a.settle)
    act = h.run("new", ["systemctl", "is-active", SERVICE])[1].strip()
    rest = h.run("new", ["systemctl", "show", "-p", "NRestarts", "--value", SERVICE])[1].strip()
    old_en = h.run("old", ["systemctl", "is-enabled", SERVICE])[1].strip()
    if act != "active":
        raise RuntimeError(f"NEW node is {act}; consider `glv-migrate rollback`")
    if old_en not in ("masked", ""):
        raise RuntimeError(f"OLD is {old_en}, expected masked")
    return f"NEW active (restarts {rest or 0}); OLD {old_en or 'unreachable'}"


STEP_FN = {"backup": step_backup, "restore": step_restore, "freeze": step_freeze,
           "gate": step_gate, "start": step_start, "verify": step_verify}
STEP_TEXT = {
    "backup": "make an encrypted snapshot on OLD and pull it here",
    "restore": "restore keys/config/env on NEW (node stays stopped)",
    "freeze": "STOP, DISABLE and MASK genlayer-node on OLD",
    "gate": "watch the chain: nothing may sign for the validator",
    "start": "UNMASK, ENABLE and START genlayer-node on NEW",
    "verify": "check NEW is running and OLD is still masked",
}


# ------------------------------------------------------------------ commands
def cmd_plan(a, h):
    old, new = facts(h, "old"), facts(h, "new")
    rep = preflight(old, new)
    print(f"glv-migrate {VERSION} plan: {a.old} -> this server ({new.get('hostname')})")
    for k in ("release", "active", "enabled", "cpus", "ram_gb", "disk_free_gb"):
        print(f"  {k:<13} old={old.get(k)!s:<22} new={new.get(k)!s}")
    if old.get("addresses"):
        print(f"  validator     {old['addresses'].get('validatorWalletAddress')}")
        print(f"  operator      {old['addresses'].get('operatorAddress')}")
    for lvl, msg in rep:
        print(f"[{lvl}] {msg}")
    print("\nSteps `run` will take, each confirmed:")
    for i, s in enumerate(STEPS, 1):
        print(f"  {i}. {s:<8} {STEP_TEXT[s]}")
    print("Nothing was changed.")
    return 1 if any(l == "FAIL" for l, _ in rep) else 0


def cmd_run(a, h, **kw):
    st = load_state(a.state)
    if not st["done"]:
        old, new = facts(h, "old"), facts(h, "new")
        rep = preflight(old, new)
        fails = [m for l, m in rep if l == "FAIL"]
        if fails:
            for m in fails:
                print(f"[FAIL] {m}")
            return 2
        st["operator"] = old["addresses"].get("operatorAddress")
        st["validator"] = old["addresses"].get("validatorWalletAddress")
        st["old"] = a.old
        save_state(a.state, st)
    for s in STEPS:
        if s in st["done"]:
            continue
        if not confirm(f"Step {STEPS.index(s) + 1}/{len(STEPS)}: {STEP_TEXT[s]}", a.yes):
            print("stopped; progress saved. Re-run `glv-migrate run` to continue.")
            return 1
        try:
            fn = STEP_FN[s]
            msg = fn(h, a, st, **kw) if s == "gate" else fn(h, a, st)
        except (RuntimeError, Refused) as e:
            st["log"].append({"step": s, "error": str(e), "t": time.time()})
            save_state(a.state, st)
            print(f"[FAIL] {s}: {e}")
            if s in ("gate", "start", "verify"):
                print("NEW is not running for the validator. OLD is masked. "
                      "Fix the cause, or `glv-migrate rollback` to bring OLD back.")
            return 1
        st["done"].append(s)
        st["log"].append({"step": s, "ok": msg, "t": time.time()})
        save_state(a.state, st)
        print(f"[DONE] {s}: {msg}")
    print("\nMigration complete. Keep OLD masked until you decommission it; never unmask it while NEW runs.")
    return 0


def cmd_rollback(a, h):
    st = load_state(a.state)
    rc, _, _ = h.run("old", ["hostname"])
    if rc:
        print("[FAIL] OLD is not reachable; cannot roll back safely")
        return 1
    if not confirm("Rollback: STOP and DISABLE NEW, then UNMASK, ENABLE and START OLD", a.yes):
        return 1
    h.run("new", ["systemctl", "stop", SERVICE], check=True)
    h.run("new", ["systemctl", "disable", SERVICE])
    act = h.run("new", ["systemctl", "is-active", SERVICE])[1].strip()
    if act == "active":
        print("[FAIL] NEW still active; refusing to start OLD")
        return 1
    for verb in ("unmask", "enable", "start"):
        h.run("old", ["systemctl", verb, SERVICE], check=True)
    st["done"] = []
    st["log"].append({"step": "rollback", "ok": "OLD restored", "t": time.time()})
    save_state(a.state, st)
    print("[DONE] NEW stopped; OLD unmasked and started")
    return 0


def cmd_status(a, h):
    st = load_state(a.state)
    print(json.dumps(st, indent=2))
    return 0


def main(argv=None, hosts=None, **kw):
    ap = argparse.ArgumentParser(prog="glv-migrate", description=__doc__.split("\n")[0])
    ap.add_argument("--version", action="version", version=VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "run", "rollback", "status"):
        p = sub.add_parser(name)
        p.add_argument("--old", required=name != "status", help="ssh target of the old server, e.g. root@1.2.3.4")
        p.add_argument("--ssh-opt", action="append", default=[], help="extra ssh option, e.g. -i /root/.ssh/old_key")
        p.add_argument("--state", default=STATE)
        p.add_argument("--yes", action="store_true", help="do not ask before each step")
        p.add_argument("--rpc", default=DEFAULT_RPC)
        p.add_argument("--window", type=int, default=600, help="nonce-gate seconds (fallback gate)")
        p.add_argument("--nonce-gate", action="store_true", help="use the nonce watch even if glv-doppelganger is installed")
        p.add_argument("--settle", type=float, default=5.0)
    a = ap.parse_args(argv)
    ssh_opts = []
    for o in a.ssh_opt:
        ssh_opts += shlex.split(o)
    h = hosts or Hosts(a.old, ssh_opts)
    fn = {"plan": cmd_plan, "run": cmd_run, "rollback": cmd_rollback, "status": cmd_status}[a.cmd]
    return fn(a, h, **kw) if a.cmd == "run" else fn(a, h)


if __name__ == "__main__":
    sys.exit(main())
