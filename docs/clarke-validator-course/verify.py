#!/usr/bin/env python3
"""Check the course against its pinned sources. Standard library only.

    python3 verify.py                  # every check, using the snapshots in sources/
    python3 verify.py --no-tests       # skip running tests/test_course_check.py
    python3 verify.py --cli DIR --docs DIR --patchelf DIR --dashboard DIR --openssh DIR
                                       # also rebuild the snapshots from checkouts at the pinned
                                       # versions (see SOURCES.md) and confirm they still match
    python3 verify.py --write-sources --cli DIR --docs DIR --patchelf DIR --dashboard DIR --openssh DIR
                                       # (re)write sources/*.json from those checkouts, and
                                       # sources/local-help.json from this machine's --help

What it checks:
  * every command line in the course's bash and PowerShell blocks:
      - `genlayer ...`: the command exists in the CLI at v0.40.3, every flag belongs to it and
        every required flag is given;
      - the kit's own scripts (install.sh, /root/*.sh, course-check.sh, glv-doctor): the file
        exists and the arguments and options are ones it takes;
      - `genlayernode` and GenVM commands: quoted from the pinned docs;
      - every other program: each flag and subcommand appears with that program on one line of
        the kit's own scripts and runbooks, of the pinned docs, or of the pinned patchelf and
        scp manuals. Five common flags no pinned text covers (nproc, readlink -f, stat -c, rm -r,
        apt-get remove) are checked against `--help` lines recorded on Ubuntu 24.04 in
        sources/local-help.json. Run with -v to see the source line used for each check.
  * every quoted fact the course relies on is in the snapshot of its source;
  * each module has its sections, one exercise, a self-check ending in `=> Module N: PASS` and
    three quiz questions with three answers; the time boxes add up to 240 minutes everywhere;
  * every pitfall the course promises to cover is covered;
  * every glv-doctor id in course-check.sh exists in glv-doctor;
  * no forbidden words, IP addresses, full addresses or key-like strings in the course;
  * the negative-control tests pass; MANIFEST.sha256 matches.
Prints "N/N checks passed". Exit code 0 only if every check passes.
"""
import argparse
import glob
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(os.path.dirname(HERE))
SRC = os.path.join(HERE, "sources")

CLI_PIN = {"repo": "genlayerlabs/genlayer-cli", "tag": "v0.40.3",
           "commit": "ed27b718dd8053eb2c4a89545e3d6d84fb5ff705"}
DOCS_PIN = {"repo": "genlayerlabs/genlayer-docs", "commit": "a171ba9e26f3210f72cc38c4e4e29db06c4fd519"}
PATCHELF_PIN = {"repo": "NixOS/patchelf", "tag": "0.18.0", "commit": "99c24238981b7b1084313aca8f5c493bb46f302c"}
OPENSSH_PIN = {"repo": "openssh/openssh-portable", "tag": "V_9_6_P1", "commit": "8241b9c0529228b4b86d88b1a6076fb9f97e4a99"}
DASH_PIN = {"repo": "yoyoblair333-wq/clarke-network-dashboard", "commit": "af34a46"}

