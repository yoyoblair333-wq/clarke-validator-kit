#!/usr/bin/env python3
"""glv-upgrade: upgrade a GenLayer validator node to a new release, safely, with one-command rollback.

What one `glv-upgrade upgrade vX.Y.Z` does, in order. Everything up to step 6 happens while
the old node keeps running; the node is only down for step 8.

  1. pre-flight   read-only checks: layout, systemd unit, failover standby, version, disk,
                  data and keystore location, env key NAMES, and a glv-doctor baseline
  2. fetch        download the release tarball and its SHA256SUMS next to the old ones
  3. verify       the tarball's SHA-256 must match its line in SHA256SUMS (cosign checks the
                  checksum file's signature too, if cosign and the bundle are present), and
                  every tar member is checked for absolute paths, '..' and odd file types
  4. stage        extract into /opt/genlayer/<version> (next to the old release), carry over
                  config.yaml and the protocol manifest, point genvm.root_dir at the packaged
                  GenVM, run GenVM's setup.py from the real folder, and precompile
  5. LLM check    the incident check: does the NEW release's active GenVM LLM config read a
                  key variable that node.env actually sets? (names only; values never read)
                  If not, offer the fix that worked on our validator: copy the release LLM
                  config genvm-modules-llm-release.yaml over genvm-module-llm.yaml
  6. back up      config.yaml, protocol manifest, both LLM configs, the unit file, keystore
                  METADATA (file names, sizes, modes, times - never the contents) and the
                  env key NAMES, each with its SHA-256, into /var/lib/glv-upgrade/backups/<run>
  7. window       wait for a quiet moment: not near an epoch boundary, and no GenVM
                  executions or consensus submissions in a sample interval (skipped when the
                  validator is not in the selectable set)
  8. switch       arm a systemd dead-man timer, stop the node, move the data folder (it holds
                  the node keystore) to the new release, swap the `current` symlink
                  atomically, start the node
  9. verify       the node is active, /health answers, the reported version is the new one,
                  glv-doctor's node checks show no new failure, the keystore files arrived,
                  and the journal shows no "no valid backend detected"; otherwise roll back

`glv-upgrade rollback` puts the previous release back with the same switch code.
`--dry-run` prints every step with its exact command and changes nothing.

Python standard library only (PyYAML is used if present, through glv-autopilot).
The health checks are glv-doctor's, the LLM-config parser and the names-only env reader
are glv-autopilot's, and the epoch and metrics readers are glv-chaos's.
"""
import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import stat as statmod
import subprocess
import sys
import tarfile
import time
from types import SimpleNamespace

VERSION = "0.1.0"
HERE = os.path.dirname(os.path.realpath(__file__))
THIS_FILE = os.path.realpath(__file__)

# --- reuse the kit's other tools rather than copying them --------------------
for _cand in (os.environ.get("GLV_DOCTOR_DIR", ""), os.path.join(HERE, "..", "glv-doctor"),
              os.environ.get("GLV_AUTOPILOT_DIR", ""), os.path.join(HERE, "..", "glv-autopilot"),
              os.environ.get("GLV_CHAOS_DIR", ""), os.path.join(HERE, "..", "chaos")):
    if _cand and os.path.isdir(_cand) and _cand not in sys.path:
        sys.path.append(_cand)
import glv_doctor as doctor        # noqa: E402  health checks, Host, Result
import glv_autopilot as ap         # noqa: E402  LLM config parser, names-only env reader
try:                               # epoch + metrics readers; the window degrades without them
    import glv_chaos as chaos      # noqa: E402
except Exception:  # noqa: BLE001
    chaos = None

PASS, WARN, FAIL, SKIP, INFO = "pass", "warn", "fail", "skip", "info"
NODE_UNIT = doctor.NODE_UNIT
DEFAULT_BASE = "https://storage.googleapis.com/gh-af/genlayer-node/bin/{arch}/{version}"
# Release names, as the node's own install.sh v0.6.1 parses them.
VER_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)(?:-(rc|alpha)\.(\d+))?$")
# cosign identity, copied from the node's install.sh v0.6.1 (verify_tarball).
COSIGN_IDENTITY = (r"^https://github\.com/genlayerlabs/genlayer-node/\.github/workflows/"
                   r"release-package\.yml@refs/heads/v[0-9]+\.[0-9]+$")
COSIGN_ISSUER = "https://token.actions.githubusercontent.com"
LLM_ACTIVE = "genvm-module-llm.yaml"
LLM_RELEASE = "genvm-modules-llm-release.yaml"
LLM_SIGNS = ("no valid backend detected", "could not detect key for backend")
STAGED_MARK = ".glv-upgrade-staged"
EXIT_OK, EXIT_REFUSED, EXIT_ROLLED_BACK, EXIT_ROLLBACK_FAILED, EXIT_USAGE = 0, 1, 2, 3, 4
# Anything that names a secret is refused as a command argument and as a file to copy.
SECRET_ARG = re.compile(r"(node\.env|keystore|passw|\.ntfy_topic|\.ssh(/|$)|private[_-]?key|"
                        r"mnemonic|telegram\.token)", re.I)
SAFE_PATH = re.compile(r"^/[A-Za-z0-9_./+-]+$")
DEADMAN_RE = re.compile(r"^glv-upgrade-deadman-\d{8}T\d{6}Z$")


class Refused(Exception):
    """A command, path or state outside what glv-upgrade is allowed to do."""


class Abort(Exception):
    """Stop the run. Before the switch nothing on the running node has changed; after it, the run rolls back."""


class Interrupted(Exception):
    pass


# --- versions -----------------------------------------------------------------
def ver_key(v):
    """Sortable key; v0.6.2-rc.1 < v0.6.2. None if not a release name."""
    m = VER_RE.match((v or "").strip())
    if not m:
        return None
    base = tuple(int(x) for x in m.group(1, 2, 3))
    pre = (1, 0, 0) if not m.group(4) else (0, {"alpha": 0, "rc": 1}[m.group(4)], int(m.group(5)))
    return base + pre


def ver_of_dir(path):
    b = os.path.basename(os.path.normpath(path or ""))
    return b if ver_key(b) else None


# --- the host: glv-doctor's read-only host, glv-autopilot's names-only env reader,
#     plus a small, gated set of changes -------------------------------------
class Host(ap.Host):
    def __init__(self, env_file, install_dir, state_dir, unit=NODE_UNIT, dry_run=False):
        ap.Host.__init__(self, env_file)
        self.install_dir = os.path.normpath(install_dir)
        self.state_dir = os.path.normpath(state_dir)
        self.unit = unit
        self.dry_run = dry_run
        self.log_fn = None          # set by the run; every change is logged
        self.expected_bins = set()  # absolute paths of new-release programs we may run

    # read-only extras
    def now(self):
        return time.time()

    def sleep(self, s):
        time.sleep(s)

    def which(self, prog):
        return shutil.which(prog)

    def isatty(self):
        return sys.stdin.isatty()

    def ask(self, prompt):
        return input(prompt)

    def exists(self, path):
        return os.path.lexists(path)

    def isdir(self, path):
        return os.path.isdir(path)

    def islink(self, path):
        return os.path.islink(path)

    def realpath(self, path):
        return os.path.realpath(path)

    def listdir(self, path):
        try:
            return sorted(os.listdir(path))
        except OSError:
            return []

    def lstat(self, path):
        try:
            return os.lstat(path)
        except OSError:
            return None

    def sha256(self, path):
        if SECRET_ARG.search(path):
            raise Refused("refusing to read a file that may hold secrets: %s" % os.path.basename(path))
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()

    def unit_text(self, path):
        try:
            with open(path, errors="replace") as fh:
                return fh.read(65536)
        except OSError:
            return None

    def tree_size(self, path):
        """Bytes under path, from lstat only. Files are never opened."""
        total = 0
        for root, dirs, files in os.walk(path):
            for f in files:
                try:
                    total += os.lstat(os.path.join(root, f)).st_size
                except OSError:
                    pass
        return total

    # --- changes. Each one is checked by gate() and logged before it runs. ---
    def _guard_path(self, path, what):
        p = os.path.normpath(path)
        if not SAFE_PATH.match(p) or ".." in p.split(os.sep):
            raise Refused("%s is not a plain absolute path: %r" % (what, path))
        if not (p.startswith(self.install_dir + os.sep) or p.startswith(self.state_dir + os.sep)):
            raise Refused("%s is outside %s and %s: %s" % (what, self.install_dir, self.state_dir, p))
        return p

    def change(self, argv, cwd=None, timeout=1800):
        gate(self, argv)
        if self.log_fn:
            self.log_fn("run: " + " ".join(argv) + ("   (in %s)" % cwd if cwd else ""))
        if shutil.which(argv[0]) is None and not os.path.isabs(argv[0]):
            return 127, "%s not found" % argv[0]
        try:
            p = subprocess.run(argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               timeout=timeout, text=True, errors="replace", env=_clean_env())
            out = p.stdout or ""
            if self.log_fn:
                self.log_fn("  rc=%d %s" % (p.returncode, out[-1500:].strip().replace("\n", "\n    ")))
            return p.returncode, out
        except subprocess.TimeoutExpired:
            return 124, "timed out after %d s" % timeout
        except OSError as e:
            return 126, str(e)

    def copy_file(self, src, dst, mode=None):
        for p in (src, dst):
            if SECRET_ARG.search(p):
                raise Refused("refusing to copy a file that may hold secrets: %s" % os.path.basename(p))
        dst = self._guard_path(dst, "copy target")
        if self.log_fn:
            self.log_fn("copy: %s -> %s" % (src, dst))
        shutil.copy2(src, dst)
        if mode is not None:
            os.chmod(dst, mode)

    def write_text(self, path, text, mode=0o644):
        path = self._guard_path(path, "file")
        if SECRET_ARG.search(path):
            raise Refused("refusing to write a secret-looking path")
        tmp = path + ".glv-tmp"
        with open(tmp, "w") as fh:
            fh.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)

    def makedirs(self, path, mode=0o755):
        path = self._guard_path(path, "folder")
        os.makedirs(path, mode=mode, exist_ok=True)

    def rename(self, src, dst):
        src = self._guard_path(src, "rename source")
        dst = self._guard_path(dst, "rename target")
        if os.path.lexists(dst):
            raise Refused("will not overwrite %s" % dst)
        if self.log_fn:
            self.log_fn("move: %s -> %s" % (src, dst))
        os.rename(src, dst)

    def swap_symlink(self, link, target):
        """Point `link` at `target` in one rename(2), so there is no moment without it."""
        link = self._guard_path(link, "symlink")
        target = self._guard_path(target, "symlink target")
        if os.path.exists(link) and not os.path.islink(link):
            raise Refused("%s is a real folder, not a symlink; refusing to replace it" % link)
        tmp = link + ".glv-new"
        if os.path.lexists(tmp):
            os.unlink(tmp)
        if self.log_fn:
            self.log_fn("symlink: %s -> %s" % (link, target))
        os.symlink(target, tmp)
        os.replace(tmp, link)


def _clean_env():
    env = {k: v for k, v in os.environ.items() if not SECRET_ARG.search(k) and not k.endswith("KEY")}
    env.setdefault("PATH", "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin")
    return env


