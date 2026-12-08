#!/usr/bin/env python3
"""glv-profile: measure what a running GenLayer validator really costs its server.

Read-only. Samples /proc for a fixed time and writes a JSON report:

  - CPU: whole host, and per component (node, GenVM, webdriver/Chrome, monitoring)
  - memory: RSS per component, host available memory, swap use
  - disk: size of every GenLayer data directory, free space, write rate
  - network: bytes in/out per second
  - age of the node's data directory, so disk growth per day can be estimated

`compare` turns reports from several servers into one table.

Components are matched by process name / cmdline, never by reading a file the
process owns. No secrets, no keys, no env files are opened.
Python 3 standard library only. Linux only (/proc).
"""
import argparse
import json
import os
import socket
import sys
import time

VERSION = "1.0.0"

COMPONENTS = [
    # name, substrings matched against the process cmdline (first match wins)
    ("node", ["genlayernode", "genlayer-node"]),
    ("genvm", ["genvm"]),
    ("webdriver", ["chrome", "chromium", "chromedriver", "webdriver"]),
    ("monitoring", ["alloy", "docker-proxy", "prometheus", "grafana"]),
    ("docker", ["dockerd", "containerd"]),
]

DIRS = {
    "node_data": "/opt/genlayer/current/data",
    "genlayer_all": "/opt/genlayer",
    "docker": "/var/lib/docker",
    "journal": "/var/log/journal",
}

CLK = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
PAGE = os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else 4096


def read(path):
    with open(path) as f:
        return f.read()


def cpu_total():
    parts = read("/proc/stat").splitlines()[0].split()[1:]
    vals = list(map(int, parts))
    idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
    return sum(vals), idle


def classify(cmdline):
    low = cmdline.lower()
    for name, keys in COMPONENTS:
        if any(k in low for k in keys):
            return name
    return None


def procs():
    out = {}
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            cmd = read(f"/proc/{pid}/cmdline").replace("\0", " ").strip()
            if not cmd:
                continue
            comp = classify(cmd)
            if not comp:
                continue
            st = read(f"/proc/{pid}/stat")
            fields = st[st.rfind(")") + 2:].split()
            ticks = int(fields[11]) + int(fields[12])
            rss = int(fields[21]) * PAGE
            out[pid] = (comp, ticks, rss)
        except (OSError, IndexError, ValueError):
            continue
    return out


def meminfo():
    mi = {}
    for line in read("/proc/meminfo").splitlines():
        k, v = line.split(":", 1)
        mi[k] = int(v.split()[0]) * 1024
    return mi


def netbytes():
    rx = tx = 0
    for line in read("/proc/net/dev").splitlines()[2:]:
        name, data = line.split(":", 1)
        if name.strip() in ("lo",) or name.strip().startswith(("veth", "docker", "br-")):
            continue
        f = data.split()
        rx += int(f[0])
        tx += int(f[8])
    return rx, tx


def diskwrites():
    total = 0
    for line in read("/proc/diskstats").splitlines():
        f = line.split()
        name = f[2]
        if name.startswith(("loop", "ram", "dm-")) or name[-1].isdigit() and not name.startswith("nvme"):
            continue
        if name.startswith("nvme") and "p" in name[4:]:
            continue
        total += int(f[9]) * 512
    return total


def du(path):
    total, files = 0, 0
    oldest = None
    for root, dirs, fs in os.walk(path, onerror=lambda e: None):
        for n in fs:
            try:
                st = os.lstat(os.path.join(root, n))
            except OSError:
                continue
            total += st.st_blocks * 512
            files += 1
    try:
        st = os.stat(path)
        oldest = st.st_ctime
    except OSError:
        pass
    return total, files, oldest


