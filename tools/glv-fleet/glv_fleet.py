#!/usr/bin/env python3
"""glv-fleet: one view of every GenLayer validator you run, without an SSH mesh.

Most operators who run more than one validator end up with three terminals and
no single answer to "is everything fine?". The usual fix is giving one server
SSH keys to all the others, which turns one break-in into all of them.

glv-fleet splits the job:

  snapshot   run ON EACH SERVER (cron or by hand). Read-only. Writes one small
             JSON file: node state, release, restarts, last log age, webdriver
             and monitoring containers, disk/RAM/load, clock, the validator's
             on-chain state from the official CLI. No secret is read.
  view       run ANYWHERE (your laptop) on the collected JSON files. Prints one
             table and the fleet-level problems no single server can see:
               - the SAME operator or validator configured on two servers
                 (two signers = competing nonces / double duty)
               - release drift between servers
               - stale snapshots (a server that stopped reporting)
               - banned, below-minimum or inactive validators
  ssh        optional: if you DO keep ssh keys on an admin box, run snapshot on
             each host over ssh and view the result in one go.

Python 3 standard library only.
"""
import argparse
import datetime
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time

VERSION = "1.0.0"
SERVICE = "genlayer-node"
CONFIG = "/opt/genlayer/current/configs/node/config.yaml"
MIN_STAKE_GEN = 42000.0
ADDR = re.compile(r"0x[0-9a-fA-F]{40}")

READ_ONLY = {
    ("systemctl", "is-active"), ("systemctl", "is-enabled"), ("systemctl", "show"),
    ("journalctl", "-u"), ("docker", "inspect"), ("readlink", "-f"), ("df", "-Pk"),
    ("timedatectl", "show"), ("genlayer", "staking"), ("nproc", None),
}


def allowed(argv):
    if not argv:
        return False
    prog, first = os.path.basename(argv[0]), (argv[1] if len(argv) > 1 else None)
    if (prog, first) not in READ_ONLY and (prog, None) not in READ_ONLY:
        return False
    if prog == "genlayer" and (len(argv) < 3 or argv[2] not in ("validator-info", "epoch-info")):
        return False
    if prog == "docker" and any(a in ("rm", "stop", "restart", "kill", "exec") for a in argv[1:]):
        return False
    return True


def sh(argv, timeout=60):
    if not allowed(argv):
        raise PermissionError("not read-only: " + " ".join(argv))
    if not shutil.which(argv[0]):
        return 127, "", f"{argv[0]} not found"
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"


# --------------------------------------------------------------- snapshot
def parse_config(text):
    out = {}
    for key in ("validatorWalletAddress", "operatorAddress"):
        m = re.search(rf"^\s*{key}\s*:\s*['\"]?(0x[0-9a-fA-F]{{40}})", text, re.M)
        if m:
            out[key] = m.group(1).lower()
    m = re.search(r"^\s*network\s*:\s*['\"]?([\w-]+)", text, re.M)
    if m:
        out["network"] = m.group(1)
    return out


def num(s):
    try:
        return float(s.replace(",", ""))
    except Exception:
        return None


def parse_validator_info(text):
    """Best-effort parse of `genlayer staking validator-info` (text or JSON)."""
    info = {"raw_lines": len(text.splitlines())}
    try:
        j = json.loads(text)
        if isinstance(j, dict):
            for k, v in j.items():
                if isinstance(v, (str, int, float, bool)) or v is None:
                    info[k] = v
            return info
    except Exception:
        pass
    flat = re.sub(r"\x1b\[[0-9;]*m", "", text)
    for line in flat.splitlines():
        m = re.match(r"\s*[\"']?([A-Za-z][\w \-]*?)[\"']?\s*[:=]\s*(.+?)\s*,?\s*$", line)
        if not m:
            continue
        k = re.sub(r"[^a-z0-9]+", "_", m.group(1).strip().lower()).strip("_")
        v = m.group(2).strip().strip("'\",")
        info[k] = v
    # normalised fields used by `view`
    for k, v in list(info.items()):
        if isinstance(v, str):
            g = re.match(r"([\d,]+(?:\.\d+)?)\s*GEN", v)
            if g and ("self" in k and "stake" in k or k in ("vstake", "stake", "self_stake")):
                info["self_stake_gen"] = num(g.group(1))
            if "ban" in k:
                lv = v.lower()
                info["banned"] = not (lv in ("no", "false", "none", "0", "-", "not banned") or lv.startswith(("no", "false", "not")))
    return info