def gate(host, argv):
    """Every command that changes something passes here first. Fixed shapes only,
    no shell, no secret paths, every path inside the install or state folder."""
    if not argv or any(not isinstance(a, str) or "\n" in a or "\x00" in a for a in argv):
        raise Refused("malformed command")
    for a in argv:
        if SECRET_ARG.search(a):
            raise Refused("refusing a command that names a secret: %s" % argv[0])
    inst = host.install_dir + os.sep
    prog = os.path.basename(argv[0]) if not os.path.isabs(argv[0]) or argv[0] in (
        sys.executable, "/usr/bin/python3") else argv[0]

    def under(p, root=inst):
        n = os.path.normpath(p)
        return SAFE_PATH.match(n) is not None and n.startswith(root) and ".." not in n.split(os.sep)

    if prog == "systemctl":
        if len(argv) == 3 and argv[1] in ("stop", "start") and argv[2] == host.unit:
            return True
        if len(argv) == 3 and argv[1] == "stop" and argv[2].endswith(".timer") \
                and DEADMAN_RE.match(argv[2][:-6]):
            return True
        raise Refused("systemctl is limited to start/stop %s and the dead-man timer" % host.unit)
    if prog == "systemd-run":
        if len(argv) >= 6 and argv[1] == "--unit" and DEADMAN_RE.match(argv[2]) \
                and re.match(r"^--on-active=\d+s$", argv[3]) and argv[4] == "--timer-property=AccuracySec=1s" \
                and argv[5] in (sys.executable, "/usr/bin/python3") and argv[6] == THIS_FILE \
                and argv[7:10] == ["rollback", "--if-unfinished", argv[2][len("glv-upgrade-deadman-"):]]:
            return True
        raise Refused("systemd-run is limited to the dead-man rollback timer")
    if prog == "curl":
        if len(argv) == 9 and argv[1:7] == ["-fL", "--retry", "3", "--proto", "=https", "-o"] \
                and under(argv[7]) and argv[8].startswith("https://"):
            return True
        raise Refused("curl is limited to an https download into %s" % host.install_dir)
    if prog == "tar":
        if len(argv) == 6 and argv[1] == "-xzf" and argv[3] == "-C" and under(argv[4]) \
                and argv[5] == "--strip-components=1" and argv[2].endswith(".tar.gz"):
            return True
        raise Refused("tar is limited to extracting a release tarball into %s" % host.install_dir)
    if prog in ("python3", sys.executable, "/usr/bin/python3") or os.path.basename(prog).startswith("python3"):
        if len(argv) in (2, 4) and under(argv[1]) \
                and re.search(r"/opt/genvm/[^/]+/bin/setup\.py$", argv[1]) \
                and (len(argv) == 2 or argv[2:] == ["--precompile", "false"]):
            return True
        raise Refused("python3 is limited to the new release's GenVM setup.py")
    if os.path.isabs(argv[0]) and argv[0] in host.expected_bins:
        if argv[1:4] == ["doctor", "precompile", "--genvm-root"] and len(argv) == 5 and under(argv[4]):
            return True
        raise Refused("the new release's genlayernode may only run `doctor precompile`")
    if prog == "cosign":
        if len(argv) == 10 and argv[1:3] == ["verify-blob", "--bundle"] and under(argv[3]) \
                and argv[4:8] == ["--certificate-identity-regexp", COSIGN_IDENTITY,
                                  "--certificate-oidc-issuer", COSIGN_ISSUER] and under(argv[9]):
            return True
        raise Refused("cosign is limited to verifying the release checksum file")
    if prog == "cp":
        if len(argv) == 4 and argv[1] == "-a" and under(argv[2]) and under(argv[3]):
            return True
        raise Refused("cp is limited to copying the data folder between releases")
    raise Refused("not on the glv-upgrade allowlist: %s" % argv[0])


# --- the release tarball --------------------------------------------------------
def tar_names(version, arch):
    return ("genlayer-node-linux-%s-%s.tar.gz" % (arch, version),
            "genlayer-node_%s_SHA256SUMS" % version)


def sums_entry(text, name):
    """Expected SHA-256 for `name`, the way install.sh reads it: a line ending '  <name>'."""
    for ln in (text or "").splitlines():
        m = re.match(r"^([0-9a-fA-F]{64})\s+\*?(\S+)\s*$", ln.strip())
        if m and m.group(2) == name:
            return m.group(1).lower()
    return None


def read_tar_member(path, rel):
    """Text of one small member (path relative to the stripped top folder), or None. Nothing is
    written to disk."""
    with tarfile.open(path, "r:gz") as tf:
        for m in tf:
            parts = [p for p in m.name.split("/") if p not in ("", ".")]
            if "/".join(parts[1:]) == rel and m.isfile() and m.size < 1 << 20:
                fh = tf.extractfile(m)
                return fh.read().decode("utf-8", "replace") if fh else None
    return None


def inspect_tarball(path):
    """Read the member list (nothing is extracted) and refuse anything unsafe.
    Returns facts about the release with the top folder stripped, as tar --strip-components=1 does."""
    facts = {"has_node_bin": False, "has_config": False, "genvm_dirs": set(), "genvm_current": None,
             "members": 0, "has_data": False, "llm_files": set()}
    with tarfile.open(path, "r:gz") as tf:
        for m in tf:
            facts["members"] += 1
            name = m.name
            if name.startswith("/") or "\\" in name:
                raise Refused("tarball member has an absolute or odd path: %r" % name)
            parts = [p for p in name.split("/") if p not in ("", ".")]
            if ".." in parts:
                raise Refused("tarball member climbs out of its folder: %r" % name)
            if not (m.isfile() or m.isdir() or m.issym() or m.islnk()):
                raise Refused("tarball member is a device or fifo: %r" % name)
            rel = parts[1:]          # --strip-components=1
            if m.issym() or m.islnk():
                tgt = m.linkname
                if m.issym():
                    if tgt.startswith("/") or ".." in [p for p in tgt.split("/")]:
                        # a relative link inside its own folder is fine; anything else is not
                        base = rel[:-1]
                        depth = len(base)
                        ups = 0
                        for p in tgt.split("/"):
                            if p == "..":
                                ups += 1
                        if tgt.startswith("/") or ups > depth:
                            raise Refused("tarball symlink points outside the release: %r -> %r" % (name, tgt))
                else:
                    if tgt.startswith("/") or ".." in tgt.split("/"):
                        raise Refused("tarball hard link points outside the release: %r" % name)
            if not rel:
                continue
            r = "/".join(rel)
            if r == "bin/genlayernode" and m.isfile():
                facts["has_node_bin"] = True
            if r == "configs/node/config.yaml":
                facts["has_config"] = True
            if rel[0] == "data":
                facts["has_data"] = True
            if len(rel) >= 3 and rel[:2] == ["opt", "genvm"]:
                if len(rel) == 3 and m.isdir():
                    facts["genvm_dirs"].add(rel[2])
                elif len(rel) == 3 and m.issym() and rel[2] == "current":
                    facts["genvm_current"] = m.linkname.rstrip("/")
                elif len(rel) > 3 and rel[2] != "current":
                    facts["genvm_dirs"].add(rel[2])
                    if len(rel) == 5 and rel[3] == "config" and rel[4] in (LLM_ACTIVE, LLM_RELEASE):
                        facts["llm_files"].add(rel[4])
    return facts


# --- config.yaml helpers -----------------------------------------------------------
def config_datadir(text):
    m = re.search(r"^datadir:\s*['\"]?([^'\"\s#]+)", text or "", re.M)
    return m.group(1) if m else "./data/node"


def config_keystoredir(text):
    m = re.search(r"^\s+keystoredir:\s*['\"]?([^'\"\s#]+)", text or "", re.M)
    return m.group(1) if m else "keystore"


def config_root_dir(text):
    m = re.search(r"^\s*root_dir:\s*['\"]?([^'\"\s#]+)", text or "", re.M)
    return m.group(1) if m else "./opt/genvm/current"


def set_root_dir(text, value):
    """Same edit as the node's install.sh: exactly one root_dir line, or refuse."""
    pat = re.compile(r"(?m)^(\s*)root_dir:[^\n]*$")
    n = len(pat.findall(text))
    if n != 1:
        raise Abort("config.yaml has %d root_dir lines; expected exactly one. Set genvm.root_dir "
                    "by hand to %s and run again." % (n, value))
    return pat.sub(lambda m: "%sroot_dir: %s" % (m.group(1), value), text, count=1)


def data_root(release_dir, datadir):
    """The top folder that holds node data inside a release: ./data/node -> <release>/data.
    None when datadir is absolute (shared by every release, nothing to move)."""
    if os.path.isabs(datadir):
        return None
    first = [p for p in datadir.split("/") if p not in ("", ".")]
    if not first or first[0] == "..":
        return None
    return os.path.join(release_dir, first[0])


# --- LLM key check (the incident) -----------------------------------------------------
def llm_assess(host, active, release, names):
    """Does the active GenVM LLM config read a key variable that node.env sets?
    Uses glv-autopilot's parser; names only, values never read."""
    out = {"active": active, "release": release, "status": "unknown", "reads": [], "usable": [],
           "release_usable": [], "literal": False, "release_literal": False, "release_present": False}
    text = host.read_text(active)
    if text is None:
        out["detail"] = "no LLM config at %s" % active
        return out
    b = ap.parse_llm_backends(text)
    out["reads"] = sorted("%s (%s)" % (c["key_env"], n) for n, c in b.items() if c["enabled"] and c["key_env"])
    out["literal"] = any(c["literal_key"] for c in b.values())
    rtext = host.read_text(release)
    if rtext is not None:
        rb = ap.parse_llm_backends(rtext)
        out["release_present"] = True
        out["release_literal"] = any(c["literal_key"] for c in rb.values())
        if names is not None:
            out["release_usable"] = sorted("%s (%s)" % (rb[n]["key_env"] or "literal", n)
                                           for n in ap.usable_backends(rb, names))
    if names is None:
        out["detail"] = "env file not readable for key names; not checked"
        return out
    out["usable"] = sorted("%s (%s)" % (b[n]["key_env"] or "literal", n) for n in ap.usable_backends(b, names))
    enabled = [n for n, c in b.items() if c["enabled"]]
    if not enabled:
        out["status"], out["detail"] = "ok", "no backend is enabled in this config"
    elif out["usable"]:
        out["status"], out["detail"] = "ok", "uses " + ", ".join(out["usable"])
    else:
        out["status"] = "mismatch"
        out["detail"] = "reads %s, but node.env sets none of them" % (", ".join(
            sorted({c["key_env"] for c in b.values() if c["enabled"] and c["key_env"]})) or "no variables")
    return out


def llm_names(names, extra=()):
    want = set(doctor.LLM_KEY_NAMES) | set(extra)
    return sorted(n for n in (names or ()) if n in want)


# --- the run ----------------------------------------------------------------------
class Step:
    """One thing the upgrade does. The dry run prints this list; the real run executes it."""

    def __init__(self, phase, desc, argv=None, fn=None, cwd=None, show=None, ok_rc=(0,)):
        self.phase, self.desc, self.argv, self.fn, self.cwd = phase, desc, argv, fn, cwd
        self.show, self.ok_rc = show, ok_rc

    def render(self):
        if self.argv:
            cmd = " ".join(_q(a) for a in self.argv)
            return "%s\n       $ %s%s" % (self.desc, ("(cd %s && " % self.cwd) if self.cwd else "",
                                          cmd + (")" if self.cwd else ""))
        return self.desc + (("\n       = " + self.show) if self.show else "")


def _q(a):
    return a if re.match(r"^[A-Za-z0-9_./:=+@%^,-]+$", a) else "'%s'" % a.replace("'", "'\\''")