V = "pages/validators/"
DOC_QUOTES = [
    ("cli-install", V + "setup-guide.mdx", "npm install -g genlayer@latest"),
    ("cli-version", V + "setup-guide.mdx", "genlayer --version"),
    ("cli-min", V + "setup-guide.mdx", "Install v0.40.1 or later"),
    ("node-js", V + "setup-guide.mdx", "**Node.js** (v20 or higher; Node.js 22 for a fresh installation)"),
    ("genvm-setup", V + "setup-guide.mdx", "python3 ./opt/genvm/current/bin/setup.py"),
    ("genvm-setup-where", V + "setup-guide.mdx", "Run it in the final install location, and run it again if you move the installation later"),
    ("genvm-modules-version", V + "setup-guide.mdx", "Runs `--version` on `genvm-modules`"),
    ("node-doctor", V + "setup-guide.mdx", "./bin/genlayernode doctor"),
    ("musl", V + "system-requirements.mdx", "sudo apt-get install -y musl"),
    ("patchelf", V + "system-requirements.mdx", "sudo apt-get install -y patchelf"),
    ("musl-path", V + "system-requirements.mdx", "| AMD64 (`x86_64`) | `/lib/ld-musl-x86_64.so.1` |"),
    ("clarke-version", V + "setup-guide.mdx", "Clarke needs node v0.6.1 or later."),
    ("clarke-select", V + "setup-guide.mdx", "`consensus.consensusaddress` and the manifest select Clarke"),
    ("clarke-network", V + "setup-guide.mdx", 'network: "clarke" # Network name for logs, metrics, the ops API and doctor messages.'),
    ("clarke-manifest", V + "setup-guide.mdx", "curl -fsSL https://docs.genlayer.com/validators/clarke.protocol-manifest.json -o configs/node/protocol-manifest.json"),
    ("rpc-key-where", V + "setup-guide.mdx", "Never put it in the RPC or WebSocket URLs, or anywhere in `config.yaml`."),
    ("rpc-key-header", V + "setup-guide.mdx", "The node sends it as `X-AccessKey`."),
    ("rpc-key-site", V + "setup-guide.mdx", "Create a key at [app.conduit.xyz/rpc-keys]"),
    ("rpc-key-ws", V + "setup-guide.mdx", "The WebSocket requires a key"),
    ("node-password", V + "setup-guide.mdx", "The account commands read the node's keystore password from `GENLAYERNODE_PASSWORD`."),
    ("keystore-install", V + "setup-guide.mdx", "install -m 600 /path/to/operator-keystore.json ./data/node/keystore/operator.json"),
    ("owner-off-server", V + "setup-guide.mdx", "the owner key never touches your server"),
    ("llm-openrouter", V + "setup-guide.mdx", "export OPENROUTERKEY="),
    ("req-cpu", V + "setup-guide.mdx", "| **CPU** | 8-core (AMD64 only) |"),
    ("req-ram", V + "setup-guide.mdx", "| **Memory** | 16 GB RAM |"),
    ("req-disk", V + "setup-guide.mdx", "| **Disk** | 128 GB SSD/NVMe (excluding swap) |"),
    ("req-swap", V + "system-requirements.mdx", "**Recommended:** 128 GB of swap, in addition to the recommended RAM"),
    ("req-arm", V + "system-requirements.mdx", "`ARM64` is not supported at this time"),
    ("epoch0-min", V + "epoch-zero.mdx", "The validator join path only checks the minimum `if epoch > 0`."),
    ("epoch2-min", V + "epoch-zero.mdx", "only validators **at or above the minimum** are included"),
    ("mon-up", V + "monitoring.mdx", "docker compose --profile monitoring up -d"),
    ("mon-metrics", V + "monitoring.mdx", "curl -s http://localhost:9153/metrics | grep genlayer_node_"),
    ("mon-central", V + "monitoring.mdx", "`CENTRAL_MONITORING_URL` — Prometheus remote write URL"),
    ("mon-endpoint", V + "monitoring.mdx", "NODE_METRICS_ENDPOINT=host.docker.internal:9153"),
    ("mon-alloy-name", V + "monitoring.mdx", "container_name: genlayer-node-alloy"),
    ("mon-alloy-ui", V + "monitoring.mdx", '"12345:12345"  # Alloy UI for debugging'),
]
CLI_QUOTES = [
    ("join-proof", "src/commands/staking/validatorJoin.ts", "must match a local CLI account so its proof of possession can be signed"),
    ("epoch0-join", "src/lib/actions/BaseAction.ts", "Epoch 0: minimum self-stake not enforced yet."),
    ("force-after-0", "src/lib/actions/BaseAction.ts", "pass --force to proceed anyway"),
    ("epoch0-info", "src/commands/staking/stakingInfo.ts", "toward stake immediately; no validator is active until epoch 0 ends."),
    ("label-self", "src/commands/staking/stakingInfo.ts", 'label("Self (vStake):")'),
    ("label-banned", "src/commands/staking/stakingInfo.ts", 'label("Banned:")'),
    ("not-banned", "src/commands/staking/stakingInfo.ts", '"Not banned"'),
    ("label-operator", "src/commands/staking/stakingInfo.ts", 'label("Operator:")'),
    ("label-epoch", "src/commands/staking/stakingInfo.ts", "Current Epoch: ${info.currentEpoch}"),
    ("label-min", "src/commands/staking/stakingInfo.ts", "Validator Min Stake:  ${info.validatorMinStake}"),
    ("json-out", "src/commands/staking/stakingInfo.ts", "console.log(JSON.stringify(result, null, 2));"),
    ("keystore-dir", "src/lib/config/ConfigFileManager.ts", 'this.keystoresPath = path.resolve(this.folderPath, "keystores");'),
    ("keystore-file", "src/lib/config/ConfigFileManager.ts", "return path.resolve(this.keystoresPath, `${name}.json`);"),
    ("home-chmod", "src/lib/config/ConfigFileManager.ts", "fs.chmodSync(this.keystoresPath, 0o700);"),
    ("set-active", "src/commands/account/index.ts", '.option("--no-set-active", "Do not set as active account")'),
    ("list-line", "src/commands/account/list.ts", "${marker} ${account.name.padEnd(16)} ${account.address}"),
]
PATCHELF_QUOTES = [   # (id, file, text, program, flag): a manual entry for that program's flag
    ("print-interp", "patchelf.1", ".IP --print-interpreter", "patchelf", "--print-interpreter"),
    ("set-interp", "patchelf.1", '.IP "--set-interpreter INTERPRETER"', "patchelf", "--set-interpreter"),
]
OPENSSH_QUOTES = [
    ("scp-i", "scp.1", ".It Fl i Ar identity_file", "scp", "-i"),
    ("scp-r", "scp.1", ".It Fl r", "scp", "-r"),
]
DASH_QUOTES = [
    ("watch-param", "src/app.js", "params.get('watch') || '').split(',')"),
    ("watch-match", "src/app.js", "watched: watch.has(a) || (st.owner && watch.has(st.owner.toLowerCase())) || (st.operator && watch.has(st.operator.toLowerCase()))"),
    ("watch-tag", "src/app.js", "<span class=\"tag\">watching</span>"),
    ("guide-title", "src/pages/guide.html", "Run a GenLayer Clarke validator from zero"),
    ("guide-46h", "src/pages/guide.html", "about 46 hours"),
]