def snapshot(validator=None, network="testnet-clarke", now=time.time):
    s = {"tool": "glv-fleet", "version": VERSION, "host": socket.gethostname(),
         "taken_utc": datetime.datetime.fromtimestamp(now(), datetime.timezone.utc).isoformat(timespec="seconds"),
         "taken_ts": int(now())}
    s["node_active"] = sh(["systemctl", "is-active", SERVICE])[1].strip() or "unknown"
    s["node_enabled"] = sh(["systemctl", "is-enabled", SERVICE])[1].strip() or "unknown"
    rc, out, _ = sh(["systemctl", "show", "-p", "NRestarts", "-p", "ActiveEnterTimestampMonotonic", "-p", "ActiveEnterTimestamp", SERVICE])
    for line in out.splitlines():
        if line.startswith("NRestarts="):
            s["restarts"] = int(line.split("=", 1)[1] or 0)
        if line.startswith("ActiveEnterTimestamp="):
            s["active_since"] = line.split("=", 1)[1]
    rc, out, _ = sh(["readlink", "-f", "/opt/genlayer/current"])
    s["release"] = os.path.basename(out.strip()) if rc == 0 and out.strip() else None
    try:
        with open(CONFIG) as f:
            s.update(parse_config(f.read()))
    except OSError:
        s["config_missing"] = True
    rc, out, _ = sh(["journalctl", "-u", SERVICE, "-n", "1", "-o", "json", "--no-pager"])
    try:
        last = json.loads(out.strip().splitlines()[-1])
        s["last_log_age_s"] = int(now() - int(last["__REALTIME_TIMESTAMP"]) / 1e6)
    except Exception:
        s["last_log_age_s"] = None
    rc, out, _ = sh(["journalctl", "-u", SERVICE, "--since", "-1h", "-p", "err", "-q", "--no-pager", "-o", "cat"])
    s["journal_err_1h"] = len([l for l in out.splitlines() if l.strip()]) if rc == 0 else None
    for name, key in (("genlayer-node-webdriver", "webdriver"), ("genlayer-node-alloy", "alloy")):
        rc, out, _ = sh(["docker", "inspect", "-f", "{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}", name])
        s[key] = out.strip() if rc == 0 else "absent"
    rc, out, _ = sh(["df", "-Pk", "/opt"])
    try:
        parts = out.splitlines()[1].split()
        s["disk_free_gb"] = round(int(parts[3]) / 1024 / 1024, 1)
        s["disk_used_pct"] = int(parts[4].rstrip("%"))
    except Exception:
        pass
    try:
        with open("/proc/loadavg") as f:
            s["load1"] = float(f.read().split()[0])
        with open("/proc/meminfo") as f:
            mi = dict(l.split(":", 1) for l in f.read().splitlines())
        s["mem_total_gb"] = round(int(mi["MemTotal"].split()[0]) / 2**20, 1)
        s["mem_avail_gb"] = round(int(mi["MemAvailable"].split()[0]) / 2**20, 1)
    except Exception:
        pass
    rc, out, _ = sh(["nproc"])
    s["cpus"] = int(out.strip()) if out.strip().isdigit() else None
    rc, out, _ = sh(["timedatectl", "show"])
    s["ntp_synced"] = "NTPSynchronized=yes" in out
    v = (validator or s.get("validatorWalletAddress"))
    if v:
        rc, out, err = sh(["genlayer", "staking", "validator-info", v, "--network", network], timeout=90)
        s["validator_info_rc"] = rc
        s["validator_info"] = parse_validator_info(out if out.strip() else err)
    return s


