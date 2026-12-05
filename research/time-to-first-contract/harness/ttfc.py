"""Time-to-first-contract harness: runs one documented start route on a simulated clean machine.

Every step is typed exactly as the route file says (commands copied from the docs/READMEs at the
pinned commits). Interactive prompts are answered the way a newcomer would: a password at a
password prompt, "y" at a yes/no prompt. Nothing else is typed.

  python3 -I harness/ttfc.py run --route routes/R1.json --run-id R1-A1 [--fixes routes/R1.fixes.json] [--resume]

Clean machine per run: a new empty base directory under $TTFC_SCRATCH (default /tmp/ttfc) with its
own HOME, npm global prefix, npm cache, TMPDIR and (when the route says so) a clean Python on PATH.
PATH holds only the run's own bin directories, node/npm/npx and /usr/bin:/bin, so no tool installed
earlier on this machine is visible. pip runs with no cache.

Outputs (inside this folder): logs/<run-id>/NN_<step>.log (ANSI stripped, password masked, footer
with exit code and any on-chain confirmations) and one JSON line per step in results/steps.jsonl.
"""
import argparse
import fcntl
import struct
import termios
import json
import os
import pty
import re
import secrets
import select
import shutil
import signal
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import rpc  # noqa: E402

SCRATCH = os.environ.get("TTFC_SCRATCH", "/tmp/ttfc")
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[()][A-Za-z0-9]|\x1b[=>]|\x07")
TXH = re.compile(r"0x[0-9a-fA-F]{64}")
KEEP_ENV = ("HTTPS_PROXY", "https_proxy", "NO_PROXY", "no_proxy", "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE",
            "CURL_CA_BUNDLE", "NODE_EXTRA_CA_CERTS", "NODE_OPTIONS", "PIP_CERT", "npm_config_https_proxy",
            "npm_config_noproxy", "GLOBAL_AGENT_HTTPS_PROXY", "GLOBAL_AGENT_NO_PROXY", "LANG", "TERM")
NODE_BIN = "/opt/node22/bin"


def utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"


def clean(text):
    text = ANSI.sub("", text)
    # collapse spinner redraws: keep the last segment after a bare carriage return
    lines = []
    for ln in text.replace("\r\n", "\n").split("\n"):
        lines.append(ln.split("\r")[-1] if "\r" in ln else ln)
    return "\n".join(lines)


def effective_steps(route, fixes):
    steps = [dict(s) for s in route["steps"]]
    for f in fixes:
        idx = next(i for i, s in enumerate(steps) if s["id"] == f["apply_at"])
        st = dict(f["step"], fix=f["id"])
        if f["op"] == "insert_before":
            steps.insert(idx, st)
        elif f["op"] == "insert_after":
            steps.insert(idx + 1, st)
        elif f["op"] == "replace":
            steps[idx] = st
        else:
            raise ValueError(f["op"])
    return steps


def make_env(base, route, extra_path=()):
    env = {k: os.environ[k] for k in KEEP_ENV if k in os.environ}
    env.update({
        "HOME": f"{base}/home", "TMPDIR": f"{base}/tmp", "npm_config_prefix": f"{base}/npm-global",
        "npm_config_cache": f"{base}/npm-cache", "npm_config_update_notifier": "false",
        "PIP_NO_CACHE_DIR": "1", "XDG_CACHE_HOME": f"{base}/home/.cache", "XDG_CONFIG_HOME": f"{base}/home/.config",
        "TERM": "xterm", "LANG": "C.UTF-8", "COLUMNS": "200", "LINES": "50",
    })
    path = list(extra_path) + [f"{base}/npm-global/bin"]
    if route.get("clean_python_on_path"):
        path.append(f"{base}/py/bin")
    path += [f"{base}/sysbin", "/usr/bin", "/bin"]
    env["PATH"] = ":".join(path)
    return env


def prepare_base(base, route):
    for d in ("home", "tmp", "npm-global", "npm-cache", "work", "sysbin"):
        os.makedirs(f"{base}/{d}", exist_ok=True)
    for b in ("node", "npm", "npx"):
        if not os.path.exists(f"{base}/sysbin/{b}"):
            os.symlink(f"{NODE_BIN}/{b}", f"{base}/sysbin/{b}")
    if route.get("clean_python_on_path") and not os.path.exists(f"{base}/py"):
        # a fresh Python with nothing installed: stands in for "python and pip on a new machine"
        subprocess.run(["/usr/bin/python3", "-m", "venv", f"{base}/py"], check=True)


