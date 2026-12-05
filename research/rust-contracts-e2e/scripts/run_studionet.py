#!/usr/bin/env python3
"""Studionet runs (PREREGISTRATION.md sections 6, 8, 9). Resumable; a step with a sent hash is only polled.

    /tmp/rce2e/venv/bin/python scripts/run_studionet.py --proxy http://127.0.0.1:8547 [--only STEP ...]

Needs the recording proxy (scripts/rpcproxy.py) running, genlayer-py 0.20.0rc1 in this Python,
and for the JS and CLI routes NODE_DIR with genlayer-js 2.2.0 and genlayer 0.40.3 installed.
Account: role "rce2e-runner" in ~/.config/glkit/keys.json, created under an exclusive flock on
keys.json.lock if missing. The key is never printed, logged or written into this folder; the
CLI gets it through `genlayer account import` inside an isolated HOME outside the repository.
Results: data/steps.jsonl (one line per step event) and data/state.json.
"""
import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ART = os.path.join(ROOT, "wasm")  # not "artifacts/": genlayer-test's pytest plugin deletes ./artifacts at session start
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "rce2e-runner"
NODE_DIR = os.environ.get("NODE_DIR", "/tmp/rce2e/node")
CLI_HOME = os.environ.get("CLI_HOME", "/tmp/rce2e/clihome")
STATE_F = os.path.join(ROOT, "data", "state.json")
STEPS_F = os.path.join(ROOT, "data", "steps.jsonl")
TERMINAL = ("ACCEPTED", "FINALIZED", "UNDETERMINED", "CANCELED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT")


def utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def key():
    from eth_account import Account
    with open(KEYS + ".lock", "a+") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
            if ROLE not in keys:
                keys[ROLE] = Account.create().key.hex()
                tmp = KEYS + ".rce2e.tmp"
                with open(tmp, "w") as f:
                    json.dump(keys, f)
                os.chmod(tmp, 0o600)
                os.replace(tmp, KEYS)
            return keys[ROLE]
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


STATE = json.load(open(STATE_F)) if os.path.exists(STATE_F) else {}


def save():
    json.dump(STATE, open(STATE_F, "w"), indent=1, sort_keys=True)


def event(step, **kw):
    rec = {"t": utc(), "step": step, **kw}
    with open(STEPS_F, "a") as f:
        f.write(json.dumps(rec, sort_keys=True, default=str) + "\n")
    print(json.dumps(rec, default=str)[:400], flush=True)


def rpc(method, params, tag="poll"):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    r = urllib.request.Request(f"{ARGS.proxy}/{tag}/api", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=200) as resp:
        return json.loads(resp.read())


def poll(h, first=30, every=30, limit=600):
    time.sleep(first)
    t0 = time.monotonic()
    while True:
        out = rpc("eth_getTransactionByHash", [h])
        t = out.get("result") or {}
        st = t.get("status") or t.get("statusName")
        if st in TERMINAL or time.monotonic() - t0 > limit:
            lr = None
            try:
                lr = (t.get("consensus_data") or {}).get("leader_receipt")
                lr = lr[0] if isinstance(lr, list) and lr else lr
            except Exception:
                pass
            return {"status": st, "result_name": t.get("result_name"), "exec": t.get("txExecutionResultName"),
                    "to": t.get("to_address"), "contract_address": (t.get("data") or {}).get("contract_address"),
                    "leader_result": (lr or {}).get("result") if isinstance(lr, dict) else None,
                    "leader_execution_result": (lr or {}).get("execution_result") if isinstance(lr, dict) else None}
        time.sleep(every)


def ok_exec(c):
    return c.get("status") in ("ACCEPTED", "FINALIZED") and c.get("exec") == "FINISHED_WITH_RETURN"


def tx_step(name, send):
    """Send once (or reuse the stored hash), poll to a terminal status, store and return the summary."""
    s = STATE.setdefault(name, {})
    if "hash" not in s:
        try:
            h = send()
            h = h if isinstance(h, str) else "0x" + bytes(h).hex()
            s["hash"] = h
            s["sent"] = utc()
            save()
            event(name, kind="sent", hash=h)
        except Exception as e:
            s["send_error"] = f"{type(e).__name__}: {str(e)[:600]}"
            save()
            event(name, kind="send_error", error=s["send_error"])
            return s
    if "confirm" not in s:
        c = poll(s["hash"])
        s["confirm"] = c
        s["address"] = c.get("contract_address") or c.get("to")
        save()
        event(name, kind="confirmed", **c)
    return s