class Upgrader:
    def __init__(self, args, host, out=None):
        self.a, self.h = args, host
        self.out = out or sys.stdout
        self.install = os.path.normpath(args.install_dir)
        self.current = os.path.join(self.install, "current")
        self.state_dir = os.path.normpath(args.state_dir)
        self.state_path = os.path.join(self.state_dir, "state.json")
        self.run_id = None
        self.log_path = None
        self.checks = []
        self._lock_fh = None
        self._steps = []
        host.log_fn = self.log

    # --- output -------------------------------------------------------------
    def say(self, text=""):
        try:
            print(text, file=self.out, flush=True)
        except (OSError, ValueError):
            pass       # terminal gone (SSH dropped): keep going, the run log still has it
        self.log(text)

    def log(self, text):
        if self.log_path and not self.a.dry_run:
            try:
                with open(self.log_path, "a") as fh:
                    fh.write("%s %s\n" % (time.strftime("%H:%M:%S", time.gmtime(self.h.now())), text))
            except OSError:
                pass

    def check(self, status, title, detail, fix=""):
        self.checks.append((status, title, detail, fix))
        tag = {"pass": "[PASS]", "warn": "[WARN]", "fail": "[FAIL]", "skip": "[SKIP]", "info": "[INFO]"}[status]
        self.say("  %s %s: %s" % (tag, title, detail))
        if fix and status in (WARN, FAIL):
            self.say("         Fix: " + fix)

    # --- state ----------------------------------------------------------------
    def load_state(self):
        try:
            with open(self.state_path) as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None

    def save_state(self, st):
        if self.a.dry_run:
            return
        os.makedirs(self.state_dir, mode=0o700, exist_ok=True)
        tmp = self.state_path + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(st, fh, indent=2, sort_keys=True)
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.state_path)
        with open(os.path.join(self.state_dir, "history.jsonl"), "a") as fh:
            fh.write(json.dumps({"t": int(self.h.now()), "run_id": st.get("run_id"),
                                 "phase": st.get("phase"), "from": st.get("from_version"),
                                 "to": st.get("to_version")}) + "\n")

    def lock(self):
        if self.a.dry_run:
            return
        os.makedirs(self.state_dir, mode=0o700, exist_ok=True)
        self._lock_fh = open(os.path.join(self.state_dir, "lock"), "w")
        try:
            fcntl.flock(self._lock_fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Abort("another glv-upgrade run is in progress (lock held: %s/lock)" % self.state_dir)

    def unlock(self):
        if self._lock_fh:
            try:
                fcntl.flock(self._lock_fh, fcntl.LOCK_UN)
                self._lock_fh.close()
            except (OSError, ValueError):
                pass
            self._lock_fh = None

    def new_run(self):
        self.run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(self.h.now()))
        if not self.a.dry_run:
            d = os.path.join(self.state_dir, "runs", self.run_id)
            os.makedirs(d, mode=0o700, exist_ok=True)
            self.log_path = os.path.join(d, "log.txt")

    # --- facts ----------------------------------------------------------------
    def env_names(self):
        if not hasattr(self, "_names"):
            try:
                self._names = ap.env_key_names(self.h, self.a.env_file)
            except Exception:  # noqa: BLE001
                self._names = None
        return self._names

    def doctor_args(self, config=None):
        return SimpleNamespace(config=config or os.path.join(self.current, "configs/node/config.yaml"),
                               env_file=self.a.env_file, install_dir=self.install,
                               no_env_scan=False, offline=True, latest=None)

    def doctor_results(self):
        """glv-doctor's checks that say whether the node itself works."""
        ctx = doctor.Ctx(self.h, self.doctor_args())
        res = []
        for fn in (doctor.check_node, doctor.check_restarts, doctor.check_logs_fresh, doctor.check_rpc,
                   doctor.check_sync, doctor.check_health, doctor.check_metrics, doctor.check_webdriver,
                   doctor.check_envfile, doctor.check_llm, doctor.check_node_secrets):
            try:
                res.append(fn(ctx))
            except doctor.Refused:
                raise
            except Exception as e:  # noqa: BLE001
                res.append(doctor.Result(fn.__name__[6:], fn.__name__[6:], SKIP, "could not run (%s)" % type(e).__name__))
        return res

    def running_version(self):
        port = self.ops_port(os.path.join(self.current, "configs/node/config.yaml"))
        st, text, _ = self.h.http("http://127.0.0.1:%d/metrics" % port, timeout=4)
        if st == 200:
            m = re.search(r'^genlayer_node_info\{[^}]*\bversion="([^"]+)"', text or "", re.M)
            if m:
                return m.group(1)
        return None

    def ops_port(self, config_path):
        conf = doctor.parse_simple_yaml(self.h.read_text(config_path) or "")
        try:
            return int(conf.get("node.ops.port", 9153))
        except ValueError:
            return 9153

    def keystore_inventory(self, release_dir, conf_text):
        """Names, sizes, modes and mtimes of the node keystore files. lstat only: never opened."""
        dd = config_datadir(conf_text)
        base = dd if os.path.isabs(dd) else os.path.join(release_dir, dd)
        ks = os.path.normpath(os.path.join(base, config_keystoredir(conf_text)))
        inv = []
        for root, dirs, files in os.walk(ks):
            for f in sorted(files):
                p = os.path.join(root, f)
                st = self.h.lstat(p)
                if st is not None:
                    inv.append({"name": os.path.relpath(p, ks), "size": st.st_size,
                                "mode": "%o" % statmod.S_IMODE(st.st_mode), "mtime": int(st.st_mtime)})
        return ks, inv

    # =================================================================== upgrade
    def upgrade(self):
        a, h = self.a, self.h
        self.lock()
        prev = self.load_state()
        if prev and prev.get("phase") in ("switching", "verifying", "rolling_back"):
            raise Abort("the last run (%s) stopped in phase '%s'. Run `glv-upgrade status`, then "
                        "`glv-upgrade rollback` or finish it by hand before upgrading again."
                        % (prev.get("run_id"), prev.get("phase")))
        self.new_run()
        mode = "DRY RUN: nothing will be changed" if a.dry_run else "live run"
        self.say("glv-upgrade %s - %s -> %s (%s)" % (VERSION, ver_of_dir(h.realpath(self.current)) or "?",
                                                    a.version, mode))
        self.say("")
        f = self.preflight()
        if any(c[0] == FAIL for c in self.checks):
            self.say("")
            self.say("Pre-flight failed. Nothing was changed.")
            return EXIT_REFUSED
        steps = self.plan(f)
        self._steps = steps
        if a.dry_run:
            return self.print_plan(f, steps)
        return self.execute(f, steps)

    # ------------------------------------------------------------------ preflight
    def preflight(self):
        a, h = self.a, self.h
        f = SimpleNamespace()
        self.say("Pre-flight (read-only)")
        # root
        if h.is_root():
            self.check(PASS, "Running as root", "yes")
        else:
            self.check(WARN if a.dry_run else FAIL, "Running as root", "no",
                       "Run with sudo: the node service, its files and the systemd timer are root's.")
        # layout
        f.install = self.install
        if not h.islink(self.current):
            self.check(FAIL, "Install layout", "%s is not a symlink" % self.current,
                       "glv-upgrade needs the kit's layout: /opt/genlayer/<version>/ with "
                       "/opt/genlayer/current pointing at it (docs/OPERATIONS.md).")
            return f
        f.old_dir = h.realpath(self.current)
        f.old_ver = ver_of_dir(f.old_dir)
        if os.path.dirname(f.old_dir) != os.path.realpath(self.install) or not h.isdir(f.old_dir):
            self.check(FAIL, "Install layout", "current points at %s, not a release folder in %s"
                       % (f.old_dir, self.install), "Point current at /opt/genlayer/<version>.")
            return f
        if not h.exists(os.path.join(f.old_dir, "bin/genlayernode")):
            self.check(FAIL, "Install layout", "%s has no bin/genlayernode" % f.old_dir)
            return f
        self.check(PASS, "Install layout", "current -> %s" % f.old_dir)
        # versions
        f.new_ver = a.version
        if not ver_key(f.new_ver):
            self.check(FAIL, "Target version", "%r is not a release name like v0.6.2" % f.new_ver)
            return f
        if not f.old_ver:
            self.check(WARN, "Target version", "cannot read a version from %s; compare by hand"
                       % os.path.basename(f.old_dir))
        elif f.new_ver == f.old_ver:
            self.check(FAIL, "Target version", "%s is already running" % f.new_ver)
        elif ver_key(f.new_ver) < ver_key(f.old_ver) and not a.allow_downgrade:
            self.check(FAIL, "Target version", "%s is older than %s" % (f.new_ver, f.old_ver),
                       "To go back to a release you upgraded from, use `glv-upgrade rollback`. "
                       "For a fresh downgrade pass --allow-downgrade (the data folder may not be "
                       "readable by an older release).")
        else:
            self.check(PASS, "Target version", "%s -> %s" % (f.old_ver or "?", f.new_ver))
        f.new_dir = os.path.join(self.install, f.new_ver)
        # unit file: the symlink only matters if systemd runs the node through it
        ut = h.unit_text(a.unit_file)
        cur = self.current
        if ut is None:
            self.check(FAIL, "systemd unit", "cannot read %s" % a.unit_file,
                       "Install the kit's systemd/genlayer-node.service, or pass --unit-file.")
        else:
            wd = re.search(r"^WorkingDirectory=(\S+)", ut, re.M)
            ex = re.search(r"^ExecStart=(.+)$", ut, re.M)
            if not wd or os.path.normpath(wd.group(1)) != cur or not ex or cur + "/" not in ex.group(1):
                self.check(FAIL, "systemd unit", "WorkingDirectory/ExecStart do not run the node from %s"
                           % cur, "Switching the symlink would not change what systemd runs. Use the "
                           "kit's unit (WorkingDirectory=%s, ExecStart=%s/bin/genlayernode ...)." % (cur, cur))
            else:
                self.check(PASS, "systemd unit", "runs the node from %s" % cur)
        # failover standby
        rc, out = h.run(["systemctl", "show", NODE_UNIT, "-p", "UnitFileState", "--value"])
        if h.exists("/etc/clarke-failover.env") or out.strip() == "masked":
            self.check(FAIL, "Not a failover standby", "this server looks like a standby or a fenced "
                       "primary (/etc/clarke-failover.env exists or the unit is masked)",
                       "Upgrade the active primary first, then the standby by hand after failback.")
        else:
            self.check(PASS, "Not a failover standby", "no failover marker")
        # config + data
        conf_path = os.path.join(f.old_dir, "configs/node/config.yaml")
        f.old_conf = h.read_text(conf_path)
        if f.old_conf is None:
            self.check(FAIL, "Node config", "cannot read %s" % conf_path)
            return f
        f.datadir = config_datadir(f.old_conf)
        f.old_data = data_root(f.old_dir, f.datadir)
        f.new_data = data_root(f.new_dir, f.datadir)
        f.data_mode = a.data if f.old_data else "shared"
        if f.old_data is None:
            self.check(PASS, "Data folder", "datadir %s is outside the release folder; nothing to move"
                       % f.datadir)
        elif not h.isdir(f.old_data):
            self.check(WARN, "Data folder", "%s does not exist; the new release will start without data"
                       % f.old_data)
            f.data_mode = "none"
        else:
            self.check(PASS, "Data folder", "%s (%s), will be %s" % (
                f.old_data, "datadir %s" % f.datadir, {"move": "moved (rename, instant)",
                                                       "copy": "copied (old copy kept)",
                                                       "fresh": "left behind; the new release syncs from scratch"}[a.data]))
        f.ks_dir, f.ks_inv = self.keystore_inventory(f.old_dir, f.old_conf)
        if f.ks_inv:
            self.check(PASS, "Node keystore", "%d file(s) in %s (names and sizes only)" % (len(f.ks_inv), f.ks_dir))
            if a.data == "fresh" and f.old_data and f.ks_dir.startswith(f.old_data + os.sep):
                self.check(FAIL, "Node keystore", "--data fresh would leave the operator keystore "
                           "behind, so the new node could not sign", "Use --data move (default) or copy.")
        else:
            self.check(WARN, "Node keystore", "no files in %s; is the operator imported?" % f.ks_dir,
                       "Import it with the kit's import-operator.sh before relying on this node.")
        # target folder
        f.resume = False
        f.resume_stage = None
        if h.exists(f.new_dir):
            mark = os.path.join(f.new_dir, STAGED_MARK)
            if h.exists(mark) and not a.restage:
                f.resume = True
                try:
                    with open(mark) as fh:
                        f.resume_stage = json.load(fh).get("stage", "extracted")
                except (OSError, ValueError):
                    f.resume_stage = "extracted"
                self.check(INFO, "Release folder", "%s was staged by an earlier glv-upgrade run; "
                           "it will be checked and reused (pass --restage to stage it again)" % f.new_dir)
            elif a.restage and h.exists(mark):
                self.check(INFO, "Release folder", "%s will be renamed aside (never deleted) and staged again" % f.new_dir)
            else:
                self.check(FAIL, "Release folder", "%s already exists and was not staged by glv-upgrade"
                           % f.new_dir, "Move it aside yourself (for example `mv %s %s.manual`) and run again."
                           % (f.new_dir, f.new_dir))
        if f.new_data and h.exists(f.new_data) and not f.resume and f.data_mode in ("move", "copy"):
            pass  # only possible when resuming; checked again before the switch
        # tarball names and source
        f.arch = a.arch
        f.tgz_name, f.sums_name = tar_names(f.new_ver, f.arch)
        f.tgz = os.path.abspath(a.tarball) if a.tarball else os.path.join(self.install, f.tgz_name)
        f.sums = os.path.abspath(a.sums) if a.sums else os.path.join(os.path.dirname(f.tgz), f.sums_name)
        f.bundle = f.sums + ".sigstore.json"
        f.base = (a.base_url or DEFAULT_BASE).format(arch=f.arch, version=f.new_ver).rstrip("/")
        f.download = not h.exists(f.tgz)
        f.download_sums = not h.exists(f.sums) and not a.tarball and not a.sums
        if a.tarball and f.download:
            self.check(FAIL, "Release tarball", "%s not found" % f.tgz)
        elif f.download or f.download_sums:
            if not f.base.startswith("https://"):
                self.check(FAIL, "Release tarball", "download address must be https: %s" % f.base)
            elif not h.which("curl"):
                self.check(FAIL, "Release tarball", "curl is needed to download %s" % f.tgz_name)
            else:
                self.check(PASS, "Release tarball", "will download %s/%s%s" % (
                    f.base, f.tgz_name, " and its SHA256SUMS" if f.download_sums else ""))
            if a.arch != "amd64":
                self.check(WARN, "Release tarball", "only the amd64 download path is confirmed by the kit; "
                           "%s is assumed to follow the same pattern" % a.arch)
        else:
            self.check(PASS, "Release tarball", "%s is already here; it will be verified" % f.tgz)
        # checksum now, if both files are local (read-only)
        f.verified = None
        if not f.download and (not f.download_sums or a.tarball):
            self.verify_checksum(f, final=False)
        # disk
        d = h.disk(self.install)
        need = 6 * 1024 ** 3
        if not f.download:
            try:
                need = max(need, 4 * os.path.getsize(f.tgz) + 2 * 1024 ** 3)
            except OSError:
                pass
        if f.data_mode == "copy" and f.old_data:
            f.data_bytes = h.tree_size(f.old_data)
            need += int(f.data_bytes * 1.1)
        if d is None:
            self.check(WARN, "Free disk", "could not read free space on %s" % self.install)
        elif d[1] < need:
            self.check(FAIL, "Free disk", "%.1f GB free, need about %.1f GB" % (d[1] / 1e9, need / 1e9),
                       "Free space first (docker image prune; old release folders you no longer need). "
                       "--data move needs no extra room for the data folder.")
        else:
            self.check(PASS, "Free disk", "%.1f GB free, need about %.1f GB" % (d[1] / 1e9, need / 1e9))
        # tools
        missing = [p for p in ("tar", "python3") if not h.which(p)]
        if missing:
            self.check(FAIL, "Tools", "missing: %s" % ", ".join(missing))
        if not a.no_deadman and not h.which("systemd-run"):
            self.check(FAIL, "Dead-man rollback", "systemd-run is missing, so a rollback cannot be armed "
                       "against this process dying mid-switch", "Pass --no-deadman to go without it.")
        elif a.no_deadman:
            self.check(WARN, "Dead-man rollback", "turned off with --no-deadman")
        else:
            self.check(PASS, "Dead-man rollback", "systemd-run is available")
        # env key names
        names = self.env_names()
        if names is None:
            self.check(WARN, "Env key names", "could not list the variable names in %s" % a.env_file)
        else:
            need_names = [n for n in (doctor.RPC_KEY_NAME, doctor.PASSWORD_NAME) if n not in names]
            llm = llm_names(names)
            if need_names:
                self.check(WARN, "Env key names", "missing: %s (values were not read)" % ", ".join(need_names))
            else:
                self.check(PASS, "Env key names", "RPC key and node password set; LLM key names: %s "
                           "(values never read)" % (", ".join(llm) or "none"))
        # old LLM config: remember how the operator had it
        old_root = config_root_dir(f.old_conf)
        f.old_genvm = os.path.normpath(os.path.join(f.old_dir, old_root)) if not os.path.isabs(old_root) else old_root
        f.old_llm = llm_assess(h, os.path.join(f.old_genvm, "config", LLM_ACTIVE),
                               os.path.join(f.old_genvm, "config", LLM_RELEASE), names)
        f.old_used_release_cfg = False
        try:
            if f.old_llm["release_present"] and not f.old_llm["literal"] and \
                    h.sha256(f.old_llm["active"]) == h.sha256(f.old_llm["release"]):
                f.old_used_release_cfg = True
        except (OSError, Refused):
            pass
        self.check({"ok": PASS, "mismatch": WARN}.get(f.old_llm["status"], INFO), "LLM config (old release)",
                   f.old_llm.get("detail", "") + ("; it is the release config (the incident fix was applied)"
                                                  if f.old_used_release_cfg else ""))
        # baseline health
        f.baseline = {r.id: r.status for r in self.doctor_results()}
        f.was_running = f.baseline.get("node.running") == PASS
        bad = sorted(k for k, v in f.baseline.items() if v == FAIL)
        self.check(PASS if not bad else WARN, "Health before upgrade",
                   "node %s; %s" % ("running" if f.was_running else "NOT running",
                                    "no failing glv-doctor node checks" if not bad else
                                    "already failing: " + ", ".join(bad) + " (not counted against the upgrade)"))
        f.tar_facts = None
        if not f.download and f.verified:
            try:
                f.tar_facts = inspect_tarball(f.tgz)
                self.tar_facts_check(f)
            except (Refused, tarfile.TarError, OSError) as e:
                self.check(FAIL, "Tarball contents", str(e))
        return f

    def verify_checksum(self, f, final=True):
        h = self.h
        try:
            with open(f.sums) as fh:
                sums = fh.read(1 << 20)
        except OSError:
            if self.a.allow_unverified:
                self.check(WARN, "Checksum", "no %s; continuing UNVERIFIED (--allow-unverified)" % f.sums_name)
                f.verified = "unverified"
                return True
            self.check(FAIL, "Checksum", "no %s next to the tarball" % f.sums_name,
                       "Download it from the same release folder. Only pass --allow-unverified for an "
                       "old release that predates release signing.")
            return False
        want = sums_entry(sums, f.tgz_name if not self.a.tarball else os.path.basename(f.tgz))
        if not want:
            self.check(FAIL, "Checksum", "%s has no line for %s; refusing an unlisted tarball"
                       % (f.sums_name, os.path.basename(f.tgz)))
            return False
        got = h.sha256(f.tgz)
        if got != want:
            self.check(FAIL, "Checksum", "MISMATCH for %s: expected %s..., got %s..."
                       % (os.path.basename(f.tgz), want[:12], got[:12]),
                       "Do not install it. Delete the download, fetch it again, and report it if it persists.")
            return False
        f.verified = got
        self.check(PASS, "Checksum", "%s matches %s (sha256 %s...)" % (os.path.basename(f.tgz), f.sums_name, got[:12]))
        if h.exists(f.bundle) and h.which("cosign"):
            if final:
                rc, out = h.change(["cosign", "verify-blob", "--bundle", f.bundle,
                                    "--certificate-identity-regexp", COSIGN_IDENTITY,
                                    "--certificate-oidc-issuer", COSIGN_ISSUER, f.sums])
                if rc != 0:
                    self.check(FAIL, "Signature", "cosign could not verify %s: it was not produced by the "
                               "genlayer-node release workflow" % f.sums_name, "Do not install this tarball.")
                    return False
                self.check(PASS, "Signature", "cosign verified %s" % f.sums_name)
            else:
                self.check(INFO, "Signature", "cosign and the .sigstore.json bundle are present; checked in the live run")
        elif h.exists(f.bundle):
            self.check(WARN, "Signature", "cosign is not installed: the checksum file's signature is not checked")
        else:
            self.check(INFO, "Signature", "no .sigstore.json bundle beside %s; checksum only" % f.sums_name)
        return True

    def tar_facts_check(self, f):
        t = f.tar_facts
        if not t["has_node_bin"] or not t["has_config"]:
            raise Refused("this is not a node release tarball (no bin/genlayernode or configs/node/config.yaml)")
        if len(t["genvm_dirs"]) != 1:
            raise Refused("expected exactly one GenVM tree under opt/genvm, found %d" % len(t["genvm_dirs"]))
        if t["has_data"]:
            raise Refused("the tarball ships a data/ folder; refusing to mix it with your node data")
        f.genvm_name = next(iter(t["genvm_dirs"]))
        self.llm_preview(f)
        self.check(PASS, "Tarball contents", "%d entries, safe paths, GenVM %s%s" % (
            t["members"], f.genvm_name, ", LLM release config present" if LLM_RELEASE in t["llm_files"]
            else ", no LLM release config"))

    def llm_preview(self, f):
        """Before anything is extracted: read the new release's two LLM configs straight from the
        tarball and run the incident check on them."""
        class _Mem:
            def __init__(s, files):
                s.files = files

            def read_text(s, p, limit=0):
                return s.files.get(p)
        base = "opt/genvm/%s/config/" % f.genvm_name
        files = {}
        for n in (LLM_ACTIVE, LLM_RELEASE):
            try:
                files["tar:" + n] = read_tar_member(f.tgz, base + n)
            except (tarfile.TarError, OSError):
                files["tar:" + n] = None
        r = llm_assess(_Mem(files), "tar:" + LLM_ACTIVE, "tar:" + LLM_RELEASE, self.env_names())
        f.llm_preview = r
        if r["status"] == "mismatch":
            fixable = r["release_usable"] and not r["release_literal"] and not r["literal"]
            self.check(WARN, "LLM config (new release)", "as shipped it %s - the incident. %s" % (
                r["detail"], ("The release config would use %s; the run applies it with --llm-fix release "
                              "(or asks)." % ", ".join(r["release_usable"])) if fixable else
                "No shipped config would work with your keys."),
                "Pass --llm-fix release (recommended) so the run fixes it before the switch." if fixable
                else "Add a key the config reads to node.env (bash /root/setllm.sh writes OPENROUTERKEY).")
        elif r["status"] == "ok":
            self.check(PASS, "LLM config (new release)", "as shipped it " + r["detail"])
        else:
            self.check(INFO, "LLM config (new release)", r.get("detail", "not checked"))

    # ------------------------------------------------------------------ plan
    def plan(self, f):
        """The full list of steps. Values that are only known after extraction are shown as
        <placeholders> in a dry run without a local tarball."""
        a = self.a
        S = []
        gname = getattr(f, "genvm_name", None) or "<genvm-version>"
        genvm = os.path.join(f.new_dir, "opt/genvm", gname)
        nb = os.path.join(f.new_dir, "bin/genlayernode")
        self.h.expected_bins = {nb}
        if f.download:
            S.append(Step("fetch", "Download the release tarball",
                          ["curl", "-fL", "--retry", "3", "--proto", "=https", "-o", f.tgz, "%s/%s" % (f.base, f.tgz_name)]))
        if f.download_sums:
            S.append(Step("fetch", "Download its checksum file",
                          ["curl", "-fL", "--retry", "3", "--proto", "=https", "-o", f.sums, "%s/%s" % (f.base, f.sums_name)]))
        S.append(Step("verify", "Check the tarball's SHA-256 against %s (and its cosign signature if "
                      "possible), then list its members and refuse absolute paths, '..', devices "
                      "and links that leave the release" % f.sums_name, fn=self.s_verify))
        if a.restage and getattr(f, "resume", False) is False and self.h.exists(os.path.join(f.new_dir, STAGED_MARK)):
            S.append(Step("stage", "Rename the earlier staged folder aside (nothing is deleted)",
                          fn=self.s_restage, show="%s -> %s.glv-aside-%s" % (f.new_dir, f.new_dir, self.run_id)))
        if not f.resume:
            S.append(Step("stage", "Create the release folder next to the old one", fn=self.s_mkdir, show=f.new_dir))
            S.append(Step("stage", "Extract the tarball (same flags as the kit's install.sh)",
                          ["tar", "-xzf", f.tgz, "-C", f.new_dir, "--strip-components=1"]))
        S.append(Step("stage", "Check the extracted tree: bin/genlayernode and exactly one GenVM tree",
                      fn=self.s_check_tree))
        S.append(Step("stage", "Mark the folder as ours (a later run resumes it instead of refusing it)",
                      fn=lambda f: self.s_mark(f, "extracted") if f.resume_stage != "setup-done" else True,
                      show=os.path.join(f.new_dir, STAGED_MARK)))
        S.append(Step("config", "Keep the release's own config.yaml for reference",
                      fn=self.s_keep_example, show="configs/node/config.yaml -> configs/node/config.yaml.release-example"))
        S.append(Step("config", "Carry over your config.yaml and protocol-manifest.json from %s" % (f.old_ver or "the old release"),
                      fn=self.s_carry_config,
                      show="%s/configs/node/{config.yaml,protocol-manifest.json} -> %s/configs/node/" % (f.old_dir, f.new_dir)))
        S.append(Step("config", "Point genvm.root_dir at the packaged GenVM (same rule as the node's install.sh)",
                      fn=self.s_root_dir, show="root_dir: ./opt/genvm/current if that link exists, "
                      "else ./opt/genvm/%s" % gname))
        S.append(Step("config", "List settings the new release's example config has and yours does not",
                      fn=self.s_config_diff))
        if f.resume_stage != "setup-done":
            if a.legacy_genvm_setup:
                S.append(Step("genvm", "Run GenVM setup from the REAL release folder (not the symlink)",
                              [sys.executable, os.path.join(genvm, "bin/setup.py")], cwd=f.new_dir))
            else:
                S.append(Step("genvm", "Run GenVM's host setup from the REAL release folder (as the node's install.sh)",
                              [sys.executable, os.path.join(genvm, "bin/setup.py"), "--precompile", "false"], cwd=f.new_dir))
                if not a.no_precompile:
                    S.append(Step("genvm", "Precompile GenVM now, while the old node still runs, so the "
                                  "first start does not spend minutes precompiling",
                                  [nb, "doctor", "precompile", "--genvm-root", genvm], cwd=f.new_dir))
            S.append(Step("genvm", "Record that GenVM setup finished", fn=lambda f: self.s_mark(f, "setup-done")))
        S.append(Step("llm", "Incident check: does the new release's active LLM config read a key that "
                      "node.env sets? (names only) If not: %s" % {
                          "ask": "ask which fix to apply", "release": "copy %s over %s" % (LLM_RELEASE, LLM_ACTIVE),
                          "carry": "carry the old release's LLM config over", "none": "continue anyway (--llm-fix none)"}[a.llm_fix],
                      fn=self.s_llm, show="%s/config/%s" % (genvm, LLM_ACTIVE)))
        S.append(Step("backup", "Back up config.yaml, protocol manifest, both LLM configs (unless one "
                      "holds a literal key), the unit file, keystore METADATA and env key NAMES, "
                      "each with its SHA-256", fn=self.s_backup,
                      show=os.path.join(self.state_dir, "backups", self.run_id or "<run>")))
        if a.no_window:
            S.append(Step("window", "Maintenance window check skipped (--no-window)", fn=lambda f: True))
        else:
            S.append(Step("window", "Wait for a quiet moment (up to %d min): no GenVM executions or consensus "
                          "submissions in %d s, not within %d min after an epoch starts or %d min before the "
                          "next can begin" % (a.max_wait // 60, a.sample, a.epoch_margin_after // 60,
                                              a.epoch_margin_before // 60), fn=self.s_window))
        if not a.yes:
            S.append(Step("confirm", "Ask you to type the version to start the switch", fn=self.s_confirm))
        dm = "glv-upgrade-deadman-%s" % (self.run_id or "<run>")
        if not a.no_deadman:
            S.append(Step("switch", "Arm the dead-man timer: if this process dies, systemd rolls back "
                          "in %d s" % (a.max_downtime + 120), self.deadman_argv(dm)))
        S.append(Step("switch", "Stop the node (downtime starts)", ["systemctl", "stop", NODE_UNIT]))
        if f.data_mode == "move":
            S.append(Step("switch", "Move the data folder (holds the node keystore) to the new release",
                          fn=self.s_data, show="%s -> %s" % (f.old_data, f.new_data)))
        elif f.data_mode == "copy":
            S.append(Step("switch", "Copy the data folder to the new release (the old copy stays)",
                          ["cp", "-a", f.old_data, f.new_data]))
        S.append(Step("switch", "Swap the symlink in one atomic rename",
                      fn=self.s_symlink, show="%s -> %s" % (self.current, f.new_dir)))
        S.append(Step("switch", "Record the version", fn=self.s_version_file,
                      show="%s/VERSION = %s" % (self.install, f.new_ver)))
        S.append(Step("switch", "Start the node", ["systemctl", "start", NODE_UNIT]))
        S.append(Step("verify", "Verify for up to %d s: service active, /health 200, version %s reported, "
                      "glv-doctor node checks show no new failure, keystore files present, no LLM "
                      "key errors in the journal. On failure: automatic rollback%s" % (
                          a.max_downtime, f.new_ver, " is OFF (--no-auto-rollback)" if a.no_auto_rollback else ""),
                      fn=self.s_verify_new))
        if not a.no_deadman:
            S.append(Step("done", "Disarm the dead-man timer", ["systemctl", "stop", dm + ".timer"], ok_rc=(0, 1, 5)))
        return S

    def deadman_argv(self, unit):
        return ["systemd-run", "--unit", unit, "--on-active=%ds" % (self.a.max_downtime + 120),
                "--timer-property=AccuracySec=1s", sys.executable, THIS_FILE, "rollback",
                "--if-unfinished", unit[len("glv-upgrade-deadman-"):], "--install-dir", self.install,
                "--state-dir", self.state_dir, "--unit-file", self.a.unit_file]
        # node.env is deliberately not passed: the gate refuses any argument naming it, and the
        # rollback finds it at its default place (<install-dir>/node.env)

    def print_plan(self, f, steps):
        self.say("")
        self.say("Plan (%d steps). This is the exact list the live run executes." % len(steps))
        phase = None
        for i, s in enumerate(steps, 1):
            if s.phase != phase:
                phase = s.phase
                self.say("")
                self.say("  [%s]" % phase)
            self.say("  %2d. %s" % (i, s.render()))
        self.say("")
        if not self.a.no_window and not self.a.offline:
            self.say("Maintenance window, evaluated once now (the live run waits for it):")
            ok, _ = self.evaluate_window(f)
            self.say("  -> %s" % ("a quiet moment: the switch would start now" if ok else
                                  "not quiet now: the live run would wait up to %d min" % (self.a.max_wait // 60)))
            self.say("")
        self.say("Rollback after a live run:  sudo glv-upgrade rollback")
        self.say("DRY RUN: nothing was changed, nothing was downloaded, no service was touched.")
        return EXIT_OK

    # ------------------------------------------------------------------ execute
    def execute(self, f, steps):
        a = self.a
        st = {"run_id": self.run_id, "phase": "staging", "from_version": f.old_ver, "from_dir": f.old_dir,
              "to_version": f.new_ver, "to_dir": f.new_dir, "data_mode": f.data_mode,
              "old_data": f.old_data, "new_data": f.new_data, "data_moved": False, "switched": False,
              "keystore": f.ks_inv, "keystore_dir": f.ks_dir, "started": int(self.h.now()),
              "was_running": f.was_running, "baseline": f.baseline, "deadman": None if a.no_deadman else "glv-upgrade-deadman-%s" % self.run_id}
        self.st, self.f = st, f
        self.save_state(st)
        self.say("")
        self.say("Run %s. Log: %s" % (self.run_id, self.log_path))
        old_handlers = {}
        try:
            for i, s in enumerate(steps, 1):
                if s.phase == "switch" and st["phase"] == "staging":
                    st["phase"] = "switching"
                    self.save_state(st)
                    for sig in (signal.SIGINT, signal.SIGTERM):
                        old_handlers[sig] = signal.signal(sig, _raise_interrupted)
                    old_handlers[signal.SIGHUP] = signal.signal(signal.SIGHUP, signal.SIG_IGN)
                self.say("")
                self.say("[%d/%d] %s" % (i, len(steps), s.desc.split(". ")[0]))
                if s.argv:
                    if s.argv[0] == "systemd-run":     # run id is known now
                        s.argv = self.deadman_argv(st["deadman"])
                    self.say("  $ " + " ".join(_q(x) for x in s.argv))
                    rc, out = self.h.change(s.argv, cwd=s.cwd)
                    if rc not in s.ok_rc:
                        tail = (out or "").strip().splitlines()[-5:]
                        raise Abort("step failed (exit %d): %s%s" % (rc, s.desc.split(". ")[0],
                                                                       "".join("\n    " + t for t in tail)))
                    if s.argv[:2] == ["systemctl", "stop"] and s.argv[2] == NODE_UNIT:
                        self.wait_stopped()
                    if s.argv[:2] == ["cp", "-a"]:
                        st["data_copied"] = True
                        self.save_state(st)
                else:
                    if s.fn(f) is False:
                        raise Abort("stopped at: %s" % s.desc.split(". ")[0])
            st["phase"] = "done"
            st["finished"] = int(self.h.now())
            self.save_state(st)
            self.summary_ok(f)
            return EXIT_OK
        except (Abort, Refused, Interrupted, OSError) as e:
            why = "interrupted" if isinstance(e, Interrupted) else str(e)
            self.say("")
            self.say("STOPPED: %s" % why)
            if st["phase"] == "staging":
                st["phase"] = "aborted"
                st["reason"] = why[:300]
                self.save_state(st)
                self.say("The running node was not touched. The staged folder %s is kept; a later "
                         "run reuses it." % f.new_dir if self.h.exists(f.new_dir) else
                         "The running node was not touched.")
                return EXIT_REFUSED
            if a.no_auto_rollback and st["phase"] == "verifying":
                st["phase"] = "verify_failed"
                st["reason"] = why[:300]
                self.save_state(st)
                self.say("Automatic rollback is off. The new release stays in place. Roll back with: "
                         "sudo glv-upgrade rollback")
                return EXIT_ROLLED_BACK
            self.say("Rolling back to %s ..." % f.old_ver)
            st["reason"] = why[:300]
            return self.rollback_from_state(st, auto=True)
        finally:
            for sig, hd in old_handlers.items():
                try:
                    signal.signal(sig, hd)
                except (TypeError, ValueError):
                    pass

    def wait_stopped(self):
        deadline = self.h.now() + 90
        while self.h.now() < deadline:
            rc, out = self.h.run(["systemctl", "is-active", NODE_UNIT])
            if out.strip() != "active":
                self.say("  node is %s" % (out.strip() or "stopped"))
                return
            self.h.sleep(2)
        raise Abort("the node did not stop within 90 s")

    # --- step functions (each returns False or raises to stop) ----------------
    def s_verify(self, f):
        if not self.verify_checksum(f, final=True):
            return False
        f.tar_facts = inspect_tarball(f.tgz)
        self.tar_facts_check(f)
        gname = f.genvm_name
        # refresh the placeholders in later steps now that the GenVM folder name is known
        self.h.expected_bins = {os.path.join(f.new_dir, "bin/genlayernode")}
        for s in self.steps_ref():
            if s.argv:
                s.argv = [x.replace("<genvm-version>", gname) for x in s.argv]
        d = self.h.disk(self.install)
        try:
            need = 3 * os.path.getsize(f.tgz) + 1024 ** 3
        except OSError:
            need = 0
        if d and d[1] < need:
            raise Abort("only %.1f GB free; extracting needs about %.1f GB" % (d[1] / 1e9, need / 1e9))
        return True

    def steps_ref(self):
        return getattr(self, "_steps", [])

    def s_restage(self, f):
        self.h.rename(f.new_dir, "%s.glv-aside-%s" % (f.new_dir, self.run_id))
        f.resume, f.resume_stage = False, None
        return True

    def s_mkdir(self, f):
        self.h.makedirs(f.new_dir)
        return True

    def s_check_tree(self, f):
        h = self.h
        if not h.exists(os.path.join(f.new_dir, "bin/genlayernode")):
            raise Abort("extracted tree has no bin/genlayernode")
        dirs = [d for d in h.listdir(os.path.join(f.new_dir, "opt/genvm"))
                if h.isdir(os.path.join(f.new_dir, "opt/genvm", d)) and not h.islink(os.path.join(f.new_dir, "opt/genvm", d))]
        if len(dirs) != 1:
            raise Abort("expected exactly one GenVM tree under opt/genvm, found %d" % len(dirs))
        f.genvm_name = dirs[0]
        f.new_genvm = os.path.join(f.new_dir, "opt/genvm", dirs[0])
        if f.new_data and h.exists(f.new_data) and f.data_mode in ("move", "copy"):
            if h.listdir(f.new_data):
                raise Abort("%s already has a data folder; refusing to mix data" % f.new_dir)
            os.rmdir(f.new_data)
        self.say("  GenVM tree: opt/genvm/%s" % dirs[0])
        return True

    def s_keep_example(self, f):
        cfg = os.path.join(f.new_dir, "configs/node/config.yaml")
        ex = cfg + ".release-example"
        if not self.h.exists(ex) and self.h.exists(cfg):
            self.h.copy_file(cfg, ex)
        return True

    def s_carry_config(self, f):
        h = self.h
        src_dir = os.path.join(f.old_dir, "configs/node")
        dst_dir = os.path.join(f.new_dir, "configs/node")
        h.makedirs(dst_dir)
        h.copy_file(os.path.join(src_dir, "config.yaml"), os.path.join(dst_dir, "config.yaml"))
        mf = os.path.join(src_dir, "protocol-manifest.json")
        if h.exists(mf):
            shipped = os.path.join(dst_dir, "protocol-manifest.json")
            if h.exists(shipped) and h.sha256(shipped) != h.sha256(mf):
                h.copy_file(shipped, shipped + ".release")
                self.say("  note: the release ships a different protocol-manifest.json; yours is kept, "
                         "the release's is saved as protocol-manifest.json.release. Check the release "
                         "notes for which one the network needs.")
            h.copy_file(mf, shipped)
        return True

    def s_root_dir(self, f):
        h = self.h
        cfg = os.path.join(f.new_dir, "configs/node/config.yaml")
        text = h.read_text(cfg) or ""
        cur_link = os.path.join(f.new_dir, "opt/genvm/current")
        target = "current" if h.islink(cur_link) and os.path.basename(os.readlink(cur_link).rstrip("/")) == f.genvm_name \
            else f.genvm_name
        old = config_root_dir(text)
        if os.path.isabs(old):
            self.say("  note: root_dir was absolute (%s); it now points inside the new release" % old)
        new_text = set_root_dir(text, "./opt/genvm/%s" % target)
        if new_text != text:
            h.write_text(cfg, new_text, mode=statmod.S_IMODE(os.stat(cfg).st_mode))
        self.say("  genvm.root_dir: ./opt/genvm/%s" % target)
        f.new_genvm_root = os.path.normpath(os.path.join(f.new_dir, "opt/genvm", target))
        return True

    def s_config_diff(self, f):
        h = self.h
        ex = doctor.parse_simple_yaml(h.read_text(os.path.join(f.new_dir, "configs/node/config.yaml.release-example")) or "")
        ours = doctor.parse_simple_yaml(h.read_text(os.path.join(f.new_dir, "configs/node/config.yaml")) or "")
        missing = sorted(k for k in ex if k not in ours and not any(o.startswith(k + ".") for o in ours))
        if missing:
            self.say("  The release example config has %d setting(s) yours does not (defaults apply; "
                     "read the release notes):" % len(missing))
            for k in missing[:15]:
                self.say("    + %s" % k)
            if len(missing) > 15:
                self.say("    ... and %d more (diff configs/node/config.yaml.release-example)" % (len(missing) - 15))
        else:
            self.say("  no new settings in the release example config")
        f.config_new_keys = missing
        return True

    def s_llm(self, f):
        h, a = self.h, self.a
        root = getattr(f, "new_genvm_root", None) or os.path.join(f.new_dir, "opt/genvm/current")
        active = os.path.join(root, "config", LLM_ACTIVE)
        release = os.path.join(root, "config", LLM_RELEASE)
        names = self.env_names()
        r = llm_assess(h, active, release, names)
        f.new_llm = r
        self.say("  active config reads: %s" % (", ".join(r["reads"]) or "no key variables"))
        self.say("  node.env sets (names only): %s" % (", ".join(llm_names(names)) or "no LLM key names"))
        if r["status"] == "ok":
            self.say("  OK: %s" % r["detail"])
            return True
        if r["status"] == "unknown":
            self.say("  not checked: %s" % r.get("detail", ""))
            return True
        self.say("  PROBLEM: %s. GenVM would switch every LLM backend off and the validator would "
                 "vote Timeout on every LLM transaction - the incident this tool was built after." % r["detail"])
        options = []
        if r["release_present"] and r["release_usable"] and not r["release_literal"] and not r["literal"]:
            options.append(("release", "copy %s over %s (uses %s) - the fix that worked on our validator"
                            % (LLM_RELEASE, LLM_ACTIVE, ", ".join(r["release_usable"]))))
        o = f.old_llm
        if o["status"] == "ok" and not o["literal"]:
            options.append(("carry", "carry the old release's LLM config over (uses %s; its format may "
                            "be older than this release expects)" % ", ".join(o["usable"])))
        options.append(("none", "continue without an LLM backend (not recommended)"))
        choice = a.llm_fix
        rec = "release" if any(k == "release" for k, _ in options) else ("carry" if any(k == "carry" for k, _ in options) else "none")
        if f.old_used_release_cfg and rec == "release":
            self.say("  The old release ran the release config too, so the same fix keeps things as they were.")
        if choice == "ask":
            if not h.isatty():
                raise Abort("the new release has no usable LLM backend. Re-run with --llm-fix %s "
                            "(recommended), or --llm-fix carry / none. Choices:\n    %s" % (
                                rec, "\n    ".join("%s: %s" % kv for kv in options)))
            self.say("  Choices:")
            for k, d in options:
                self.say("    %s%s: %s" % (k, " (recommended)" if k == rec else "", d))
            choice = (h.ask("  Which one? [%s] " % rec) or rec).strip().lower()
        if choice not in [k for k, _ in options]:
            raise Abort("LLM fix '%s' is not possible here; possible: %s" % (choice, ", ".join(k for k, _ in options)))
        if choice == "none":
            self.say("  continuing WITHOUT a usable LLM backend, as asked")
            f.llm_fix_applied = "none"
            return True
        bk = active + ".orig-backup"
        if h.exists(bk):
            bk = "%s.orig-backup-%s" % (active, self.run_id)
        h.copy_file(active, bk)
        src = release if choice == "release" else o["active"]
        h.copy_file(src, active)
        if h.sha256(active) != h.sha256(src):
            raise Abort("copy of the LLM config did not verify")
        r2 = llm_assess(h, active, release, names)
        if r2["status"] != "ok":
            raise Abort("the LLM config still has no usable backend after the fix")
        self.say("  FIXED in the staged release (%s): %s. Backup of the shipped file: %s"
                 % (choice, r2["detail"], os.path.basename(bk)))
        f.llm_fix_applied = choice
        self.st["llm_fix"] = {"choice": choice, "active": active, "backup": bk}
        self.save_state(self.st)
        return True

    def s_mark(self, f, stage):
        self.h.write_text(os.path.join(f.new_dir, STAGED_MARK),
                          json.dumps({"run_id": self.run_id, "version": f.new_ver, "stage": stage,
                                      "tarball_sha256": f.verified, "genvm": f.genvm_name}) + "\n")
        return True

    def s_backup(self, f):
        h = self.h
        d = os.path.join(self.state_dir, "backups", self.run_id)
        os.makedirs(d, mode=0o700, exist_ok=True)
        man = {"run_id": self.run_id, "from": f.old_ver, "to": f.new_ver, "symlink_target": f.old_dir,
               "files": [], "skipped": []}
        items = [("config.yaml", os.path.join(f.old_dir, "configs/node/config.yaml")),
                 ("protocol-manifest.json", os.path.join(f.old_dir, "configs/node/protocol-manifest.json")),
                 ("old-" + LLM_ACTIVE, f.old_llm["active"]), ("old-" + LLM_RELEASE, f.old_llm["release"]),
                 ("genlayer-node.service", self.a.unit_file)]
        for name, src in items:
            if not h.exists(src):
                man["skipped"].append({"file": src, "why": "not present"})
                continue
            if "llm" in name and ((name.startswith("old-genvm-module-llm") and f.old_llm["literal"]) or
                                  (name.endswith(LLM_RELEASE) and f.old_llm["release_literal"])):
                man["skipped"].append({"file": src, "why": "holds a literal API key; left in place, not copied"})
                continue
            dst = os.path.join(d, name)
            h.copy_file(src, dst, mode=0o600)
            s1, s2 = h.sha256(src), h.sha256(dst)
            if s1 != s2:
                raise Abort("backup of %s does not match the original" % src)
            man["files"].append({"name": name, "source": src, "sha256": s1})
        man["keystore_dir"] = f.ks_dir
        man["keystore_metadata"] = f.ks_inv
        man["keystore_note"] = "metadata only (lstat): names, sizes, modes, mtimes. Contents never read or copied."
        man["env_key_names"] = sorted(self.env_names() or [])
        man["env_note"] = "variable NAMES only, from grep -o; values never read"
        h.write_text(os.path.join(d, "manifest.json"), json.dumps(man, indent=2) + "\n", mode=0o600)
        self.st["backup_dir"] = d
        self.save_state(self.st)
        self.say("  %d file(s) backed up and hash-checked, %d keystore file(s) inventoried: %s"
                 % (len(man["files"]), len(f.ks_inv), d))
        for s in man["skipped"]:
            self.say("  skipped %s: %s" % (os.path.basename(s["file"]), s["why"]))
        return True

    def s_window(self, f):
        a, h = self.a, self.h
        deadline = h.now() + a.max_wait
        while True:
            ok, lines = self.evaluate_window(f)
            if ok:
                return True
            if h.now() + a.poll > deadline:
                if a.force_window:
                    self.say("  no quiet moment within %d min; continuing because of --force-window" % (a.max_wait // 60))
                    return True
                raise Abort("no quiet moment within %d min. The new release is staged; run again later "
                            "(it is reused), or pass --force-window." % (a.max_wait // 60))
            self.say("  waiting %d s ..." % a.poll)
            h.sleep(a.poll)

    def evaluate_window(self, f):
        """(ok, lines). Blockers: the node is working on a round, an epoch started moments ago,
        or the next epoch can begin before the switch is over. Uses glv-chaos's readers."""
        a, h = self.a, self.h
        lines = []
        blockers = 0
        if chaos is None:
            self.say("  [WARN] epoch/activity readers (tools/chaos) not found: window not checked")
            return True, lines
        conf = h.read_text(os.path.join(f.old_dir, "configs/node/config.yaml")) or ""
        rpc_url = a.chain_rpc or (re.search(r"^\s*genlayerchainrpcurl:\s*['\"]?(https://[^'\"\s]+)", conf, re.M) or [None, None])[1]
        cctx = _ChainCtx(h, rpc_url, a.staking_address, a.validator_file)
        sel = None
        try:
            if a.offline or not rpc_url:
                raise RuntimeError("offline" if a.offline else "no chain RPC URL in config.yaml")
            info = chaos.epoch_info_rpc(cctx)
            sel = info.get("selectable")
            now = h.now()
            since = now - info["start"]
            until = info["next_epoch_earliest"] - now if info.get("next_epoch_earliest") is not None else None
            need = a.epoch_margin_before + a.max_downtime
            if info["end"]:
                blockers += 1
                self.say("  [WAIT] epoch %d has ended on chain; the next has not started yet" % info["epoch"])
            elif since < a.epoch_margin_after:
                blockers += 1
                self.say("  [WAIT] epoch %d started %d min ago (margin %d min)" % (info["epoch"], since // 60, a.epoch_margin_after // 60))
            elif until is not None and 0 <= until < need:
                blockers += 1
                self.say("  [WAIT] the next epoch can begin in %d min; need %d min of room" % (until // 60, need // 60))
            elif until is None or until < 0:
                self.say("  [OK]   epoch %d is past its minimum length (it can end at any block); the "
                         "switch is short, so this does not block" % info["epoch"])
            else:
                self.say("  [OK]   epoch %d; the next can begin no earlier than in %d min" % (info["epoch"], until // 60))
            if sel is not None:
                self.say("  [OK]   validator %s in the selectable set (%s validators)" % (
                    "IS" if sel else "is NOT", info.get("selectable_count", "?")))
        except Exception as e:  # noqa: BLE001
            self.say("  [INFO] epoch not read (%s); deciding on node activity alone" % str(e)[:120])
        port = self.ops_port(os.path.join(f.old_dir, "configs/node/config.yaml"))
        url = "http://127.0.0.1:%d/metrics" % port

        def scrape():
            st, text, _ = h.http(url, timeout=4)
            return chaos.parse_prom(text) if st == 200 else None
        m1 = scrape()
        h.sleep(a.sample)
        m2 = scrape()
        busy = []
        free = chaos.msum(m2 or {}, "genlayer_node_genvm_permits_current")
        s1, _ = chaos.submit_counts(m1)
        s2, _ = chaos.submit_counts(m2)
        e1, e2 = chaos.executions(m1), chaos.executions(m2)
        if free is not None and free <= 0:
            busy.append("GenVM has no free execution permits")
        if s1 is not None and s2 is not None and s2 > s1:
            busy.append("%d consensus submission(s) in %d s" % (s2 - s1, a.sample))
        if e1 is not None and e2 is not None and e2 > e1:
            busy.append("%d GenVM execution(s) in %d s" % (e2 - e1, a.sample))
        known = (s1 is not None and s2 is not None) or (e1 is not None and e2 is not None)
        if sel is False:
            self.say("  [OK]   not selectable this epoch, so there are no rounds to miss")
            return True, lines
        if busy:
            blockers += 1
            self.say("  [WAIT] the node is working on a round: " + "; ".join(busy))
        elif known:
            self.say("  [OK]   no GenVM executions and no consensus submissions in %d s" % a.sample)
        elif m2 is None:
            self.say("  [INFO] no metrics from the node (it may be stopped); activity not checked")
        else:
            self.say("  [INFO] metrics carry no execution or submission counters; activity not checked")
        return blockers == 0, lines

    def s_confirm(self, f):
        h = self.h
        if not h.isatty():
            raise Abort("about to stop the node; pass --yes to run without a prompt")
        self.say("  Everything is staged. Next the node stops (downtime starts), the symlink switches "
                 "to %s and the node starts." % f.new_ver)
        ans = h.ask("  Type %s to continue, anything else to stop: " % f.new_ver)
        if ans.strip() != f.new_ver:
            raise Abort("not confirmed; the node was not touched and the staged release is kept")
        return True

    def s_data(self, f):
        self.h.rename(f.old_data, f.new_data)
        self.st["data_moved"] = True
        self.save_state(self.st)
        return True

    def s_symlink(self, f):
        self.h.swap_symlink(self.current, f.new_dir)
        self.st["switched"] = True
        self.save_state(self.st)
        return True

    def s_version_file(self, f):
        self.h.write_text(os.path.join(self.install, "VERSION"), f.new_ver + "\n")
        return True

    def s_verify_new(self, f):
        self.st["phase"] = "verifying"
        self.save_state(self.st)
        ok, why = self.verify_node(f.new_ver, f.baseline, self.a.max_downtime,
                                   expect_ks=f.ks_inv if f.data_mode in ("move", "copy", "shared") else None,
                                   ks_dir=self.ks_dir_for(f.new_dir, f) if f.data_mode != "shared" else f.ks_dir)
        if not ok:
            raise Abort("verification failed: " + why)
        return True

    def ks_dir_for(self, release_dir, f):
        conf = self.h.read_text(os.path.join(release_dir, "configs/node/config.yaml")) or f.old_conf
        return self.keystore_inventory(release_dir, conf)[0]

    # --- verification shared by upgrade and rollback --------------------------
    def verify_node(self, version, baseline, budget, expect_ks=None, ks_dir=None):
        """Wait up to `budget` s for the node to be healthy. Returns (ok, reason)."""
        h = self.h
        start = h.now()
        deadline = start + budget
        if expect_ks is not None and ks_dir:
            have = {}
            for root, dirs, files in os.walk(ks_dir):
                for fn in files:
                    st_ = h.lstat(os.path.join(root, fn))
                    if st_ is not None:
                        have[os.path.relpath(os.path.join(root, fn), ks_dir)] = st_.st_size
            lost = [k["name"] for k in expect_ks if have.get(k["name"]) != k["size"]]
            if lost:
                return False, "keystore file(s) missing or changed in %s: %s" % (ks_dir, ", ".join(lost))
            self.say("  keystore: all %d file(s) present in %s (names and sizes compared)" % (len(expect_ks), ks_dir))
        last = "not checked yet"
        seen_precompile = False
        while True:
            rc, out = h.run(["systemctl", "is-active", NODE_UNIT])
            state = out.strip()
            if state in ("failed",):
                return False, "the service failed to start (systemctl is-active: failed)"
            if state == "active":
                res = self.doctor_results()
                by = {r.id: r for r in res}
                health = by.get("ops.health")
                ver = self.running_version()
                new_fails = [r for r in res if r.status == FAIL and baseline.get(r.id) != FAIL
                             and r.id != "node.sync"]
                sync = by.get("node.sync")
                if health and health.status == PASS and (ver in (None, version)) and not new_fails \
                        and not (sync and sync.status == FAIL and baseline.get("node.sync") != FAIL):
                    llm_ok, llm_msg = self.journal_llm_ok(start)
                    if not llm_ok:
                        return False, llm_msg
                    if ver is None:
                        self.say("  note: the node's metrics carry no version label; version not confirmed")
                    self.say("  healthy after %d s: /health 200%s, no new glv-doctor failures"
                             % (h.now() - start, ", version %s" % ver if ver else ""))
                    for r in res:
                        if r.status in (WARN, FAIL):
                            self.say("    [%s] %s: %s" % (r.status.upper(), r.title, r.detail))
                    return True, ""
                if ver and ver != version:
                    last = "the node reports version %s, not %s" % (ver, version)
                else:
                    last = "; ".join("%s: %s" % (r.title, r.detail) for r in new_fails[:3]) or \
                        (health.detail if health else "health not checked")
            else:
                last = "service is %s" % (state or "unknown")
            if not seen_precompile and self.precompiling(start):
                seen_precompile = True
                self.say("  the journal shows GenVM precompiling; that can take a few minutes")
            if h.now() >= deadline:
                return False, "not healthy within %d s (%s)" % (budget, last)
            h.sleep(min(10, max(1, deadline - h.now())))

    def journal_minutes(self, since):
        return max(1, int((self.h.now() - since) // 60) + 1)

    def journal_text(self, since):
        rc, out = self.h.run(["journalctl", "-u", NODE_UNIT, "--since", "-%d min" % self.journal_minutes(since),
                              "--no-pager", "-o", "short-unix"])
        return out if rc == 0 else ""

    def precompiling(self, since):
        return "precompil" in self.journal_text(since)

    def journal_llm_ok(self, since):
        text = self.journal_text(since)
        hits = {s: sum(1 for ln in text.splitlines() if s in ln) for s in LLM_SIGNS}
        if hits["no valid backend detected"]:
            return False, ("the journal says 'no valid backend detected' since the start: GenVM has no LLM "
                           "backend. Check with `glv-upgrade check-llm`")
        if hits["could not detect key for backend"]:
            self.say("  note: %d 'could not detect key for backend' line(s); at least one backend still works"
                     % hits["could not detect key for backend"])
        return True, ""

    def summary_ok(self, f):
        self.say("")
        self.say("UPGRADED %s -> %s. The old release is untouched in %s." % (f.old_ver, f.new_ver, f.old_dir))
        if getattr(f, "llm_fix_applied", None) in ("release", "carry"):
            self.say("LLM config: the '%s' fix was applied in the new release (backup kept)." % f.llm_fix_applied)
        self.say("Backups: %s" % self.st.get("backup_dir"))
        self.say("Roll back any time with:  sudo glv-upgrade rollback")
        self.say("Watch it:  journalctl -u genlayer-node -f   and   python3 tools/glv-doctor/glv_doctor.py")

    # =================================================================== rollback
    def rollback_from_state(self, st, auto=False):
        """Put the previous release back. Each step checks first, so running it twice is safe."""
        h = self.h
        self.st = st
        st["phase"] = "rolling_back"
        self.save_state(st)
        to_dir, from_dir = st["from_dir"], st["to_dir"]
        try:
            if not h.exists(os.path.join(to_dir, "bin/genlayernode")):
                raise Abort("previous release %s is gone; cannot roll back" % to_dir)
            rc, out = h.run(["systemctl", "is-active", NODE_UNIT])
            untouched = h.realpath(self.current) == os.path.realpath(to_dir) and not st.get("data_moved")
            if untouched and (out.strip() == "active" or not st.get("was_running", True)):
                # stopped before the node was touched: nothing to undo, no needless restart
                if st.get("deadman"):
                    h.change(["systemctl", "stop", st["deadman"] + ".timer"])
                st["phase"] = "rolled_back"
                st["rolled_back_at"] = int(h.now())
                self.save_state(st)
                self.say("  the node still runs %s from %s; nothing to undo" % (st.get("from_version"), to_dir))
                return EXIT_ROLLED_BACK if auto else EXIT_OK
            if out.strip() in ("active", "activating", "reloading"):
                self.say("  $ systemctl stop %s" % NODE_UNIT)
                rc, o = h.change(["systemctl", "stop", NODE_UNIT])
                if rc != 0:
                    raise Abort("could not stop the node (exit %d)" % rc)
                self.wait_stopped()
            if st.get("data_moved"):
                if h.exists(st["new_data"]) and not h.exists(st["old_data"]):
                    h.rename(st["new_data"], st["old_data"])
                    self.say("  moved the data folder back: %s" % st["old_data"])
                st["data_moved"] = False
                self.save_state(st)
            if h.realpath(self.current) != os.path.realpath(to_dir):
                h.swap_symlink(self.current, to_dir)
                self.say("  symlink: current -> %s" % to_dir)
            st["switched"] = False
            if st.get("from_version"):
                h.write_text(os.path.join(self.install, "VERSION"), st["from_version"] + "\n")
            self.save_state(st)
            if st.get("was_running", True):
                self.say("  $ systemctl start %s" % NODE_UNIT)
                rc, o = h.change(["systemctl", "start", NODE_UNIT])
                if rc != 0:
                    raise Abort("could not start the node (exit %d)" % rc)
                ks = None
                if st.get("keystore") and st.get("keystore_dir"):
                    ks = st["keystore_dir"]
                ok, why = self.verify_node(st.get("from_version") or "", st.get("baseline") or {}, self.a.max_downtime,
                                           expect_ks=st.get("keystore") if ks else None, ks_dir=ks)
                if not ok:
                    raise Abort("the previous release did not come back healthy: %s" % why)
            if st.get("deadman"):
                h.change(["systemctl", "stop", st["deadman"] + ".timer"])
            st["phase"] = "rolled_back"
            st["rolled_back_at"] = int(h.now())
            self.save_state(st)
            self.say("")
            self.say("ROLLED BACK to %s. The new release stays in %s for diagnosis%s." % (
                st.get("from_version"), from_dir, (" (reason: %s)" % st["reason"]) if st.get("reason") else ""))
            return EXIT_ROLLED_BACK if auto else EXIT_OK
        except (Abort, Refused, OSError) as e:
            st["phase"] = "rollback_failed"
            st["rollback_error"] = str(e)[:300]
            self.save_state(st)
            self.say("")
            self.say("ROLLBACK FAILED: %s" % e)
            self.say("By hand: systemctl stop genlayer-node; %sln -sfn %s %s; systemctl start genlayer-node" % (
                ("mv %s %s; " % (st["new_data"], st["old_data"])) if st.get("data_moved") else "", to_dir, self.current))
            return EXIT_ROLLBACK_FAILED

    def rollback(self):
        a = self.a
        st = self.load_state()
        if a.if_unfinished:
            # dead-man timer path: act only if that run is still mid-switch
            if not st or st.get("run_id") != a.if_unfinished or st.get("phase") not in ("switching", "verifying", "rolling_back"):
                return EXIT_OK
            try:
                self.lock()
            except Abort:
                return EXIT_OK      # the run is alive and holds the lock; it handles its own rollback
            self.new_run()
            self.say("glv-upgrade dead-man: run %s did not finish; rolling back" % st["run_id"])
            st["reason"] = "dead-man timer: the upgrade process did not finish"
            return self.rollback_from_state(st, auto=True)
        self.lock()
        if not st or st.get("phase") not in ("done", "verify_failed", "rollback_failed", "switching", "verifying", "rolling_back"):
            self.say("Nothing to roll back: no finished or interrupted upgrade on record "
                     "(%s)." % (st.get("phase") if st else "no state"))
            return EXIT_REFUSED
        self.new_run()
        self.say("Rollback %s -> %s" % (st.get("to_version"), st.get("from_version")))
        if st.get("data_moved") and st.get("phase") == "done":
            self.say("  The data folder has been used by %s since the upgrade and will move back to %s. "
                     "If %s changed the data format, the old release may need a fresh sync."
                     % (st.get("to_version"), st.get("from_version"), st.get("to_version")))
        if st.get("llm_fix"):
            self.say("  The LLM-config fix was applied only inside %s; %s keeps its own config." % (
                st.get("to_version"), st.get("from_version")))
        if a.dry_run:
            self.say("DRY RUN: would stop the node, %sswap current -> %s, start it and verify. Nothing changed."
                     % ("move %s -> %s, " % (st["new_data"], st["old_data"]) if st.get("data_moved") else "",
                        st["from_dir"]))
            return EXIT_OK
        if not a.yes:
            if not self.h.isatty():
                self.say("Pass --yes to roll back without a prompt.")
                return EXIT_REFUSED
            if self.h.ask("  Type %s to roll back: " % st.get("from_version")).strip() != st.get("from_version"):
                self.say("Not confirmed. Nothing changed.")
                return EXIT_REFUSED
        return self.rollback_from_state(st)

    # =================================================================== other commands
    def status(self):
        h = self.h
        cur = h.realpath(self.current) if h.islink(self.current) else None
        self.say("current -> %s" % (cur or "(not a symlink)"))
        rels = [d for d in h.listdir(self.install) if ver_key(d) and h.isdir(os.path.join(self.install, d))]
        self.say("releases here: %s" % (", ".join(sorted(rels, key=ver_key)) or "none"))
        st = self.load_state()
        if not st:
            self.say("no glv-upgrade run on record")
            return EXIT_OK
        self.say("last run %s: %s -> %s, phase: %s%s" % (st.get("run_id"), st.get("from_version"), st.get("to_version"),
                                                        st.get("phase"), (" (%s)" % st["reason"]) if st.get("reason") else ""))
        if st.get("phase") == "done":
            self.say("rollback available: sudo glv-upgrade rollback   (back to %s)" % st.get("from_version"))
        elif st.get("phase") in ("switching", "verifying", "rolling_back", "rollback_failed", "verify_failed"):
            self.say("ATTENTION: the last run did not finish cleanly. Run: sudo glv-upgrade rollback")
        if st.get("backup_dir"):
            self.say("backups: %s" % st["backup_dir"])
        return EXIT_OK

    def check_llm(self):
        h = self.h
        conf = h.read_text(os.path.join(self.current, "configs/node/config.yaml")) or ""
        root = config_root_dir(conf)
        g = os.path.normpath(os.path.join(self.current, root)) if not os.path.isabs(root) else root
        names = self.env_names()
        r = llm_assess(h, os.path.join(g, "config", LLM_ACTIVE), os.path.join(g, "config", LLM_RELEASE), names)
        self.say("Active LLM config: %s" % r["active"])
        self.say("  reads: %s" % (", ".join(r["reads"]) or "no key variables"))
        self.say("  node.env sets (names only): %s" % (", ".join(llm_names(names)) or "no LLM key names"))
        if r["literal"]:
            self.say("  WARNING: a backend has a key typed into the file; move it to node.env")
        self.say("  result: %s - %s" % (r["status"].upper(), r.get("detail", "")))
        if r["status"] != "mismatch":
            return EXIT_OK
        if r["release_usable"] and not r["release_literal"] and not r["literal"]:
            self.say("")
            self.say("Fix (what worked on our validator): use the release config, which would use %s."
                     % ", ".join(r["release_usable"]))
            self.say("  cd %s" % os.path.dirname(r["active"]))
            self.say("  cp -p %s %s.orig-backup" % (LLM_ACTIVE, LLM_ACTIVE))
            self.say("  cp -p %s %s" % (LLM_RELEASE, LLM_ACTIVE))
            self.say("  systemctl restart genlayer-node")
            self.say("Or let glv-autopilot propose it with a one-line undo.")
        else:
            self.say("")
            self.say("Fix: set one of the variables the config reads (bash /root/setllm.sh writes OPENROUTERKEY), "
                     "or point the config at a key you have, then restart the node.")
        return EXIT_REFUSED


class _ChainCtx:
    """The small surface glv-chaos's epoch_info_rpc needs: eth_call and the validator file."""

    def __init__(self, host, rpc_url, staking, validator_file):
        self.host = host
        self.st = SimpleNamespace(staking=staking, validator_file=validator_file)
        self.url = rpc_url

    def eth_call(self, data):
        st, text, _ = self.host.http(self.url, {"jsonrpc": "2.0", "method": "eth_call",
                                                "params": [{"to": self.st.staking, "data": data}, "latest"],
                                                "id": 1}, timeout=8)
        try:
            res = json.loads(text)["result"] if st == 200 else None
        except (ValueError, KeyError, TypeError):
            res = None
        if not isinstance(res, str) or not res.startswith("0x"):
            raise RuntimeError("eth_call failed (%s)" % (st if st else "no answer"))
        return res


def _raise_interrupted(signum, frame):
    raise Interrupted()


# --- command line -------------------------------------------------------------------
def parse_args(argv=None):
    p = argparse.ArgumentParser(prog="glv-upgrade", description=__doc__.split("\n\n")[0])
    p.add_argument("--version", action="version", version="glv-upgrade " + VERSION)
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--install-dir", default="/opt/genlayer")
        sp.add_argument("--state-dir", default="/var/lib/glv-upgrade")
        sp.add_argument("--env-file", help="default: <install-dir>/node.env (only key NAMES are listed)")
        sp.add_argument("--unit-file", default="/etc/systemd/system/genlayer-node.service")
        sp.add_argument("--max-downtime", type=int, default=600, metavar="S",
                        help="how long the node may take to come back healthy before rollback (default 600)")
        sp.add_argument("--yes", action="store_true", help="do not ask before stopping the node")
        sp.add_argument("--dry-run", action="store_true", help="print the plan; change nothing")

    u = sub.add_parser("upgrade", help="upgrade to a release, e.g. v0.6.2")
    u.add_argument("version")
    common(u)
    u.add_argument("--tarball", help="use this local tarball instead of downloading")
    u.add_argument("--sums", help="its SHA256SUMS file (default: next to the tarball)")
    u.add_argument("--base-url", help="release folder URL; {arch} and {version} are filled in")
    u.add_argument("--arch", default=None, help="amd64 (default from uname) or arm64")
    u.add_argument("--allow-unverified", action="store_true",
                   help="install without a SHA256SUMS file (old releases only)")
    u.add_argument("--allow-downgrade", action="store_true")
    u.add_argument("--data", choices=("move", "copy", "fresh"), default="move",
                   help="what happens to the data folder, which holds the node keystore (default move)")
    u.add_argument("--llm-fix", choices=("ask", "release", "carry", "none"), default="ask",
                   help="if the new LLM config reads no key you have (default: ask)")
    u.add_argument("--restage", action="store_true", help="stage an earlier staged release folder again")
    u.add_argument("--no-precompile", action="store_true", help="skip precompiling before the switch")
    u.add_argument("--legacy-genvm-setup", action="store_true",
                   help="run setup.py without --precompile false (older GenVM) and skip doctor precompile")
    u.add_argument("--no-window", action="store_true", help="do not wait for a quiet moment")
    u.add_argument("--force-window", action="store_true", help="switch even if no quiet moment came")
    u.add_argument("--max-wait", type=int, default=900, metavar="S", help="wait for a quiet moment (default 900)")
    u.add_argument("--poll", type=int, default=30, metavar="S")
    u.add_argument("--sample", type=int, default=20, metavar="S", help="activity sample length (default 20)")
    u.add_argument("--epoch-margin-before", type=int, default=900, metavar="S")
    u.add_argument("--epoch-margin-after", type=int, default=300, metavar="S")
    u.add_argument("--chain-rpc", help="chain RPC for epoch reads (default: from config.yaml)")
    u.add_argument("--staking-address", default=getattr(chaos, "CLARKE_STAKING", "0x711d111510Af2Bb35c3929b709677a1E9f8ffce2"))
    u.add_argument("--validator-file", default="/root/.gl-validator")
    u.add_argument("--offline", action="store_true", help="dry run: do not read the chain or metrics")
    u.add_argument("--no-deadman", action="store_true", help="do not arm the systemd dead-man rollback")
    u.add_argument("--no-auto-rollback", action="store_true", help="leave the new release in place if verify fails")

    r = sub.add_parser("rollback", help="put the previous release back")
    common(r)
    r.add_argument("--if-unfinished", metavar="RUN_ID", help=argparse.SUPPRESS)
    for name in ("status", "check-llm"):
        sp = sub.add_parser(name, help={"status": "show releases and the last run",
                                        "check-llm": "the incident check on the running release (read-only)"}[name])
        common(sp)
    a = p.parse_args(argv)
    a.env_file = a.env_file or os.path.join(a.install_dir, "node.env")
    for n in ("install_dir", "state_dir", "env_file", "unit_file"):
        v = getattr(a, n)
        if not SAFE_PATH.match(os.path.normpath(v)) or ".." in v.split("/"):
            p.error("--%s must be a plain absolute path" % n.replace("_", "-"))
    if a.cmd == "upgrade":
        if a.arch is None:
            a.arch = {"x86_64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(os.uname().machine, "amd64")
        if a.max_downtime < 60 or a.max_downtime > 3600:
            p.error("--max-downtime must be between 60 and 3600")
    return a


def main(argv=None, host=None, out=None):
    a = parse_args(argv)
    host = host or Host(a.env_file, a.install_dir, a.state_dir, dry_run=a.dry_run)
    host.dry_run = a.dry_run
    u = Upgrader(a, host, out)
    try:
        return _dispatch(a, u)
    finally:
        u.unlock()


def _dispatch(a, u):
    try:
        if a.cmd == "upgrade":
            return u.upgrade()
        if a.cmd == "rollback":
            return u.rollback()
        if a.cmd == "status":
            return u.status()
        if a.cmd == "check-llm":
            return u.check_llm()
    except Abort as e:
        u.say("STOPPED: %s" % e)
        u.say("Nothing on the running node was changed.")
        return EXIT_REFUSED
    except Refused as e:
        u.say("REFUSED: %s" % e)
        return EXIT_REFUSED
    return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
