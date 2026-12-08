#!/usr/bin/env python3
"""glv-backup: encrypted backups of a GenLayer validator host, and a restore you have rehearsed.

A validator's keys exist in exactly one place unless you copy them. The CLI
wallets have no seed phrase: lose the server's disk and the keystore file plus
its password are the only way back. This tool makes that copy, encrypts it to
a key that never lives on the server, and proves the copy works.

  plan     list what would be backed up (names, sizes, modes). Reads no secrets.
  create   write one encrypted archive (age) plus an outer manifest.
  verify   decrypt in a private temp dir and prove it restores: every file's
           hash, every keystore parses, every password file unlocks its
           keystore (scrypt + keccak MAC check, the private key is never
           decrypted), config addresses match the keystores.
  drill    a timed, full restore into a scratch root, then verify. Prints
           your measured restore time.
  restore  put the files back on a real host (refuses while the node runs).
  prune    keep the newest N archives in a directory.

Encryption is `age` to a recipient public key. The matching identity (private
age key) belongs OFF the server: your laptop, a USB stick, a password manager.
The server can make backups but cannot read them.

Python 3 standard library plus the `age` binary (apt install age).
"""
import argparse
import datetime
import hashlib
import io
import json
import os
import re
import shutil
import socket
import stat as statmod
import subprocess
import sys
import tarfile
import tempfile
import time

VERSION = "1.0.0"

# What a GenLayer validator host holds that you cannot get back from anywhere
# else. Globs are relative to --root (default "/"). Kind tells verify how to
# check the file. "secret" files are archived but their names are the only
# thing ever printed.
DEFAULT_SPEC = [
    # (glob, kind, required)
    ("root/.genlayer/keystores/*.json", "cli-keystore", True),
    ("root/*-password.txt", "password", False),
    ("opt/genlayer/current/data/node/keystore/*", "node-keystore", False),
    ("opt/genlayer/current/configs/node/config.yaml", "config", True),
    ("opt/genlayer/node.env", "secret-env", False),
    ("opt/genlayer/current/.env", "secret-env", False),
    ("etc/systemd/system/genlayer-node.service", "plain", False),
    ("opt/genlayer/current/docker-compose.yaml", "plain", False),
    ("etc/cron.d/gl-*", "plain", False),
    ("root/*.sh", "plain", False),
    ("root/.ntfy_topic", "secret", False),
    ("root/age-key.txt", "secret", False),
    ("root/.mon-token", "secret", False),
    ("opt/genlayer/current/opt/genvm/current/config/genvm-module-llm.yaml", "plain", False),
]

ADDR_RE = re.compile(r"0x[0-9a-fA-F]{40}")


# ---------------------------------------------------------------- keccak-256
# Ethereum's keystore MAC is keccak256 (pre-NIST padding), which hashlib does
# not provide (hashlib.sha3_256 uses different padding). Small, standard
# implementation, checked in the tests against known vectors.
_RC = [
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
    0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
    0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
    0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
    0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
]
_ROT = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61],
        [28, 55, 25, 21, 56], [27, 20, 39, 8, 14]]
_M = (1 << 64) - 1


def _rol(x, n):
    return ((x << n) | (x >> (64 - n))) & _M if n else x


def _keccak_f(a):
    for rc in _RC:
        c = [a[x][0] ^ a[x][1] ^ a[x][2] ^ a[x][3] ^ a[x][4] for x in range(5)]
        d = [c[(x - 1) % 5] ^ _rol(c[(x + 1) % 5], 1) for x in range(5)]
        a = [[a[x][y] ^ d[x] for y in range(5)] for x in range(5)]
        b = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                b[y][(2 * x + 3 * y) % 5] = _rol(a[x][y], _ROT[x][y])
        a = [[b[x][y] ^ ((~b[(x + 1) % 5][y]) & b[(x + 2) % 5][y]) for y in range(5)]
             for x in range(5)]
        a[0][0] ^= rc
    return a