def run_pty(cmd, cwd, env, timeout, password, log):
    """Run cmd under a pseudo-terminal. Answer password and yes/no prompts. Return (exit, text, prompts)."""
    master, slave = pty.openpty()
    # a real terminal has a size; without one the CLI's spinner redraws forever (amendment 1)
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 200, 0, 0))
    p = subprocess.Popen(["bash", "-c", cmd], cwd=cwd, env=env, stdin=slave, stdout=slave, stderr=slave,
                         start_new_session=True, close_fds=True)
    os.close(slave)
    buf, answered_at, prompts = b"", 0, []
    seen_pw = None
    t0 = time.monotonic()
    last_out = time.monotonic()
    while True:
        r, _, _ = select.select([master], [], [], 0.3)
        if r:
            try:
                chunk = os.read(master, 65536)
            except OSError:
                chunk = b""
            if not chunk:
                if p.poll() is not None:
                    break
            else:
                buf += chunk
                if len(buf) > 8_000_000:
                    buf = buf[:2_000_000] + b"\n[... output truncated by harness ...]\n" + buf[-2_000_000:]
                    answered_at = min(answered_at, len(buf))
                last_out = time.monotonic()
        elif p.poll() is not None:
            # drain
            try:
                while True:
                    r, _, _ = select.select([master], [], [], 0.2)
                    if not r:
                        break
                    chunk = os.read(master, 65536)
                    if not chunk:
                        break
                    buf += chunk
            except OSError:
                pass
            break
        # a password prompt can sit under a spinner that never stops redrawing (amendment 3): answer it
        # once it has been on screen for 1.5 s, even if the output never goes quiet
        since = clean(buf[answered_at:].decode("utf-8", "replace"))
        mpw = re.search(r"\? [^\n]*password[^\n]*:", since, re.I)
        if mpw and seen_pw is None:
            seen_pw = time.monotonic()
        if mpw and seen_pw is not None and time.monotonic() - seen_pw > 1.5 and time.monotonic() - last_out <= 0.6:
            os.write(master, (password + "\r").encode())
            prompts.append({"t": round(time.monotonic() - t0, 2), "prompt": mpw.group(0).strip()[:160], "answered": "password", "under_spinner": True})
            answered_at = len(buf)
            seen_pw = None
            last_out = time.monotonic()
            continue
        # prompt detection on output that arrived after the last answer and has gone quiet
        if time.monotonic() - last_out > 0.6:
            tail = clean(buf[answered_at:].decode("utf-8", "replace"))
            pending = bool(tail) and not tail.endswith("\n")
            last = tail.split("\n")[-1] if pending else ""
            ans = None
            if pending and re.search(r"password|passphrase", last, re.I):
                ans, kind = password + "\r", "password"
            elif pending and re.search(r"\((y/n|Y/n|y/N)\)", last):
                ans, kind = "y\r", "yes"
            if ans:
                seen_pw = None
                os.write(master, ans.encode())
                prompts.append({"t": round(time.monotonic() - t0, 2), "prompt": last.strip()[:160], "answered": kind})
                answered_at = len(buf)
                last_out = time.monotonic()
        if time.monotonic() - t0 > timeout:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
            os.close(master)
            return 124, clean(buf.decode("utf-8", "replace")), prompts
    p.wait()
    os.close(master)
    return p.returncode, clean(buf.decode("utf-8", "replace")), prompts


def wait_port(port, limit):
    t0 = time.monotonic()
    while time.monotonic() - t0 < limit:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            return True
        except OSError:
            time.sleep(0.5)
    return False


def subst(s, caps):
    return re.sub(r"\$\{(\w+)\}", lambda m: caps.get(m.group(1), m.group(0)), s)