def read_step(name, fn):
    s = STATE.setdefault(name, {})
    if "value" in s or "error" in s:
        return s
    try:
        s["value"] = fn()
    except Exception as e:
        s["error"] = f"{type(e).__name__}: {str(e)[:600]}"
    save()
    event(name, kind="read", value=s.get("value"), error=s.get("error"))
    return s


def code(name):
    return open(os.path.join(ART, name), "rb").read()


def raw_greet(client, addr, method="greet", args=("Ada",)):
    """gen_call with the method under "method" (what GenVM's Python runner sends), via genlayer-py's encoders."""
    from genlayer_py.abi import calldata
    from genlayer_py.abi.transactions import serialize
    data = [calldata.encode({"method": method, "args": list(args)}), b"\x00"]
    out = rpc("gen_call", [{"type": "read", "to": addr, "from": client.local_account.address,
                            "data": serialize(data), "transaction_hash_variant": "latest-nonfinal"}], tag="raw")
    if out.get("error"):
        raise RuntimeError(json.dumps(out["error"])[:600])
    return calldata.decode(bytes.fromhex(out["result"].removeprefix("0x")))


def node(script, *args):
    env = dict(os.environ, NODE_PATH=os.path.join(NODE_DIR, "node_modules"), RCE2E_KEY=key())
    import shutil
    shutil.copy(os.path.join(HERE, script), os.path.join(NODE_DIR, script))  # ESM resolves packages from the script's folder
    p = subprocess.run(["node", os.path.join(NODE_DIR, script), *args], cwd=NODE_DIR, env=env, capture_output=True, text=True, timeout=900)
    return p.returncode, p.stdout[-4000:], p.stderr[-4000:]


def cli(*args, timeout=900):
    env = dict(os.environ, HOME=CLI_HOME, XDG_CONFIG_HOME=os.path.join(CLI_HOME, ".config"), NO_COLOR="1", FORCE_COLOR="0")
    p = subprocess.run([os.path.join(NODE_DIR, "node_modules/.bin/genlayer"), *args], cwd=CLI_HOME, env=env,
                       capture_output=True, text=True, timeout=timeout)
    return p.returncode, re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", p.stdout)[-6000:], re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", p.stderr)[-6000:]


def pty_run(cmd, env, cwd, password, timeout=900):
    """Run under a pseudo-terminal (the CLI prompts for the keystore password); answer password prompts only."""
    import pty
    import select
    import fcntl as _f
    import struct
    import termios
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(cwd)
        os.execvpe(cmd[0], cmd, env)
    # a pty starts at 0x0 columns; the CLI's spinner then loops forever clearing lines (seen in run 1)
    _f.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 200, 0, 0))
    buf, answered, t0 = b"", 0, time.monotonic()
    while True:
        if time.monotonic() - t0 > timeout:
            os.kill(pid, 9)
            break
        r, _, _ = select.select([fd], [], [], 1.0)
        if fd in r:
            try:
                chunk = os.read(fd, 65536)
            except OSError:
                break
            if not chunk:
                break
            buf += chunk
            tail = re.sub(rb"\x1b\[[0-9;?]*[A-Za-z]", b"", buf[-400:]).decode("utf-8", "replace")
            if re.search(r"password[^\n]*:\s*$", tail, re.I) and answered < 3:
                os.write(fd, (password + "\r").encode())
                answered += 1
                buf += b"\n"
    _, st = os.waitpid(pid, 0)
    text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", buf.decode("utf-8", "replace")).replace("\r", "")
    return os.waitstatus_to_exitcode(st), text, answered