def keccak256(data: bytes) -> bytes:
    rate = 136
    msg = bytearray(data) + b"\x01"
    while len(msg) % rate:
        msg += b"\x00"
    msg[-1] |= 0x80
    a = [[0] * 5 for _ in range(5)]
    for off in range(0, len(msg), rate):
        block = msg[off:off + rate]
        for i in range(rate // 8):
            x, y = i % 5, i // 5
            a[x][y] ^= int.from_bytes(block[8 * i:8 * i + 8], "little")
        a = _keccak_f(a)
    out = b""
    for i in range(4):
        x, y = i % 5, i // 5
        out += a[x][y].to_bytes(8, "little")
    return out


# ------------------------------------------------------------ keystore checks
def keystore_info(raw: bytes):
    """Parse a v3 keystore. Returns (address or None, crypto dict) or raises ValueError."""
    try:
        j = json.loads(raw)
    except Exception as e:
        raise ValueError(f"not JSON ({e.__class__.__name__})")
    crypto = j.get("crypto") or j.get("Crypto")
    if not isinstance(crypto, dict):
        raise ValueError("no crypto section")
    if j.get("version") != 3:
        raise ValueError(f"version {j.get('version')!r}, expected 3")
    for k in ("ciphertext", "kdf", "kdfparams", "mac"):
        if k not in crypto:
            raise ValueError(f"crypto.{k} missing")
    addr = j.get("address")
    if addr:
        addr = addr.lower()
        if not addr.startswith("0x"):
            addr = "0x" + addr
    return addr, crypto


def password_unlocks(crypto: dict, password: str) -> bool:
    """Check a password against a v3 keystore WITHOUT decrypting the key.

    Derives the key with the keystore's KDF and compares the stored MAC
    (keccak256(dk[16:32] + ciphertext)). The private key is never produced.
    """
    kp = crypto["kdfparams"]
    pw = password.encode()
    salt = bytes.fromhex(kp["salt"])
    if crypto["kdf"] == "scrypt":
        n, r, p = int(kp["n"]), int(kp["r"]), int(kp["p"])
        dk = hashlib.scrypt(pw, salt=salt, n=n, r=r, p=p, dklen=int(kp["dklen"]),
                            maxmem=max(256 * 1024 * 1024, 129 * n * r * p))
    elif crypto["kdf"] == "pbkdf2":
        dk = hashlib.pbkdf2_hmac(kp.get("prf", "hmac-sha256").replace("hmac-", ""),
                                 pw, salt, int(kp["c"]), int(kp["dklen"]))
    else:
        raise ValueError(f"unknown kdf {crypto['kdf']}")
    mac = keccak256(dk[16:32] + bytes.fromhex(crypto["ciphertext"]))
    return mac.hex() == crypto["mac"].lower().removeprefix("0x")


# ------------------------------------------------------------------ discovery
def discover(root, spec=DEFAULT_SPEC):
    import glob
    found = []
    seen = set()
    for pattern, kind, required in spec:
        matches = sorted(glob.glob(os.path.join(root, pattern)))
        matches = [m for m in matches if os.path.isfile(m) and not os.path.islink(m)]
        if not matches and required:
            found.append({"pattern": pattern, "kind": kind, "missing": True})
        for m in matches:
            rel = os.path.relpath(m, root)
            if rel in seen:
                continue
            seen.add(rel)
            st = os.stat(m)
            found.append({"path": rel, "kind": kind, "size": st.st_size,
                          "mode": statmod.S_IMODE(st.st_mode), "uid": st.st_uid, "gid": st.st_gid})
    return found


def classify_password_files(items):
    """Return {password_rel: keystore_rel} pairs by name: owner-password.txt -> .../owner.json."""
    ks = {os.path.splitext(os.path.basename(i["path"]))[0]: i["path"]
          for i in items if i.get("kind") == "cli-keystore" and "path" in i}
    pairs = {}
    for i in items:
        if i.get("kind") == "password" and "path" in i:
            base = os.path.basename(i["path"])
            m = re.match(r"(.+)-password\.txt$", base)
            if m and m.group(1) in ks:
                pairs[i["path"]] = ks[m.group(1)]
    return pairs


# ---------------------------------------------------------------------- age
def need_age():
    if not shutil.which("age"):
        sys.exit("error: `age` is not installed. On Ubuntu: apt install age")


def age_encrypt(data: bytes, recipients):
    cmd = ["age", "--encrypt"]
    for r in recipients:
        cmd += ["-r", r]
    p = subprocess.run(cmd, input=data, capture_output=True)
    if p.returncode:
        sys.exit("error: age encrypt failed: " + p.stderr.decode(errors="replace").strip())
    return p.stdout


def age_decrypt(path, identity):
    p = subprocess.run(["age", "--decrypt", "-i", identity, path], capture_output=True)
    if p.returncode:
        raise RuntimeError("age decrypt failed: " + p.stderr.decode(errors="replace").strip())
    return p.stdout


def read_recipients(args):
    recips = list(args.recipient or [])
    if args.recipients_file:
        with open(args.recipients_file) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    recips.append(line)
    if not recips:
        sys.exit("error: give at least one --recipient (age1...) or --recipients-file")
    for r in recips:
        if not (r.startswith("age1") or r.startswith("ssh-")):
            sys.exit(f"error: {r[:12]}... is not an age or ssh public key")
    return recips


# ------------------------------------------------------------------- create
def build_archive(root, items):
    """tar.gz in memory. Returns (bytes, inner manifest dict)."""
    inner = {"tool": "glv-backup", "version": VERSION, "files": [], "addresses": {}}
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for it in items:
            if it.get("missing"):
                continue
            full = os.path.join(root, it["path"])
            with open(full, "rb") as f:
                data = f.read()
            entry = {"path": it["path"], "kind": it["kind"], "mode": it["mode"],
                     "uid": it["uid"], "gid": it["gid"], "size": len(data),
                     "sha256": hashlib.sha256(data).hexdigest()}
            if it["kind"] in ("cli-keystore", "node-keystore"):
                try:
                    addr, _ = keystore_info(data)
                    entry["address"] = addr
                except ValueError as e:
                    entry["parse_error"] = str(e)
            inner["files"].append(entry)
            ti = tarfile.TarInfo("files/" + it["path"])
            ti.size = len(data)
            ti.mode = it["mode"]
            ti.uid, ti.gid = it["uid"], it["gid"]
            ti.mtime = int(os.stat(full).st_mtime)
            tar.addfile(ti, io.BytesIO(data))
        cfg = next((e for e in inner["files"] if e["kind"] == "config"), None)
        if cfg:
            with open(os.path.join(root, cfg["path"]), "r", errors="replace") as f:
                inner["addresses"] = config_addresses(f.read())
        mj = json.dumps(inner, indent=2, sort_keys=True).encode()
        ti = tarfile.TarInfo("MANIFEST.json")
        ti.size = len(mj)
        ti.mode = 0o600
        tar.addfile(ti, io.BytesIO(mj))
    return buf.getvalue(), inner


def config_addresses(text):
    out = {}
    for key in ("validatorWalletAddress", "operatorAddress"):
        m = re.search(rf"^\s*{key}\s*:\s*['\"]?(0x[0-9a-fA-F]{{40}})", text, re.M)
        if m:
            out[key] = m.group(1).lower()
    return out


def cmd_plan(args):
    items = discover(args.root)
    print(f"glv-backup {VERSION} plan (root {args.root})")
    missing = [i for i in items if i.get("missing")]
    for i in items:
        if i.get("missing"):
            continue
        print(f"  {i['mode']:04o}  {i['size']:>8}  {i['kind']:<14} /{i['path']}")
    for m in missing:
        print(f"  MISSING (required): /{m['pattern']}")
    pairs = classify_password_files(items)
    print(f"  {len([i for i in items if not i.get('missing')])} files; "
          f"{len(pairs)} password file(s) matched to a keystore by name")
    loose = [i for i in items if not i.get("missing") and i["kind"] != "plain" and i["mode"] & 0o077]
    for i in loose:
        print(f"  WARN /{i['path']} is readable by group/others (mode {i['mode']:04o}); chmod 600 it")
    return 1 if missing else 0


def cmd_create(args):
    need_age()
    recips = read_recipients(args)
    items = discover(args.root)
    missing = [i for i in items if i.get("missing")]
    if missing and not args.allow_missing:
        for m in missing:
            print(f"error: required file missing: /{m['pattern']}", file=sys.stderr)
        return 2
    t0 = time.monotonic()
    tarball, inner = build_archive(args.root, items)
    enc = age_encrypt(tarball, recips)
    os.makedirs(args.out, mode=0o700, exist_ok=True)
    host = args.label or socket.gethostname()
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    base = os.path.join(args.out, f"glv-backup-{host}-{stamp}")
    with open(base + ".tar.gz.age", "wb") as f:
        os.fchmod(f.fileno(), 0o600)
        f.write(enc)
    outer = {
        "tool": "glv-backup", "version": VERSION, "host": host, "created_utc": stamp,
        "archive": os.path.basename(base + ".tar.gz.age"),
        "archive_sha256": hashlib.sha256(enc).hexdigest(),
        "file_count": len(inner["files"]),
        "keystore_addresses": sorted({e["address"] for e in inner["files"] if e.get("address")}),
        "config_addresses": inner["addresses"],
        "recipients": recips,
        # no file names of secrets, no hashes of secrets: this file is not encrypted
    }
    with open(base + ".manifest.json", "w") as f:
        json.dump(outer, f, indent=2, sort_keys=True)
    dt = time.monotonic() - t0
    print(f"wrote {base}.tar.gz.age ({len(enc)} bytes, {len(inner['files'])} files) in {dt:.2f}s")
    print(f"wrote {base}.manifest.json")
    print("Next: copy both files OFF this server, then run `glv-backup verify` where the age identity lives.")
    return 0


# ------------------------------------------------------------------- verify
def extract_safely(tarbytes, dest):
    with tarfile.open(fileobj=io.BytesIO(tarbytes), mode="r:gz") as tar:
        for m in tar.getmembers():
            name = os.path.normpath(m.name)
            if name.startswith("..") or os.path.isabs(name) or not m.isfile():
                raise RuntimeError(f"unsafe archive member {m.name!r}")
        tar.extractall(dest, filter="data") if hasattr(tarfile, "data_filter") else tar.extractall(dest)


def verify_tree(tree, inner, report):
    ok = True

    def res(level, msg):
        nonlocal ok
        report.append((level, msg))
        if level == "FAIL":
            ok = False

    files_dir = os.path.join(tree, "files")
    by_path = {}
    for e in inner["files"]:
        p = os.path.join(files_dir, e["path"])
        if not os.path.isfile(p):
            res("FAIL", f"/{e['path']}: missing from archive")
            continue
        with open(p, "rb") as f:
            data = f.read()
        by_path[e["path"]] = data
        if hashlib.sha256(data).hexdigest() != e["sha256"]:
            res("FAIL", f"/{e['path']}: hash mismatch")
    res("PASS" if len(by_path) == len(inner["files"]) else "FAIL",
        f"{len(by_path)}/{len(inner['files'])} files present with matching SHA-256")

    keystores = {}
    for e in inner["files"]:
        if e["kind"] in ("cli-keystore", "node-keystore") and e["path"] in by_path:
            try:
                addr, crypto = keystore_info(by_path[e["path"]])
                keystores[e["path"]] = (addr, crypto)
                res("PASS", f"keystore /{e['path']} parses (v3, {crypto['kdf']}), address {addr or 'not recorded'}")
            except ValueError as ex:
                res("FAIL", f"keystore /{e['path']}: {ex}")

    pairs = classify_password_files([{"path": e["path"], "kind": e["kind"]} for e in inner["files"]])
    for pw_path, ks_path in sorted(pairs.items()):
        if pw_path not in by_path or ks_path not in keystores:
            continue
        pw = by_path[pw_path].decode(errors="replace").rstrip("\r\n")
        try:
            good = password_unlocks(keystores[ks_path][1], pw)
        except Exception as ex:  # unusual kdf params
            res("WARN", f"/{os.path.basename(pw_path)} vs /{ks_path}: could not check ({ex})")
            continue
        res("PASS" if good else "FAIL",
            f"password file {os.path.basename(pw_path)} {'unlocks' if good else 'does NOT unlock'} /{ks_path}"
            " (MAC check; private key not decrypted)")
    cli_ks = [p for p, e in ((e["path"], e) for e in inner["files"]) if e["kind"] == "cli-keystore"]
    unpaired = [p for p in cli_ks if p not in pairs.values()]
    for p in unpaired:
        res("WARN", f"/{p}: no matching <name>-password.txt in the backup; keep that password elsewhere")

    cfg_addr = inner.get("addresses", {})
    ks_addrs = {a for a, _ in keystores.values() if a}
    op = cfg_addr.get("operatorAddress")
    if op:
        res("PASS" if op in ks_addrs else "FAIL",
            f"config operatorAddress {op} {'has' if op in ks_addrs else 'has NO'} keystore in this backup")
    else:
        res("WARN", "config.yaml has no operatorAddress set")
    if cfg_addr.get("validatorWalletAddress"):
        res("INFO", f"validator wallet {cfg_addr['validatorWalletAddress']} (contract; no key, controlled by owner)")

    for e in inner["files"]:
        if e["kind"] == "secret-env" and e["path"] in by_path:
            names = sorted(set(re.findall(r"^\s*(?:export\s+)?([A-Z][A-Z0-9_]*)=.", by_path[e["path"]].decode(errors="replace"), re.M)))
            res("PASS" if names else "WARN", f"/{e['path']}: {len(names)} variables set ({', '.join(names)})")
    return ok


def decrypt_and_check(archive, identity, keep_tree=None):
    tarbytes = age_decrypt(archive, identity)
    tmp = keep_tree or tempfile.mkdtemp(prefix="glv-verify-", dir="/dev/shm" if os.path.isdir("/dev/shm") else None)
    os.chmod(tmp, 0o700)
    try:
        extract_safely(tarbytes, tmp)
        with open(os.path.join(tmp, "MANIFEST.json")) as f:
            inner = json.load(f)
        report = []
        ok = verify_tree(tmp, inner, report)
        return ok, report, inner, tmp
    finally:
        if not keep_tree:
            shutil.rmtree(tmp, ignore_errors=True)


def check_outer(archive):
    man = archive.replace(".tar.gz.age", ".manifest.json")
    if not os.path.exists(man):
        return [("WARN", "outer manifest not found next to the archive")]
    with open(man) as f:
        outer = json.load(f)
    with open(archive, "rb") as f:
        h = hashlib.sha256(f.read()).hexdigest()
    return [("PASS" if h == outer.get("archive_sha256") else "FAIL",
             f"archive SHA-256 {'matches' if h == outer.get('archive_sha256') else 'DOES NOT match'} the outer manifest")]


def print_report(report, as_json=False):
    if as_json:
        print(json.dumps([{"level": l, "check": m} for l, m in report], indent=2))
        return
    for level, msg in report:
        print(f"[{level}] {msg}")


def cmd_verify(args):
    need_age()
    report = check_outer(args.archive)
    try:
        ok, rep, _, _ = decrypt_and_check(args.archive, args.identity)
    except RuntimeError as e:
        report.append(("FAIL", str(e)))
        print_report(report, args.json)
        return 1
    report += rep
    ok = ok and all(l != "FAIL" for l, _ in report)
    report.append(("PASS" if ok else "FAIL", "backup is restorable" if ok else "backup is NOT fully restorable"))
    print_report(report, args.json)
    return 0 if ok else 1


# -------------------------------------------------------------- drill/restore
def place_files(tree, inner, root, preserve_owner=True):
    files_dir = os.path.join(tree, "files")
    for e in inner["files"]:
        src = os.path.join(files_dir, e["path"])
        dst = os.path.join(root, e["path"])
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + ".glv-restore-tmp"
        shutil.copyfile(src, tmp)
        os.chmod(tmp, e["mode"])
        if preserve_owner and os.geteuid() == 0:
            os.chown(tmp, e["uid"], e["gid"])
        os.replace(tmp, dst)


def cmd_drill(args):
    need_age()
    shm = "/dev/shm" if os.path.isdir("/dev/shm") else None
    target = args.target or tempfile.mkdtemp(prefix="glv-drill-", dir=shm)
    if os.path.abspath(target) == "/":
        sys.exit("error: drill never writes to /. Use `restore` for a real host.")
    os.makedirs(target, exist_ok=True)
    t0 = time.monotonic()
    report = check_outer(args.archive)
    try:
        ok, rep, inner, tree = decrypt_and_check(args.archive, args.identity, keep_tree=tempfile.mkdtemp(prefix="glv-tree-", dir=shm))
    except RuntimeError as e:
        report.append(("FAIL", str(e)))
        print_report(report)
        return 1
    t_dec = time.monotonic()
    place_files(tree, inner, target, preserve_owner=False)
    shutil.rmtree(tree, ignore_errors=True)
    t_place = time.monotonic()
    # re-verify what is now on disk at the target, independently of the archive copy
    report += rep
    redo = discover(target)
    on_disk = {i["path"] for i in redo if not i.get("missing")}
    want = {e["path"] for e in inner["files"]}
    report.append(("PASS" if want <= on_disk else "FAIL",
                   f"{len(want & on_disk)}/{len(want)} files restored under {target}"))
    for e in inner["files"]:
        p = os.path.join(target, e["path"])
        if os.path.exists(p) and statmod.S_IMODE(os.stat(p).st_mode) != e["mode"]:
            report.append(("FAIL", f"/{e['path']}: mode not restored"))
    total = time.monotonic() - t0
    report.append(("INFO", f"timing: decrypt+verify {t_dec - t0:.2f}s, place {t_place - t_dec:.2f}s, total {total:.2f}s"))
    ok = all(l != "FAIL" for l, _ in report)
    report.append(("PASS" if ok else "FAIL", f"drill {'passed' if ok else 'FAILED'}: measured restore time {total:.2f}s"))
    print_report(report)
    if not args.keep:
        shutil.rmtree(target, ignore_errors=True)
    return 0 if ok else 1


def node_running():
    try:
        p = subprocess.run(["systemctl", "is-active", "genlayer-node"], capture_output=True, text=True)
        return p.stdout.strip() == "active"
    except FileNotFoundError:
        return False


def cmd_restore(args):
    need_age()
    root = args.root
    if node_running() and not args.force:
        sys.exit("error: genlayer-node is running. Stop it first (systemctl stop genlayer-node).")
    ok, rep, inner, tree = decrypt_and_check(args.archive, args.identity, keep_tree=tempfile.mkdtemp(prefix="glv-tree-", dir="/dev/shm" if os.path.isdir("/dev/shm") else None))
    print_report(rep)
    if not ok:
        shutil.rmtree(tree, ignore_errors=True)
        sys.exit("error: backup failed verification; nothing was restored")
    clobber = [e["path"] for e in inner["files"] if os.path.exists(os.path.join(root, e["path"]))]
    if clobber and not args.force:
        shutil.rmtree(tree, ignore_errors=True)
        print("These files already exist and would be replaced:", file=sys.stderr)
        for c in clobber:
            print(f"  /{c}", file=sys.stderr)
        sys.exit("error: re-run with --force to replace them")
    place_files(tree, inner, root)
    shutil.rmtree(tree, ignore_errors=True)
    print(f"restored {len(inner['files'])} files under {root}")
    print("BEFORE you start the node: make sure no other machine is running this validator "
          "(see tools/glv-doppelganger). Two copies signing with one operator key compete for nonces.")
    return 0


def cmd_prune(args):
    arcs = sorted(f for f in os.listdir(args.dir) if f.startswith("glv-backup-") and f.endswith(".tar.gz.age"))
    drop = arcs[:-args.keep] if args.keep > 0 else []
    for a in drop:
        for p in (a, a.replace(".tar.gz.age", ".manifest.json")):
            fp = os.path.join(args.dir, p)
            if os.path.exists(fp):
                os.remove(fp)
        print(f"removed {a}")
    print(f"kept {len(arcs) - len(drop)} archive(s)")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="glv-backup", description=__doc__.split("\n")[0])
    ap.add_argument("--version", action="version", version=VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("plan", help="list what would be backed up")
    p.add_argument("--root", default="/")
    p.set_defaults(fn=cmd_plan)

    p = sub.add_parser("create", help="write an encrypted archive")
    p.add_argument("--root", default="/")
    p.add_argument("--out", default="/var/backups/glv")
    p.add_argument("-r", "--recipient", action="append", help="age public key (age1...), repeatable")
    p.add_argument("-R", "--recipients-file")
    p.add_argument("--label", help="name used in the file name (default: hostname)")
    p.add_argument("--allow-missing", action="store_true")
    p.set_defaults(fn=cmd_create)

    p = sub.add_parser("verify", help="prove an archive restores (run where the identity lives)")
    p.add_argument("archive")
    p.add_argument("-i", "--identity", required=True, help="age identity file (private key)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_verify)

    p = sub.add_parser("drill", help="timed full restore into a scratch directory")
    p.add_argument("archive")
    p.add_argument("-i", "--identity", required=True)
    p.add_argument("--target", help="scratch root (default: a new temp dir)")
    p.add_argument("--keep", action="store_true", help="keep the restored tree for inspection")
    p.set_defaults(fn=cmd_drill)

    p = sub.add_parser("restore", help="restore onto a real host (node must be stopped)")
    p.add_argument("archive")
    p.add_argument("-i", "--identity", required=True)
    p.add_argument("--root", default="/")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_restore)

    p = sub.add_parser("prune", help="keep only the newest N archives")
    p.add_argument("dir")
    p.add_argument("--keep", type=int, default=14)
    p.set_defaults(fn=cmd_prune)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