def evaluate(step, exit_code, text, confirms):
    exp = step.get("expect", {})
    reasons = []
    if exit_code != exp.get("exit", 0):
        reasons.append(f"exit {exit_code}")
    if exp.get("regex") and not re.search(exp["regex"], text, re.M):
        reasons.append("expected output missing")
    if exp.get("not_regex") and re.search(exp["not_regex"], text, re.M):
        reasons.append("error output present")
    if step.get("confirm_required") and confirms:
        # hashes printed by the tool are checked on chain; if none is printed, the next read step is the check
        good = [c for c in confirms if c.get("status") in rpc.DECIDED and c.get("exec") == "FINISHED_WITH_RETURN"]
        if not good:
            reasons.append("transaction not decided with FINISHED_WITH_RETURN")
    return (not reasons), reasons


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run"])
    ap.add_argument("--route", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--fixes")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--mode", default="A", choices=["A", "B", "NC"])
    ap.add_argument("--stop-after-stage")
    ap.add_argument("--stop-before")
    a = ap.parse_args()

    route = json.load(open(os.path.join(ROOT, a.route)))
    fixes = json.load(open(os.path.join(ROOT, a.fixes))) if a.fixes else []
    steps = effective_steps(route, fixes)
    base = f"{SCRATCH}/{a.run_id}"
    st_path = f"{base}/state.json"
    if a.resume:
        state = json.load(open(st_path))
    else:
        if os.path.exists(base):
            raise SystemExit(f"{base} exists; a clean run needs an empty directory")
        state = {"cwd": "work", "extra_path": [], "env_extra": {}, "caps": {}, "done": [], "seq": 0,
                 "password": secrets.token_hex(8), "bg": [], "started": utc(), "elapsed": 0.0}
    state["caps"]["PATCHES"] = os.path.join(ROOT, "patches")  # proposed fixes shipped in this folder
    prepare_base(base, route)
    logdir = os.path.join(ROOT, "logs", a.run_id)
    os.makedirs(logdir, exist_ok=True)
    os.makedirs(os.path.join(ROOT, "results", "runs"), exist_ok=True)
    out = open(os.path.join(ROOT, "results", "runs", f"{a.run_id}.jsonl"), "a")  # one untracked file per run
    timebox = route.get("timebox_s", 1800)

    def save():
        json.dump(state, open(st_path, "w"), indent=1)

    status = "COMPLETE"
    for step in steps:
        if step["id"] in state["done"]:
            continue
        if a.stop_before and step["id"] == a.stop_before:
            status = f"STOPPED before {a.stop_before}"
            break
        if a.mode != "A" and step.get("a_run_only"):
            continue  # studionet integration-test steps are run once per route (A run) to stay in budget
        if state["elapsed"] > timebox:
            status = "TIMEBOX"
            break
        state["seq"] += 1
        seq = state["seq"]
        attempt = 1 + sum(1 for x in state.get("attempts", []) if x == step["id"])
        state.setdefault("attempts", []).append(step["id"])
        env = make_env(base, route, state["extra_path"])
        env.update(state["env_extra"])
        cwd = os.path.join(base, state["cwd"])
        kind = step["kind"]
        cmd = subst(step.get("cmd", ""), state["caps"])
        start, t0 = utc(), time.monotonic()
        load0 = open("/proc/loadavg").read().split()[0]
        text, exit_code, prompts, confirms = "", 0, [], []
        if kind == "sh":
            exit_code, text, prompts = run_pty(cmd, cwd, env, step.get("timeout_s", 900), state["password"], None)
        elif kind == "cd":
            target = os.path.normpath(os.path.join(cwd, cmd))
            exit_code = 0 if os.path.isdir(target) else 1
            text = f"$ cd {cmd}\n" + ("" if exit_code == 0 else f"bash: cd: {cmd}: No such file or directory\n")
            if exit_code == 0:
                state["cwd"] = os.path.relpath(target, base)
        elif kind == "activate":
            venv = os.path.normpath(os.path.join(cwd, cmd))
            exit_code = 0 if os.path.exists(os.path.join(venv, "bin", "activate")) else 1
            text = f"$ source {cmd}/bin/activate\n" + ("" if exit_code == 0 else "No such file or directory\n")
            if exit_code == 0:
                state["extra_path"] = [os.path.join(venv, "bin")] + state["extra_path"]
                state["env_extra"]["VIRTUAL_ENV"] = venv
        elif kind == "write_file":
            src = os.path.join(ROOT, step["block"])
            dst = os.path.join(cwd, cmd)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
            text = f"(wrote {cmd} from {step['block']}, {os.path.getsize(dst)} bytes)\n"
        elif kind == "bg":
            bl = open(os.path.join(base, f"bg_{step['id']}.log"), "wb")
            p = subprocess.Popen(["bash", "-c", cmd], cwd=cwd, env=env, stdout=bl, stderr=subprocess.STDOUT,
                                 start_new_session=True)
            state["bg"].append(p.pid)
            ok = wait_port(step["port"], step.get("ready_s", 120))
            time.sleep(0.5)
            text = open(os.path.join(base, f"bg_{step['id']}.log"), "rb").read().decode("utf-8", "replace")
            text = clean(text) + (f"\n(port {step['port']} accepting connections)\n" if ok else f"\n(port {step['port']} not ready)\n")
            exit_code = 0 if ok and p.poll() is None else 1
        dur = time.monotonic() - t0
        end = utc()
        if step.get("live") and kind == "sh":
            seen = []
            for h in TXH.findall(text):
                if h.lower() not in [s.lower() for s in seen]:
                    seen.append(h)
            # a deploy/write output may also print block hashes; confirm each distinct hash, keep found ones
            for h in seen[: step.get("max_hashes", 4)]:
                c = rpc.confirm(h)
                if c.get("status") is not None:
                    confirms.append(c)
        for name, rx in step.get("capture", {}).items():
            m = re.search(rx, text, re.M)
            if m:
                state["caps"][name] = m.group(1)
        ok, reasons = evaluate(step, exit_code, text, confirms)
        state["elapsed"] += dur
        masked = text.replace(state["password"], "<password>")
        shown_cmd = cmd if kind == "sh" else f"[{kind}] {cmd}"
        fname = f"{seq:02d}_{step['id']}.log"
        with open(os.path.join(logdir, fname), "w") as f:
            f.write(f"### run={a.run_id} step={step['id']} attempt={attempt} kind={kind}\n### cmd={shown_cmd}\n")
            f.write(f"### cwd={state['cwd'] if kind != 'cd' else os.path.relpath(cwd, base)} source={step.get('source', '')}\n### start={start}\n")
            f.write(masked if masked.endswith("\n") or not masked else masked + "\n")
            for pr in prompts:
                f.write("### prompt " + json.dumps(pr) + "\n")
            for c in confirms:
                f.write("### confirm " + json.dumps(c, sort_keys=True) + "\n")
            f.write(f"### loadavg start={load0} end={open('/proc/loadavg').read().split()[0]} cpus={os.cpu_count()}\n")
            f.write(f"### end={end} exit={exit_code} dur_s={dur:.2f}\n")
        rec = {"run_id": a.run_id, "route": route["route"], "mode": a.mode, "seq": seq, "step": step["id"],
               "attempt": attempt, "fix": step.get("fix"), "kind": kind, "stage": step.get("stage"),
               "cmd": shown_cmd, "source": step.get("source"), "start": start, "end": end, "dur_s": round(dur, 2),
               "exit": exit_code, "ok": ok, "reasons": reasons, "live": bool(step.get("live")),
               "confirms": confirms, "prompts": len(prompts), "log": f"logs/{a.run_id}/{fname}"}
        out.write(json.dumps(rec, sort_keys=True) + "\n")
        out.flush()
        print(f"[{a.run_id}] {step['id']} a{attempt} {'OK ' if ok else 'FAIL'} {dur:7.1f}s  {shown_cmd[:90]}  {'; '.join(reasons)}", flush=True)
        if not ok and step.get("continue_on_fail"):
            state["done"].append(step["id"])
            save()
            continue
        if not ok:
            status = f"BLOCKED at {step['id']}"
            save()
            break
        if kind != "bg":  # background services are restarted on resume
            state["done"].append(step["id"])
        save()
        if a.stop_after_stage and step.get("stage") == a.stop_after_stage:
            status = f"STOPPED after {a.stop_after_stage}"
            break
    for pid in state["bg"]:
        try:
            os.killpg(pid, signal.SIGKILL)
        except OSError:
            pass
    state["bg"] = []
    save()
    print(f"[{a.run_id}] {status}; step time {state['elapsed']:.1f}s", flush=True)


if __name__ == "__main__":
    main()