# -------------------------------------------------------------------- view
def problems(snaps, now=time.time, stale_after=1800):
    out = []

    def add(sev, host, msg):
        out.append((sev, host, msg))

    by_op, by_val = {}, {}
    for s in snaps:
        h = s.get("host", "?")
        if s.get("operatorAddress"):
            by_op.setdefault(s["operatorAddress"], []).append(s)
        if s.get("validatorWalletAddress"):
            by_val.setdefault(s["validatorWalletAddress"], []).append(s)
        age = now() - s.get("taken_ts", 0)
        if age > stale_after:
            add("WARN", h, f"snapshot is {int(age // 60)} min old; this server may have stopped reporting")
        if s.get("node_active") != "active":
            add("CRIT", h, f"node is {s.get('node_active')}")
        if s.get("node_enabled") not in ("enabled",) and s.get("node_active") == "active":
            add("WARN", h, f"node is running but {s.get('node_enabled')} (will not start after a reboot)")
        if (s.get("last_log_age_s") or 0) > 900:
            add("CRIT", h, f"no node log line for {s['last_log_age_s'] // 60} min (stalled?)")
        if s.get("webdriver", "").split(" ")[-1] not in ("healthy",) and s.get("webdriver") != "absent":
            add("WARN", h, f"webdriver container: {s.get('webdriver')}")
        if s.get("webdriver") == "absent":
            add("WARN", h, "no webdriver container (web reads in contracts will fail)")
        if s.get("alloy") == "absent":
            add("INFO", h, "no monitoring (alloy) container")
        if s.get("disk_used_pct", 0) >= 85:
            add("WARN", h, f"disk {s['disk_used_pct']}% used")
        if s.get("ntp_synced") is False:
            add("WARN", h, "clock not NTP-synced")
        if (s.get("journal_err_1h") or 0) > 0:
            add("INFO", h, f"{s['journal_err_1h']} error-level journal lines in the last hour")
        vi = s.get("validator_info") or {}
        if vi.get("banned") is True:
            add("CRIT", h, "validator is BANNED")
        st = vi.get("self_stake_gen")
        if st is not None and st < MIN_STAKE_GEN:
            add("WARN", h, f"self-stake {st:,.0f} GEN is below the {MIN_STAKE_GEN:,.0f} GEN minimum (inactive)")
        if s.get("validator_info_rc") not in (None, 0):
            add("WARN", h, "validator-info failed (CLI or RPC); on-chain state unknown")
    for op, ss in by_op.items():
        live = [x for x in ss if x.get("node_active") == "active"]
        if len(ss) > 1:
            sev = "CRIT" if len(live) > 1 else "WARN"
            add(sev, ",".join(x["host"] for x in ss),
                f"operator {op} is configured on {len(ss)} servers ({len(live)} running): "
                + ("TWO SIGNERS, stop one now" if len(live) > 1 else "keep the spare masked"))
    for v, ss in by_val.items():
        if len(ss) > 1 and len({x.get("operatorAddress") for x in ss}) > 1:
            add("CRIT", ",".join(x["host"] for x in ss), f"validator {v} configured with different operators on different servers")
    rel = {s.get("release") for s in snaps if s.get("release")}
    if len(rel) > 1:
        add("WARN", "fleet", "release drift: " + ", ".join(sorted(rel)))
    order = {"CRIT": 0, "WARN": 1, "INFO": 2}
    return sorted(out, key=lambda x: (order[x[0]], x[1]))


def short(a):
    return f"{a[:6]}…{a[-4:]}" if a else "-"


