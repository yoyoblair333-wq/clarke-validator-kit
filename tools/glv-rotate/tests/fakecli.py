"""Fake programs for the glv-rotate tests: genlayer, systemctl, journalctl, pgrep,
docker and the node's own genlayernode binary. They share one JSON "world" file
(path in $FAKE_WORLD) that stands in for the chain, the systemd unit and the disk.

Output formats copy the genlayer CLI 0.40.3 source (util.inspect results after
"Result:", `validator-info --json`, `epoch-info` text, `account list` lines), so
glv-rotate's parsers are tested against the same shapes."""
import json
import os
import re
import sys

FLAGS = {"--json", "--all", "--no-set-active", "--setup", "--overwrite", "--value", "-q"}


def load():
    with open(os.environ["FAKE_WORLD"]) as fh:
        return json.load(fh)


def save(w):
    with open(os.environ["FAKE_WORLD"], "w") as fh:
        json.dump(w, fh, indent=1)


def parse(argv):
    pos, opt, i = [], {}, 0
    while i < len(argv):
        a = argv[i]
        if a in FLAGS:
            opt[a] = True
        elif a.startswith("-") and i + 1 < len(argv):
            opt[a] = argv[i + 1]
            i += 1
        else:
            pos.append(a)
        i += 1
    return pos, opt


def die(msg, code=1):
    print("Error: " + msg)
    print("✖ failed")
    sys.exit(code)


def tx(w):
    w["txn"] = w.get("txn", 0) + 1
    return "0x" + ("%064x" % (0xabc000 + w["txn"]))


def config_operator(w):
    with open(w["config_path"]) as fh:
        m = re.search(r"operatorAddress:\s*'?(0x[0-9a-fA-F]{40})", fh.read())
    return m.group(1) if m else None


def check_pw(w, account, pw):
    if pw is None:
        die("Enter password to unlock account '%s': force closed the prompt" % account)
    if w["passwords"].get(account) != pw:
        die("invalid password")


def genlayer(argv):
    w = load()
    w["calls"].append(["genlayer"] + argv)
    save(w)
    if argv == ["--version"]:
        print(w.get("cli_version", "0.40.3"))
        return
    pos, opt = parse(argv)
    accts = w["accounts"]
    if pos[:2] == ["account", "list"]:
        print("")
        active = w.get("active", "owner")
        for name, addr in accts.items():
            mark = "*" if name == active else " "
            print(("%s %s %s %s" % (mark, name.ljust(16), addr, "(active)" if mark == "*" else "")).strip())
        print("")
        return
    if pos[:2] == ["account", "show"]:
        name = opt.get("--account")
        if name not in accts:
            die("Account '%s' not found." % name)
        bal = w["balances"].get(accts[name].lower(), 0)
        print("\nResult:\n{\n  name: '%s',\n  address: '%s',\n  balance: '%s GEN',\n"
              "  network: 'testnet-clarke',\n  chainId: 4221,\n  status: 'locked',\n"
              "  active: false\n}\n" % (name, accts[name], bal))
        return
    if pos[:2] == ["account", "create"]:
        name = opt["--name"]
        if name in accts:
            die("Account '%s' already exists" % name)
        if len(opt.get("--password", "")) < 8:
            die("password too short")
        addr = w["next_address"]
        accts[name] = addr
        w["passwords"][name] = opt["--password"]
        ks = os.path.join(os.environ["HOME"], ".genlayer", "keystores")
        os.makedirs(ks, exist_ok=True)
        with open(os.path.join(ks, name + ".json"), "w") as fh:
            json.dump({"address": addr[2:].lower(), "crypto": {"ciphertext": "00"}}, fh)
        save(w)
        print("Account created: %s" % addr)
        return
    if pos[:2] == ["account", "send"]:
        to, amount = pos[2], pos[3]
        name = opt.get("--account")
        check_pw(w, name, opt.get("--password"))
        if w["fail"].get("send"):
            die("insufficient funds")
        n = float(amount.lower().replace("gen", ""))
        src = accts[name].lower()
        w["balances"][src] = w["balances"].get(src, 0) - n
        w["balances"][to.lower()] = w["balances"].get(to.lower(), 0) + n
        save(w)
        print("\nResult:\n{ transactionHash: '%s', amount: '%s GEN' }" % (tx(w), n))
        save(w)
        return
    if pos[:1] == ["staking"]:
        return staking(w, pos[1], pos[2:], opt)
    die("fake genlayer does not know: %s" % argv)