# Kit files whose lines may justify a system command (not this course's own files).
KIT_CORPUS = ["install.sh", "scripts/*.sh", "failover/*.sh", "systemd/*.service", "docker-compose.yaml",
              "README.md", "docs/TROUBLESHOOTING.md", "docs/FAQ.md", "docs/OPERATIONS.md",
              "tools/glv-doctor/glv_doctor.py", "tools/glv-doctor/README.md",
              "tools/monitoring-pack/RUNBOOK.md", "tools/chaos/README.md"]
LOCAL_HELP_TOOLS = [("nproc", ""), ("readlink", "-f"), ("stat", "-c"), ("rm", "-r"), ("apt-get", "remove")]
BUILTINS = {"cd": set(), "echo": set(), "set": {"-a", "+a"}, ".": set()}
MULTI = {"systemctl", "docker", "ufw", "git", "npm", "apt-get", "journalctl"}   # first word = subcommand
LOCAL_PATH = "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"

MODULES = [
    (1, "01-addresses.md", 15), (2, "02-server-and-firewall.md", 30), (3, "03-cli-and-wallets.md", 25),
    (4, "04-registration.md", 25), (5, "05-install-with-the-kit.md", 40), (6, "06-keys-and-secrets.md", 25),
    (7, "07-start-logs-dashboard.md", 35), (8, "08-self-healing-and-alerts.md", 45),
]
PITFALLS = [
    ("stale GenVM path", ["genvm interpreter path is stale", "real versioned folder"]),
    ("patchelf", ["patchelf is not on PATH", "apt-get install -y patchelf"]),
    ("webdriver hang and its watchdog", ["WEBDRIVER_UNAVAILABLE", "webdriver-watchdog.sh", "about 46 hours"]),
    ("RPC 401 and Conduit key", ["401 Unauthorized", "GENLAYERNODE_ROLLUP_GENLAYERCHAINRPCKEY", "provider: conduit"]),
    ("locked-keystore deposit", ["silently does nothing", '--password "$(cat /root/owner-password.txt)"']),
    ("epoch 0 small-stake join", ["epoch 0", "--amount 50gen", "not enforced"]),
    ("42,000 GEN activation", ["42,000 GEN", "no validator becomes active until epoch 0 ends"]),
    ("owner wallet linked in the Portal", ["Manage wallets → Add wallet", "owner"]),
    ("Alloy monitoring and the ufw rule for 9153", ["docker compose --profile monitoring up -d alloy",
                                                     "ufw allow from 172.16.0.0/12 to any port 9153 proto tcp"]),
    ("LLM key", ["bash /root/setllm.sh", "OPENROUTERKEY", "./bin/genlayernode doctor"]),
    ("keystore plus password backup", ["no seed phrase", "keystores", "not in the same place as the files"]),
    ("dashboard ?watch=", ["?watch=<VALIDATOR_WALLET>"]),
]
# Words this course must not contain, stored as sha256 prefixes of the lowercase word or phrase.
FORBIDDEN = {"32e83e92d45d71f6", "c857d09db23e6822", "d4f0bc5a29de06b5", "8c70b25cbbbe8e79",
             "a39a7ffad4a3013f", "eea82f53ecaed277", "8316b399af662089", "c70eca6b0f88f44d",
             "053ea4804ef1bb33", "60965168ce762e94", "7023691fe4775860", "3ea125d0bff386e6"}