def render(snaps, probs, as_json=False):
    if as_json:
        return json.dumps({"servers": snaps, "problems": [{"severity": a, "where": b, "problem": c} for a, b, c in probs]}, indent=2)
    cols = ["host", "node", "rel", "rst", "log", "web", "disk", "load", "validator", "stake"]
    rows = []
    for s in sorted(snaps, key=lambda x: x.get("host", "")):
        vi = s.get("validator_info") or {}
        st = vi.get("self_stake_gen")
        rows.append([s.get("host", "?"), s.get("node_active", "?"), s.get("release") or "-",
                     str(s.get("restarts", "-")),
                     f"{s['last_log_age_s']}s" if s.get("last_log_age_s") is not None else "-",
                     (s.get("webdriver") or "-").split(" ")[-1], f"{s.get('disk_used_pct', '-')}%",
                     str(s.get("load1", "-")), short(s.get("validatorWalletAddress")),
                     f"{st:,.0f}" if st is not None else "-"])
    w = [max(len(c), *(len(r[i]) for r in rows)) if rows else len(c) for i, c in enumerate(cols)]
    lines = ["  ".join(c.ljust(w[i]) for i, c in enumerate(cols)), "  ".join("-" * x for x in w)]
    lines += ["  ".join(r[i].ljust(w[i]) for i in range(len(cols))) for r in rows]
    lines.append("")
    if not probs:
        lines.append("Fleet OK: no problems found.")
    for sev, where, msg in probs:
        lines.append(f"[{sev}] {where}: {msg}")
    return "\n".join(lines)


def load(paths):
    snaps = []
    for p in paths:
        with open(p) as f:
            snaps.append(json.load(f))
    return snaps


def cmd_snapshot(a):
    s = snapshot(a.validator, a.network)
    text = json.dumps(s, indent=2, sort_keys=True)
    if a.out:
        tmp = a.out + ".tmp"
        with open(tmp, "w") as f:
            f.write(text)
        os.replace(tmp, a.out)
        print(f"wrote {a.out}")
    else:
        print(text)
    return 0


def cmd_view(a):
    snaps = load(a.files)
    probs = problems(snaps, stale_after=a.stale_after)
    print(render(snaps, probs, a.json))
    return 2 if any(p[0] == "CRIT" for p in probs) else (1 if any(p[0] == "WARN" for p in probs) else 0)


def cmd_ssh(a):
    snaps = []
    for target in a.hosts:
        p = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", target,
                            "python3 /usr/local/bin/glv-fleet snapshot"], capture_output=True, text=True, timeout=180)
        if p.returncode:
            snaps.append({"host": target, "node_active": "unreachable", "taken_ts": int(time.time())})
            continue
        snaps.append(json.loads(p.stdout))
    probs = problems(snaps, stale_after=a.stale_after)
    print(render(snaps, probs, a.json))
    return 2 if any(p[0] == "CRIT" for p in probs) else (1 if any(p[0] == "WARN" for p in probs) else 0)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="glv-fleet", description=__doc__.split("\n")[0])
    ap.add_argument("--version", action="version", version=VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("snapshot", help="read-only snapshot of this server")
    p.add_argument("--validator", help="validator wallet (default: from config.yaml)")
    p.add_argument("--network", default="testnet-clarke")
    p.add_argument("--out", help="write here instead of stdout (atomic)")
    p.set_defaults(fn=cmd_snapshot)
    p = sub.add_parser("view", help="combine snapshot files")
    p.add_argument("files", nargs="+")
    p.add_argument("--json", action="store_true")
    p.add_argument("--stale-after", type=int, default=1800)
    p.set_defaults(fn=cmd_view)
    p = sub.add_parser("ssh", help="snapshot each host over ssh, then view")
    p.add_argument("hosts", nargs="+")
    p.add_argument("--json", action="store_true")
    p.add_argument("--stale-after", type=int, default=1800)
    p.set_defaults(fn=cmd_ssh)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