def main():
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    acct = create_account(key())
    STATE.setdefault("sender", acct.address)
    save()
    client = create_client(chain=studionet, endpoint=f"{ARGS.proxy}/py/api", account=acct)
    fees = {}

    def fee():  # one plain estimate, reused (the estimate has no per-transaction input)
        if "f" not in fees:
            fees["f"] = client.estimate_transaction_fees()
        return fees["f"]

    def deploy(art, args=()):
        return lambda: client.deploy_contract(code=code(art) if art.endswith(".wasm") else open(art).read(), args=list(args), fees=fee())

    want = set(ARGS.only or [])
    run = lambda n: not want or n in want

    # NC1 first: the session is void if the known-good recipe fails
    if run("NC1"):
        d = tx_step("NC1_deploy", deploy(os.path.join(ROOT, "contracts/py/known_good.py"), ["world"]))
        if ok_exec(d.get("confirm", {})):
            w = tx_step("NC1_write", lambda: client.write_contract(address=d["address"], function_name="set_name", args=["rce2e"], fees=fee()))
            if ok_exec(w.get("confirm", {})):
                read_step("NC1_read", lambda: client.read_contract(address=d["address"], function_name="run", args=[]))

    if run("PY"):
        d = tx_step("PY_deploy_G", deploy("G.wasm"))
        if d.get("address"):
            read_step("PY_read_greet", lambda: client.read_contract(address=d["address"], function_name="greet", args=["Ada"]))
            read_step("PY_raw_greet", lambda: raw_greet(client, d["address"]))
            read_step("PY_code", lambda: rpc("gen_getContractCode", [d["address"]], tag="code"))

    if run("JS"):
        s = STATE.setdefault("JS_deploy_G", {})
        if "hash" not in s and "send_error" not in s:
            rc, out, err = node("js_route.mjs", "deploy", f"{ARGS.proxy}/js/api", os.path.join(ART, "G.wasm"))
            s.update({"rc": rc, "stdout": out, "stderr": err})
            m = re.search(r"HASH (0x[0-9a-fA-F]{64})", out)
            if m:
                s["hash"] = m.group(1)
            else:
                s["send_error"] = (err or out)[-600:]
            save()
            event("JS_deploy_G", kind="sent" if m else "send_error", rc=rc, hash=s.get("hash"), error=s.get("send_error"))
        d = tx_step("JS_deploy_G", lambda: None) if "hash" in s else s
        if d.get("address"):
            read_step("JS_read_greet", lambda: (lambda r: json.loads(r[1].strip().splitlines()[-1]) if r[0] == 0 else (_ for _ in ()).throw(RuntimeError(r[2][-600:])))(
                node("js_route.mjs", "read", f"{ARGS.proxy}/js/api", d["address"], "greet", "Ada")))
            read_step("JS_raw_greet", lambda: raw_greet(client, d["address"]))

    if run("CLI"):
        s = STATE.setdefault("CLI_deploy_G", {})
        if "import" not in s:
            os.makedirs(CLI_HOME, exist_ok=True)
            rc, out, err = cli("account", "import", "--name", "rce2e", "--private-key", key(), "--password", "rce2e-local-only", "--overwrite")
            s["import"] = {"rc": rc, "stdout": out.replace(key(), "<key>"), "stderr": err.replace(key(), "<key>")}
            rc, out, err = cli("network", "set", "studionet")
            s["network"] = {"rc": rc, "stdout": out, "stderr": err}
            save()
        if "rc" not in s:
            wasm = os.path.join(CLI_HOME, "hello-genlayer.wasm")
            open(wasm, "wb").write(code("G.wasm"))
            env = dict(os.environ, HOME=CLI_HOME, NO_COLOR="1", FORCE_COLOR="0")
            rc, out, answered = pty_run([os.path.join(NODE_DIR, "node_modules/.bin/genlayer"), "deploy", "--contract", wasm,
                                         "--rpc", f"{ARGS.proxy}/cli/api"], env, CLI_HOME, "rce2e-local-only")
            s.update({"rc": rc, "stdout": out[-6000:], "password_prompts": answered})
            hs = re.findall(r"0x[0-9a-fA-F]{64}", out)
            if hs:
                s["hash"] = hs[0]
            else:
                s["send_error"] = out[-600:]
            save()
            event("CLI_deploy_G", kind="sent" if hs else "send_error", rc=rc, hash=s.get("hash"), stdout=out[-800:])
        d = tx_step("CLI_deploy_G", lambda: None) if "hash" in s else s
        if d.get("address"):
            c = STATE.setdefault("CLI_call_greet", {})
            if "rc" not in c:
                env = dict(os.environ, HOME=CLI_HOME, NO_COLOR="1", FORCE_COLOR="0")
                rc, out, answered = pty_run([os.path.join(NODE_DIR, "node_modules/.bin/genlayer"), "call", d["address"], "greet",
                                             "--args", "Ada", "--rpc", f"{ARGS.proxy}/cli/api"], env, CLI_HOME, "rce2e-local-only")
                c.update({"rc": rc, "stdout": out[-6000:], "password_prompts": answered})
                save()
                event("CLI_call_greet", kind="read", rc=rc, stdout=out[-800:])
            read_step("CLI_raw_greet", lambda: raw_greet(client, d["address"]))
            read_step("CLI_code", lambda: rpc("gen_getContractCode", [d["address"]], tag="code"))

    if run("CLIP"):  # patched CLI (patches/), capture mode: the signed deploy is kept, never sent
        s = STATE.setdefault("CLIP_capture", {})
        if "rc" not in s:
            wasm = os.path.join(CLI_HOME, "hello-genlayer.wasm")
            open(wasm, "wb").write(code("G.wasm"))
            env = dict(os.environ, HOME=CLI_HOME, NO_COLOR="1", FORCE_COLOR="0")
            rc, out, answered = pty_run(["node", os.path.join(NODE_DIR, "node_modules/genlayer-patched/dist/index.js"), "deploy",
                                         "--contract", wasm, "--rpc", f"{ARGS.proxy}/cli-patched-capture/api"], env, CLI_HOME, "rce2e-local-only")
            s.update({"rc": rc, "stdout": out[-3000:], "password_prompts": answered})
            save()
            event("CLIP_capture", kind="captured", rc=rc, stdout=out[-600:])

    if run("K"):
        d = tx_step("K_deploy", deploy("K.wasm"))
        if d.get("address"):
            read_step("K_py_greet", lambda: client.read_contract(address=d["address"], function_name="greet", args=["Ada"]))
            read_step("K_js_greet", lambda: (lambda r: json.loads(r[1].strip().splitlines()[-1]) if r[0] == 0 else (_ for _ in ()).throw(RuntimeError(r[2][-600:])))(
                node("js_route.mjs", "read", f"{ARGS.proxy}/js/api", d["address"], "greet", "Ada")))

    if run("NC2"):
        tx_step("NC2_deploy_T", deploy("T.wasm"))

    if run("NC3"):
        d = tx_step("NC3_deploy_R", deploy("R.wasm"))
        if d.get("address"):
            read_step("NC3_raw_greet", lambda: raw_greet(client, d["address"]))

    if run("PC"):
        g = STATE.get("PY_deploy_G", {}).get("address")
        d = tx_step("PC_deploy", deploy(os.path.join(ROOT, "contracts/py/caller.py")))
        if d.get("address") and g:
            read_step("PC_greet_via", lambda: client.read_contract(address=d["address"], function_name="greet_via", args=[g, "Ada"]))

    if run("F"):
        d = tx_step("F_deploy", deploy("F.wasm"))
        if d.get("address"):
            read_step("F_float_bits", lambda: client.read_contract(address=d["address"], function_name="float_bits", args=["Ada"]))
            read_step("F_int_twin", lambda: client.read_contract(address=d["address"], function_name="int_twin", args=["Ada"]))

    for e in ("E1", "E2", "E3"):
        if run(e):
            tx_step(f"{e}_deploy", deploy(f"{e}.wasm"))

    for v in ("V2", "V1"):
        if run(v):
            d = tx_step(f"{v}_deploy", deploy(f"{v}.wasm"))
            if d.get("address") and ok_exec(d.get("confirm", {})):
                read_step(f"{v}_raw_greet", lambda: raw_greet(client, d["address"]))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--proxy", default="http://127.0.0.1:8547")
    ap.add_argument("--only", nargs="*")
    ARGS = ap.parse_args()
    main()