ALLOWED_IPS = {"127.0.0.1", "172.16.0.0", "0.0.0.0"}

results = []


def record(name, ok, detail=""):
    results.append((name, bool(ok), detail))


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def course_files(ext=None):
    out = []
    for dp, dn, fn in os.walk(HERE):
        dn[:] = [d for d in dn if d != "__pycache__"]
        for n in fn:
            if ext is None or n.endswith(ext):
                out.append(os.path.join(dp, n))
    return sorted(out)


def course_docs():
    return [os.path.join(HERE, "modules", m[1]) for m in MODULES] + \
           [os.path.join(HERE, n) for n in ("LAB.md", "README.md", "ANSWERS.md", "PREREG.md", "SOURCES.md")]


# ------------------------------------------------------------------ sources

def find_quotes(base, specs):
    out = []
    for spec in specs:
        qid, rel, text = spec[:3]
        lines = read(os.path.join(base, rel)).splitlines()
        hit = next((i + 1 for i, l in enumerate(lines) if text in l), None)
        q = {"id": qid, "file": rel, "line": hit, "text": text}
        if len(spec) == 5:
            q["program"], q["flag"] = spec[3], spec[4]
        out.append(q)
    return out


def local_help(tools):
    """For tools no pinned text covers: the line of this machine's `--help` naming the flag."""
    out = []
    for prog, flag in tools:
        exe = shutil.which(prog, path=LOCAL_PATH)
        h = subprocess.run([exe, "--help"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
        ver = subprocess.run([exe, "--version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True).stdout.splitlines()[0]
        line = next((l.strip() for l in h.splitlines()
                     if not flag or re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(flag), l)), "")
        out.append({"program": prog, "flag": flag, "version": ver, "help_line": line})
    return out


def parse_cli(base):
    """{"group sub": {"options": [...], "required": [...]}} from src/commands/*/index.ts."""
    table = {}
    for f in sorted(glob.glob(os.path.join(base, "src/commands/*/index.ts"))):
        text = read(f)
        group, cur = None, None
        for m in re.finditer(r'\.(command|option|requiredOption)\(\s*"([^"]+)"', text):
            kind, arg = m.group(1), m.group(2)
            if kind == "command":
                name = arg.split()[0]
                if group is None:
                    group, cur = name, None
                    continue
                cur = "%s %s" % (group, name)
                table.setdefault(cur, {"options": [], "required": []})
            elif cur:
                flags = [t for t in re.split(r"[ ,]+", arg) if t.startswith("-")]
                for fl in flags:
                    table[cur]["options"].append(fl)
                    if kind == "requiredOption":
                        table[cur]["required"].append(fl)
    root = read(os.path.join(base, "src/index.ts"))
    return {"pin": CLI_PIN, "global": ["--version", "--help", "-V", "-h"] if "program.version(" in root else ["--help", "-h"],
            "commands": table}


def build_sources(a):
    snaps = {}
    if a.cli:
        snaps["cli-v0.40.3.json"] = dict(parse_cli(a.cli), quotes=find_quotes(a.cli, CLI_QUOTES))
    if a.docs:
        snaps["docs-a171ba9.json"] = {"pin": DOCS_PIN, "quotes": find_quotes(a.docs, DOC_QUOTES)}
    if a.patchelf:
        snaps["patchelf-0.18.0.json"] = {"pin": PATCHELF_PIN, "quotes": find_quotes(a.patchelf, PATCHELF_QUOTES)}
    if a.dashboard:
        snaps["dashboard-af34a46.json"] = {"pin": DASH_PIN, "quotes": find_quotes(a.dashboard, DASH_QUOTES)}
    if a.openssh:
        snaps["openssh-9.6p1.json"] = {"pin": OPENSSH_PIN, "quotes": find_quotes(a.openssh, OPENSSH_QUOTES)}
    if a.write_sources:
        snaps["local-help.json"] = {"note": "lines from `--help` on Ubuntu 24.04 for flags no pinned text covers",
                                    "tools": local_help(LOCAL_HELP_TOOLS)}
    return snaps


def load(name):
    return json.loads(read(os.path.join(SRC, name)))


# ------------------------------------------------------------------ command extraction

def blocks(path):
    for m in re.finditer(r"```(bash|powershell)\n(.*?)```", read(path), re.S):
        joined = m.group(2).replace("\\\n", " ")
        for line in joined.splitlines():
            if line.strip() and not line.strip().startswith("#"):
                yield m.group(1), line.strip()


def simple_commands(line, lang):
    """Split a shell line into simple commands (token lists), placeholders replaced."""
    line = re.sub(r"<[A-Za-z_ -]+>", "PLACEHOLDER", line)
    lx = shlex.shlex(line, posix=True, punctuation_chars=";&|()<>")
    lx.whitespace_split = True
    lx.commenters = "#"
    try:
        toks = list(lx)
    except ValueError as e:
        return None, str(e)
    cmds, cur, skip = [], [], False
    for t in toks:
        if skip:
            skip = False
            continue
        if t in (";", "&&", "||", "|", "(", ")", "&"):
            if cur:
                cmds.append(cur)
            cur = []
        elif t in (">", ">>", "<", "2>"):
            skip = True
        else:
            cur.append(t)
    if cur:
        cmds.append(cur)
    out = []
    for c in cmds:
        while c and (c[0] == "sudo" or re.match(r"^[A-Z_][A-Z0-9_]*=", c[0])):
            c = c[1:]
        if c:
            out.append(c)
        if lang == "bash":
            for tok in c:
                for sub in re.findall(r"\$\(([^)]*)\)", tok):
                    out.extend(simple_commands(sub, lang)[0] or [])
    return out, ""


# ------------------------------------------------------------------ justifying commands

def kit_corpus():
    lines = []
    for pat in KIT_CORPUS:
        for f in sorted(glob.glob(os.path.join(KIT, pat))):
            for i, l in enumerate(read(f).splitlines()):
                lines.append(("%s:%d" % (os.path.relpath(f, KIT), i + 1), l))
    for snap in ("docs-a171ba9.json", "patchelf-0.18.0.json", "openssh-9.6p1.json"):
        s = load(snap)
        for q in s["quotes"]:
            where = "%s %s:%s" % (s["pin"]["repo"], q["file"], q["line"])
            if not q["line"]:
                continue
            text = "%s %s" % (q["program"], q["flag"]) if "program" in q else q["text"]
            lines.append((where, text))
    for t in load("local-help.json")["tools"]:
        if t["help_line"] or not t["flag"]:
            lines.append(("%s --help (%s): %s" % (t["program"], t["version"], t["help_line"]),
                          "%s %s" % (t["program"], t["flag"])))
    return lines


CORPUS = None
LOCAL_FALLBACKS = []


def justify(prog, token):
    """Where `prog ... token` appears in the kit or the pinned sources, else the tool's --help."""
    global CORPUS
    if CORPUS is None:
        CORPUS = kit_corpus()
    pq = re.escape(prog)
    tq = re.escape(token)
    rx = re.compile(r"(?<![\w./-])%s\b[^\n]*?(?<![\w-])%s(?![\w-])" % (pq, tq)) if token else \
        re.compile(r"(?<![\w./-])%s(?![\w-])" % pq)
    for where, line in CORPUS:
        if rx.search(line) or (token and re.search(r'"%s",[^\n]*"%s"' % (pq, tq), line)):
            return True, where
    exe = shutil.which(prog, path=LOCAL_PATH)
    if not exe:
        return False, "not in the kit or the pinned sources, and %s is not installed here" % prog
    try:
        h = subprocess.run([exe, "--help"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        h = ""
    if not token or re.search(r"(?<![\w-])%s(?![\w-])" % tq, h):
        LOCAL_FALLBACKS.append("%s %s" % (prog, token))
        return True, "local `%s --help`" % prog
    return False, "not in the kit, the pinned sources or `%s --help`" % prog


def check_genlayer(cmd, cli, where):
    args = cmd[1:]
    if args and args[0].startswith("-"):
        for t in args:
            record("%s: genlayer %s is a global option" % (where, t), t in cli["global"])
        return
    key = " ".join(args[:2])
    spec = cli["commands"].get(key)
    record("%s: `genlayer %s` exists in CLI v0.40.3" % (where, key), spec is not None)
    if not spec:
        return
    given = [t.split("=")[0] for t in args[2:] if t.startswith("--")]
    for fl in given:
        record("%s: `genlayer %s %s` is a flag of that command" % (where, key, fl), fl in spec["options"])
    for req in spec["required"]:
        record("%s: `genlayer %s` gives its required %s" % (where, key, req), req in given)


def course_check_options():
    src = read(os.path.join(HERE, "course-check.sh"))
    return set(re.findall(r"^\s*(--[a-z-]+)(?:\|-[a-z])?(?:=\*)?\)", src, re.M))


def check_kit_script(cmd, where):
    prog = cmd[0]
    script = cmd[1] if prog in ("bash", "python3") and len(cmd) > 1 else prog
    rest = cmd[2:] if prog in ("bash", "python3") else cmd[1:]
    base = os.path.basename(script)
    if base == "course-check.sh":
        opts = course_check_options()
        flags = [t for t in rest if t.startswith("--")]
        record("%s: course-check.sh %s" % (where, " ".join(rest) or "(no options)"),
               all(f in opts for f in flags) and all(re.fullmatch(r"[1-8](,[1-8])*", t) for t in rest if not t.startswith("-")),
               "known options: " + ", ".join(sorted(opts)))
    elif base == "install.sh":
        src = read(os.path.join(KIT, "install.sh"))
        record("%s: install.sh takes <VALIDATOR_WALLET> <OPERATOR_ADDRESS>" % where,
               len(rest) == 2 and 'V="$1"; OP="$2"' in src)
    elif script.startswith("/root/") and base.endswith(".sh"):
        exists = os.path.isfile(os.path.join(KIT, "scripts", base))
        copied = 'install -m 700 "$KIT"/scripts/*.sh /root/' in read(os.path.join(KIT, "install.sh"))
        ok = exists and copied
        if base == "import-operator.sh":
            ok = ok and len(rest) == 1 and "${1:?" in read(os.path.join(KIT, "scripts", base))
        record("%s: %s is a kit script that install.sh puts in /root" % (where, script), ok)
    elif base == "glv_doctor.py":
        record("%s: %s exists in the kit" % (where, script), os.path.isfile(os.path.join(KIT, script)))
    elif base == "setup.py":
        record("%s: GenVM setup.py path matches install.sh and the docs" % where,
               'python3 "/opt/genlayer/${ver}/opt/genvm/current/bin/setup.py"' in read(os.path.join(KIT, "install.sh"))
               and script == "/opt/genlayer/v0.6.1/opt/genvm/current/bin/setup.py")
    else:
        return False
    return True


def check_command(cmd, cli, where):
    prog = cmd[0]
    if prog == "genlayer":
        return check_genlayer(cmd, cli, where)
    if prog in ("bash", "python3") and len(cmd) > 1 or prog.endswith(".sh"):
        if check_kit_script(cmd, where):
            return
    if prog == "./bin/genlayernode":
        docs = {q["id"]: q for q in load("docs-a171ba9.json")["quotes"]}
        record("%s: ./bin/genlayernode %s is in the pinned docs" % (where, " ".join(cmd[1:])),
               cmd[1:] == ["doctor"] and docs["node-doctor"]["line"])
        return
    if prog.endswith("/genvm-modules"):
        docs = {q["id"]: q for q in load("docs-a171ba9.json")["quotes"]}
        record("%s: genvm-modules --version is in the pinned docs" % where,
               cmd[1:] == ["--version"] and docs["genvm-modules-version"]["line"])
        return
    if prog == "git" and cmd[1:2] == ["clone"]:
        record("%s: git clone of the kit matches the kit README" % where,
               "git clone %s" % cmd[2] in read(os.path.join(KIT, "README.md")))
        return
    if prog in BUILTINS:
        bad = [t for t in cmd[1:] if t.startswith(("-", "+")) and t not in BUILTINS[prog]]
        record("%s: shell builtin %s %s" % (where, prog, " ".join(t for t in cmd[1:] if t.startswith(("-", "+")))),
               not bad)
        return
    tokens = []
    if prog in MULTI and len(cmd) > 1 and not cmd[1].startswith("-"):
        tokens.append(cmd[1])
    tokens += [t.split("=")[0] for t in cmd[1:] if re.match(r"^--?[A-Za-z]", t)]
    if prog in ("chmod",):
        tokens += [t for t in cmd[1:] if re.fullmatch(r"[0-7]{3}", t)]
    if not tokens:
        ok, src = justify(prog, "")
        record("%s: %s" % (where, prog), ok, src)
    for t in tokens:
        ok, src = justify(prog, t)
        record("%s: %s %s" % (where, prog, t), ok, src)


def check_commands(cli):
    seen = set()
    for path in course_docs():
        for lang, line in blocks(path):
            cmds, err = simple_commands(line, lang)
            where = os.path.relpath(path, HERE)
            if cmds is None:
                record("%s: parse `%s`" % (where, line), False, err)
                continue
            for c in cmds:
                key = tuple(c)
                if key in seen:
                    continue
                seen.add(key)
                check_command(c, cli, where)


# ------------------------------------------------------------------ structure

def check_structure():
    readme, prereg, answers = (read(os.path.join(HERE, n)) for n in ("README.md", "PREREG.md", "ANSWERS.md"))
    total = 0
    for n, fname, mins in MODULES:
        p = os.path.join(HERE, "modules", fname)
        t = read(p)
        total += mins
        record("module %d: file %s exists" % (n, fname), os.path.isfile(p))
        record("module %d: time box %d minutes in the module" % (n, mins), "**Time box: %d minutes.**" % mins in t)
        record("module %d: %d min in README" % (n, mins), re.search(r"\| %d \| \[[^\]]+\]\(modules/%s\) \| %d min \|" % (n, re.escape(fname), mins), readme))
        record("module %d: %d min in PREREG" % (n, mins), re.search(r"\| %d \| [^|]+\| %d \|" % (n, mins), prereg))
        for sec in ("## Goal", "## Why it matters", "## Steps", "## Exercise", "## Self-check", "## Quiz"):
            record("module %d: has section %s" % (n, sec), ("\n%s\n" % sec) in t)
        ex = t.split("## Exercise", 1)[1].split("## Self-check", 1)[0]
        record("module %d: exercise states an expected result" % n, "**Expected result:**" in ex)
        sc = t.split("## Self-check", 1)[1].split("## Quiz", 1)[0]
        record("module %d: self-check runs course-check.sh --module %d" % (n, n),
               "sudo bash course-check.sh --module %d" % n in sc)
        record("module %d: self-check expects `=> Module %d: PASS`" % (n, n), "=> Module %d: PASS" % n in sc)
        quiz = t.split("## Quiz", 1)[1]
        qs = re.findall(r"^(\d)\. ", quiz.split("Answers:", 1)[0], re.M)
        record("module %d: three quiz questions" % n, qs == ["1", "2", "3"], str(qs))
        ans = answers.split("## Module %d\n" % n, 1)[1].split("\n## ", 1)[0] if "## Module %d\n" % n in answers else ""
        record("module %d: three answers in ANSWERS.md" % n, re.findall(r"^(\d)\. ", ans, re.M) == ["1", "2", "3"])
        record("module %d: links its answers" % n, "../ANSWERS.md#module-%d" % n in t)
    record("time boxes add up to 240 minutes", total == 240, str(total))
    record("PREREG says 240 minutes", "(240 minutes in all)" in prereg)
    lab = read(os.path.join(HERE, "LAB.md"))
    drills = re.findall(r"^## Drill (\d)\. ", lab, re.M)
    record("LAB has drills 1 to 8", drills == [str(i) for i in range(1, 9)], str(drills))
    for d in range(1, 8):
        record("LAB drill %d maps to troubleshooting entry %d" % (d, d),
               re.search(r"^## %d\. " % d, read(os.path.join(KIT, "docs", "TROUBLESHOOTING.md")), re.M))


def check_pitfalls():
    text = "\n".join(read(p) for p in course_docs() if not p.endswith(("PREREG.md", "SOURCES.md")))
    for name, needles in PITFALLS:
        missing = [n for n in needles if n not in text]
        record("pitfall covered: %s" % name, not missing, "missing: %s" % missing if missing else "")


def check_quotes(snapname, rebuilt=None):
    snap = load(snapname)
    for q in snap["quotes"]:
        record("%s quote %s found (%s:%s)" % (snap["pin"]["repo"], q["id"], q["file"], q["line"]), q["line"])
    if rebuilt is not None:
        record("%s snapshot matches a fresh checkout" % snapname, rebuilt == snap)


def check_script():
    src = read(os.path.join(HERE, "course-check.sh"))
    real = set(re.findall(r'Result\("([a-z_.]+)"', read(os.path.join(KIT, "tools/glv-doctor/glv_doctor.py"))))
    used = re.findall(r"^\s*doc ([a-z_.]+) (required|advisory)$", src, re.M)
    record("course-check.sh reuses 22 glv-doctor checks", len(used) == 22, str(len(used)))
    for cid, _ in used:
        record("glv-doctor has check %s" % cid, cid in real)
    prereg = read(os.path.join(HERE, "PREREG.md"))
    for cid, _ in used:
        record("PREREG lists glv-doctor check %s" % cid, "`%s`" % cid in prereg)
    readme = read(os.path.join(HERE, "README.md"))
    for opt in sorted(course_check_options() - {"--version", "--help"}):
        record("README documents course-check.sh %s" % opt, "`%s" % opt in readme)


def check_hygiene():
    for p in course_files():
        if p.endswith(("MANIFEST.sha256",)) or "/sources/" in p:
            continue
        rel = os.path.relpath(p, HERE)
        t = read(p)
        words = re.findall(r"[a-z]+(?:-[a-z]+)?", t.lower())
        grams = words + ["%s %s" % pair for pair in zip(words, words[1:])]
        hits = sorted({g for g in grams if hashlib.sha256(g.encode()).hexdigest()[:16] in FORBIDDEN})
        record("%s: no forbidden words" % rel, not hits, "%d hit(s)" % len(hits))
        ips = set(re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", t)) - ALLOWED_IPS
        record("%s: no IP addresses" % rel, not ips, str(sorted(ips)))
        if not rel.startswith("tests/"):
            addrs = re.findall(r"0x[0-9a-fA-F]{40}\b", t)
            record("%s: no full addresses" % rel, not addrs, str(addrs[:2]))
        keyish = [k for k in re.findall(r"[A-Za-z0-9_\-]{40,}", t)
                  if not re.fullmatch(r"[a-z0-9_\-]+|[A-Z0-9_]+|0x[0-9a-fA-F]+", k)]
        record("%s: no key-like strings" % rel, not keyish, str(keyish[:2]))
        record("%s: no ntfy topic other than a placeholder" % rel,
               not re.search(r"ntfy\.sh/(?!\$T\b)[A-Za-z0-9_-]{6,}", t))


def check_tests():
    p = subprocess.run([sys.executable, os.path.join(HERE, "tests", "test_course_check.py")],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=900)
    m = re.search(r"Ran (\d+) tests", p.stdout)
    record("tests/test_course_check.py passes (%s tests)" % (m.group(1) if m else "?"),
           p.returncode == 0 and "OK" in p.stdout.splitlines()[-1], p.stdout[-400:])


def manifest_lines():
    out = []
    for p in course_files():
        rel = "./" + os.path.relpath(p, HERE)
        if rel == "./MANIFEST.sha256":
            continue
        with open(p, "rb") as f:
            out.append("%s  %s" % (hashlib.sha256(f.read()).hexdigest(), rel))
    return out


def check_manifest():
    p = os.path.join(HERE, "MANIFEST.sha256")
    if not os.path.exists(p):
        record("MANIFEST.sha256 exists", False)
        return
    have = [l for l in read(p).splitlines() if l and not l.startswith("#")]
    want = manifest_lines()
    record("MANIFEST.sha256 matches every file (%d)" % len(want), have == want,
           "differs: %s" % sorted(set(have) ^ set(want))[:4])


def main():
    ap = argparse.ArgumentParser()
    for n in ("cli", "docs", "patchelf", "dashboard", "openssh"):
        ap.add_argument("--" + n, metavar="DIR")
    ap.add_argument("--write-sources", action="store_true")
    ap.add_argument("--no-tests", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()
    rebuilt = build_sources(a)
    if a.write_sources:
        os.makedirs(SRC, exist_ok=True)
        for name, snap in rebuilt.items():
            with open(os.path.join(SRC, name), "w", encoding="utf-8") as f:
                json.dump(snap, f, indent=1, sort_keys=True)
                f.write("\n")
            print("wrote sources/" + name)
        return 0
    cli = load("cli-v0.40.3.json")
    record("CLI snapshot pinned at v0.40.3", cli["pin"] == CLI_PIN)
    check_quotes("cli-v0.40.3.json")
    if "cli-v0.40.3.json" in rebuilt:
        record("CLI snapshot matches a fresh checkout", rebuilt["cli-v0.40.3.json"] == cli)
    for snap in ("docs-a171ba9.json", "patchelf-0.18.0.json", "dashboard-af34a46.json", "openssh-9.6p1.json"):
        check_quotes(snap, rebuilt.get(snap))
    check_commands(cli)
    check_structure()
    check_pitfalls()
    check_script()
    check_hygiene()
    if not a.no_tests:
        check_tests()
    check_manifest()
    failed = [r for r in results if not r[1]]
    for name, ok, detail in results:
        if a.verbose or not ok:
            print("%s %s%s" % ("PASS" if ok else "FAIL", name, (" -- " + detail) if detail and (a.verbose or not ok) else ""))
    passed = len(results) - len(failed)
    print("%d/%d checks passed" % (passed, len(results)))
    if LOCAL_FALLBACKS:
        print("(%d command checks used this machine's --help: %s)" % (len(LOCAL_FALLBACKS), ", ".join(LOCAL_FALLBACKS)))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