def pct(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    i = min(len(s) - 1, max(0, int(round(q / 100 * (len(s) - 1)))))
    return s[i]


def sample(duration, interval, clock=time.monotonic, sleep=time.sleep):
    ncpu = os.cpu_count() or 1
    t_prev = clock()
    tot_prev, idle_prev = cpu_total()
    p_prev = procs()
    net_prev = netbytes()
    dw_prev = diskwrites()
    series = []
    end = t_prev + duration
    while clock() < end:
        sleep(interval)
        t = clock()
        tot, idle = cpu_total()
        p = procs()
        net = netbytes()
        dw = diskwrites()
        dt_ticks = max(1, tot - tot_prev)
        host_cpu = 100.0 * (1 - (idle - idle_prev) / dt_ticks)
        comp_cpu, comp_rss = {}, {}
        for pid, (comp, ticks, rss) in p.items():
            comp_rss[comp] = comp_rss.get(comp, 0) + rss
            if pid in p_prev:
                d = ticks - p_prev[pid][1]
                comp_cpu[comp] = comp_cpu.get(comp, 0.0) + 100.0 * d / dt_ticks * ncpu
        mi = meminfo()
        dt = t - t_prev
        series.append({
            "t": round(t - (end - duration), 1),
            "host_cpu_pct": round(host_cpu, 2),
            "cpu_pct_of_one_core": {k: round(v, 2) for k, v in comp_cpu.items()},
            "rss_mb": {k: round(v / 2**20, 1) for k, v in comp_rss.items()},
            "mem_avail_mb": round(mi.get("MemAvailable", 0) / 2**20, 1),
            "swap_used_mb": round((mi.get("SwapTotal", 0) - mi.get("SwapFree", 0)) / 2**20, 1),
            "net_rx_kbps": round((net[0] - net_prev[0]) / dt / 1024, 2),
            "net_tx_kbps": round((net[1] - net_prev[1]) / dt / 1024, 2),
            "disk_write_kbps": round((dw - dw_prev) / dt / 1024, 2),
        })
        t_prev, tot_prev, idle_prev, p_prev, net_prev, dw_prev = t, tot, idle, p, net, dw
    return series


def summarize(series):
    comps = sorted({k for s in series for k in s["rss_mb"]} | {k for s in series for k in s["cpu_pct_of_one_core"]})
    out = {"samples": len(series)}
    for key in ("host_cpu_pct", "mem_avail_mb", "swap_used_mb", "net_rx_kbps", "net_tx_kbps", "disk_write_kbps"):
        v = [s[key] for s in series]
        out[key] = {"p50": pct(v, 50), "p95": pct(v, 95), "max": max(v) if v else None}
    out["components"] = {}
    for c in comps:
        cpu = [s["cpu_pct_of_one_core"].get(c, 0.0) for s in series]
        rss = [s["rss_mb"].get(c, 0.0) for s in series]
        out["components"][c] = {"cpu_p50": pct(cpu, 50), "cpu_p95": pct(cpu, 95), "cpu_max": max(cpu),
                                "rss_p50_mb": pct(rss, 50), "rss_max_mb": max(rss)}
    return out


def host_facts():
    f = {"host": socket.gethostname(), "cpus": os.cpu_count()}
    mi = meminfo()
    f["mem_total_gb"] = round(mi["MemTotal"] / 2**30, 1)
    f["swap_total_gb"] = round(mi.get("SwapTotal", 0) / 2**30, 1)
    try:
        model = [l for l in read("/proc/cpuinfo").splitlines() if l.startswith("model name")]
        f["cpu_model"] = model[0].split(":", 1)[1].strip() if model else None
    except OSError:
        f["cpu_model"] = None
    try:
        f["release"] = os.path.basename(os.path.realpath("/opt/genlayer/current"))
    except OSError:
        f["release"] = None
    st = os.statvfs("/")
    f["disk_total_gb"] = round(st.f_blocks * st.f_frsize / 2**30, 1)
    f["disk_free_gb"] = round(st.f_bavail * st.f_frsize / 2**30, 1)
    f["uptime_h"] = round(float(read("/proc/uptime").split()[0]) / 3600, 1)
    return f


def disk_report(now=time.time):
    rep = {}
    for k, p in DIRS.items():
        if not os.path.isdir(p):
            continue
        size, files, ctime = du(p)
        rep[k] = {"path": p, "size_mb": round(size / 2**20, 1), "files": files}
    nd = DIRS["node_data"]
    # growth estimate: data size divided by the age of the oldest chain-data file
    oldest = None
    for root, dirs, fs in os.walk(nd, onerror=lambda e: None):
        for n in fs:
            try:
                m = os.lstat(os.path.join(root, n)).st_mtime
            except OSError:
                continue
            oldest = m if oldest is None or m < oldest else oldest
    if oldest and "node_data" in rep:
        age_d = max((now() - oldest) / 86400, 1 / 24)
        rep["node_data"]["age_days"] = round(age_d, 2)
        rep["node_data"]["growth_mb_per_day_upper"] = round(rep["node_data"]["size_mb"] / age_d, 1)
    return rep


def cmd_run(a):
    if not os.path.exists("/proc/stat"):
        sys.exit("error: needs Linux /proc")
    t0 = time.time()
    facts = host_facts()
    disk0 = disk_report()
    series = sample(a.duration, a.interval)
    disk1 = disk_report()
    rep = {"tool": "glv-profile", "version": VERSION, "label": a.label or facts["host"],
           "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t0)),
           "duration_s": a.duration, "interval_s": a.interval,
           "host": facts, "disk_start": disk0, "disk_end": disk1,
           "summary": summarize(series), "series": series}
    if "node_data" in disk0 and "node_data" in disk1:
        dmb = disk1["node_data"]["size_mb"] - disk0["node_data"]["size_mb"]
        rep["node_data_growth_mb_per_day_measured"] = round(dmb / max(a.duration, 1) * 86400, 1)
    text = json.dumps(rep, indent=2)
    if a.out:
        with open(a.out, "w") as f:
            f.write(text)
        print(f"wrote {a.out}")
    else:
        print(text)
    return 0


def cmd_compare(a):
    reps = []
    for p in a.files:
        with open(p) as f:
            reps.append(json.load(f))
    comps = sorted({c for r in reps for c in r["summary"]["components"]})
    rows = [("", *[r["label"] for r in reps])]
    rows.append(("vCPU / RAM GB", *[f"{r['host']['cpus']} / {r['host']['mem_total_gb']}" for r in reps]))
    rows.append(("release", *[str(r["host"].get("release")) for r in reps]))
    rows.append(("samples", *[str(r["summary"]["samples"]) for r in reps]))
    for k, lab in (("host_cpu_pct", "host CPU % p50/p95"), ("mem_avail_mb", "free RAM MB p50"),
                   ("net_rx_kbps", "net in KB/s p50/p95"), ("net_tx_kbps", "net out KB/s p50/p95"),
                   ("disk_write_kbps", "disk write KB/s p50/p95")):
        if k == "mem_avail_mb":
            rows.append((lab, *[f"{r['summary'][k]['p50']}" for r in reps]))
        else:
            rows.append((lab, *[f"{r['summary'][k]['p50']} / {r['summary'][k]['p95']}" for r in reps]))
    for c in comps:
        rows.append((f"{c} RSS MB p50/max", *[
            (lambda d: f"{d['rss_p50_mb']} / {d['rss_max_mb']}" if d else "-")(r["summary"]["components"].get(c)) for r in reps]))
        rows.append((f"{c} CPU %core p50/p95", *[
            (lambda d: f"{d['cpu_p50']} / {d['cpu_p95']}" if d else "-")(r["summary"]["components"].get(c)) for r in reps]))
    for k in ("node_data", "docker", "journal"):
        rows.append((f"{k} size MB", *[str((r["disk_end"].get(k) or {}).get("size_mb", "-")) for r in reps]))
    rows.append(("node data growth MB/day (upper)", *[str((r["disk_end"].get("node_data") or {}).get("growth_mb_per_day_upper", "-")) for r in reps]))
    w = [max(len(str(r[i])) for r in rows) for i in range(len(rows[0]))]
    for r in rows:
        print("  ".join(str(c).ljust(w[i]) for i, c in enumerate(r)))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="glv-profile", description=__doc__.split("\n")[0])
    ap.add_argument("--version", action="version", version=VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run", help="sample this host")
    p.add_argument("--duration", type=int, default=600)
    p.add_argument("--interval", type=float, default=10)
    p.add_argument("--label")
    p.add_argument("--out")
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("compare", help="table across reports")
    p.add_argument("files", nargs="+")
    p.set_defaults(fn=cmd_compare)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