def staking(w, cmd, pos, opt):
    chain = w["chain"]
    if cmd == "validator-info":
        if w["fail"].get("validator_info"):
            die("rpc error")
        out = {"validator": chain["validator"], "owner": chain["owner"],
               "operator": chain["operator"], "vStake": "42050 GEN",
               "banned": chain.get("banned", "Not banned"),
               "selfStakePendingDeposits": "None", "selfStakePendingWithdrawals": "None"}
        if chain.get("identity"):
            out["identity"] = chain["identity"]
        print(json.dumps(out, indent=2))
        return
    if cmd == "validators":
        rows = [{"address": chain["validator"], "operator": chain["operator"]}]
        rows += [{"address": "0x" + "9" * 40, "operator": op} for op in w.get("other_operators", [])]
        print(json.dumps({"count": len(rows), "validators": rows}, indent=2))
        return
    if cmd == "epoch-info":
        m = w.get("next_epoch_min", 600)
        if m is None:
            print("\n  Current Epoch: 0 (started 1h 0m ago)\n  Next Epoch:    N/A")
            return
        d, rest = divmod(m, 1440)
        h, mm = divmod(rest, 60)
        txt = ("%dd %dh %dm" % (d, h, mm)) if d else ("%dh %dm" % (h, mm))
        print("\n✔ Epoch info\n\n  Current Epoch: 3 (started 2h 0m ago)\n  Next Epoch:    in %s\n"
              "  Active Validators: 12" % txt)
        return
    if cmd == "initiate-operator-transfer":
        v, new = pos[0], pos[1]
        check_pw(w, opt.get("--account"), opt.get("--password"))
        check_pw(w, opt.get("--operator-account"), opt.get("--operator-password"))
        if w["accounts"].get(opt["--operator-account"], "").lower() != new.lower():
            die("--operator does not match the key in --operator-account")
        if w["fail"].get("initiate"):
            die("execution reverted: OperatorAlreadyUsed")
        chain["pending"] = new
        print("\nResult:\n{\n  transactionHash: '%s',\n  validator: '%s',\n  pendingOperator: '%s'\n}"
              % (tx(w), v, new))
        save(w)
        return
    if cmd == "complete-operator-transfer":
        check_pw(w, opt.get("--account"), opt.get("--password"))
        if w["fail"].get("complete") or not chain.get("pending"):
            die("execution reverted: OperatorTransferDelayNotElapsed")
        chain["operator"], chain["pending"] = chain["pending"], None
        print("\nResult:\n{ transactionHash: '%s', validator: '%s' }" % (tx(w), pos[0]))
        save(w)
        return
    if cmd == "set-identity":
        check_pw(w, opt.get("--account"), opt.get("--password"))
        keys = {"--moniker": "moniker", "--logo-uri": "logoUri", "--website": "website",
                "--description": "description", "--email": "email", "--twitter": "twitter",
                "--telegram": "telegram", "--github": "github"}
        chain["identity"] = {v: opt[k] for k, v in keys.items() if k in opt}
        print("\nResult:\n{ transactionHash: '%s' }" % tx(w))
        save(w)
        return
    die("fake staking does not know %s" % cmd)


def systemctl(argv):
    w = load()
    w["calls"].append(["systemctl"] + argv)
    verb = argv[0]
    if verb == "is-active":
        print(w["service"])
        save(w)
        sys.exit(0 if w["service"] == "active" else 3)
    if verb == "show":
        print(w["nrestarts"])
    elif verb == "stop":
        if w["fail"].get("stop"):
            save(w)
            print("Job for genlayer-node.service canceled.")
            sys.exit(1)
        w["service"], w["procs"] = "inactive", 0
    elif verb == "start":
        if w["fail"].get("start"):
            w["service"] = "failed"
            save(w)
            print("Job for genlayer-node.service failed.")
            sys.exit(1)
        w["service"], w["procs"] = "active", 1
        op = config_operator(w)
        w["running_operator"] = op
        if w.get("crash_loop"):
            w["nrestarts"] += 3
        elif op and op.lower() == w["chain"]["operator"].lower() and w.get("signs", True):
            w["nonces"][op.lower()] = w["nonces"].get(op.lower(), 0) + 2
        if w.get("rogue_old"):
            old = w["rogue_old"].lower()
            w["nonces"][old] = w["nonces"].get(old, 0) + 1
    save(w)


def journalctl(argv):
    w = load()
    w["calls"].append(["journalctl"] + argv)
    save(w)
    for line in w.get("journal", []):
        print(line)


def pgrep(argv):
    w = load()
    w["calls"].append(["pgrep"] + argv)
    save(w)
    print(w["procs"])
    sys.exit(0 if w["procs"] else 1)


def docker(argv):
    w = load()
    w["calls"].append(["docker"] + argv)
    save(w)
    out = w.get("docker_ps", "")
    if out:
        print(out)


def genlayernode(argv):
    w = load()
    w["calls"].append(["genlayernode"] + argv)
    save(w)
    pos, opt = parse(argv)
    if pos[:2] != ["account", "import"]:
        die("fake genlayernode does not know %s" % argv)
    if "--setup" not in opt or "-c" not in opt:
        die("missing flags")
    if opt.get("--password") != w["node_password"]:
        die("could not decrypt node keystore: wrong password")
    name = os.path.basename(opt["--path"])[:-5]
    if w["passwords"].get(name) != opt.get("--passphrase"):
        die("could not decrypt source keystore")
    if w["fail"].get("import"):
        die("import failed")
    addr = w["accounts"][name][2:].lower()
    with open(os.path.join(w["keystore_dir"], "UTC--2026-12-03--" + addr), "w") as fh:
        fh.write("{}")
    print("Account imported: 0x%s" % addr)


def main(prog):
    {"genlayer": genlayer, "systemctl": systemctl, "journalctl": journalctl,
     "pgrep": pgrep, "docker": docker, "genlayernode": genlayernode}[prog](sys.argv[1:])
