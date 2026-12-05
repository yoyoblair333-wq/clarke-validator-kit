#!/usr/bin/env python3
"""Layer (a): static inventory of the Python runners in the GenVM v0.3.0-rc7 bundle. No execution.

    python3 -I scripts/inventory.py <genvm-runners-all.tar.xz> <contracts/py_support_probe.py> data/inventory.json

Reads the bundle in memory (no extraction to disk) and records, for each cpython runner
(1bk9g3zg..., the one py-genlayer:1jb45aa8... uses, and 0csbyhki..., the one the head runner uses):
  - number of tar entries and the sha256 of the inner tar
  - top-level standard library names shipped under py/std/ and libraries under py/libs/
  - the PyInit_* functions in cpython.wasm and cpython.det.wasm, read from the wasm "name"
    custom section (a parser written here, no wasm tools)
  - which C modules from a fixed watch list are present, and whether any time zone database is shipped
  - numpy and Pillow versions from their version files
and the dependency chain of both py-genlayer runners from their runner.json.

It then makes a STATIC PREDICTION for every name in the probe's NAMES list, for the
1jb45aa8 runner's search path (/py/std, then /py/libs = cpython py/libs + genlayer std 11rhn002
+ cloudpickle 1dlk6mnf), by the rule frozen in PREREGISTRATION.md section 5:
  importable  if the name is a built-in module (PyInit_<name> in cpython.det.wasm, or one of the
              four core modules CPython always links: sys, builtins, marshal, _warnings), or
              if a source file is found for it and for every package above it, and every
              module-level import statement that is not inside try/if/def/class/with
              (recursively) is itself predicted importable.
  not importable otherwise. A cycle counts as importable.
"""
import ast
import hashlib
import io
import json
import re
import sys
import tarfile

CPYTHONS = {
    "1bk9g3zg": "runners/cpython/1b/k9g3zgym0rrpd9lk584cxfaa4rg0cz36w6xhzkqdj1m2p4xa9n.tar",
    "0csbyhki": "runners/cpython/0c/sbyhki7k69pqxrxmdmb4j20bwd2w5zi4fs3dqd21fa0xy791x9.tar",
}
PYGL = {
    "1jb45aa8": "runners/py-genlayer/1j/b45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6.tar",
    "1zr6nqk5": "runners/py-genlayer/1z/r6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh.tar",
}
STD11 = "runners/py-lib-genlayer-std/11/rhn002yfajawsz7fai6mykznbxkxs6l91iskj5cm82c92qhy3v.tar"
CLP1D = "runners/py-lib-cloudpickle/1d/lk6mnfabi0z7r39635amyfzw8xb6rm8bv4pmgv6ji1bfx9hghd.tar"
WATCH_C = ["_sqlite3", "_ssl", "_hashlib", "_uuid", "mmap", "fcntl", "_posixsubprocess", "_multiprocessing",
           "termios", "_curses", "readline", "_dbm", "_gdbm", "_tkinter", "resource", "grp", "pwd", "syslog",
           "_decimal", "_zoneinfo", "_ctypes", "_lzma", "_bz2", "pyexpat", "_multiarray_umath", "_imaging",
           "zlib", "_socket", "select", "_asyncio", "_json", "_pickle", "_datetime", "_elementtree", "_csv",
           "_blake2", "_sha3", "_md5", "_sha1", "_sha2", "_random", "_struct", "_statistics", "_locale",
           "unicodedata", "_webp"]
CORE_BUILTINS = {"sys", "builtins", "marshal", "_warnings"}


def leb(b, i):
    r = s = 0
    while True:
        x = b[i]
        i += 1
        r |= (x & 0x7F) << s
        s += 7
        if x < 0x80:
            return r, i


def wasm_function_names(b):
    """Function names from the wasm 'name' custom section (subsection 1)."""
    assert b[:4] == b"\0asm"
    i = 8
    names = []
    while i < len(b):
        sid = b[i]
        i += 1
        n, i = leb(b, i)
        end = i + n
        if sid == 0:
            nl, j = leb(b, i)
            if b[j:j + nl] == b"name":
                j += nl
                while j < end:
                    sub = b[j]
                    j += 1
                    sl, j = leb(b, j)
                    send = j + sl
                    if sub == 1:
                        cnt, k = leb(b, j)
                        for _ in range(cnt):
                            _, k = leb(b, k)
                            ln, k = leb(b, k)
                            names.append(b[k:k + ln].decode("utf-8", "replace"))
                            k += ln
                    j = send
        i = end
    return names


def wasm_imports(b):
    i = 8
    out = []
    while i < len(b):
        sid = b[i]
        i += 1
        n, i = leb(b, i)
        end = i + n
        if sid == 2:
            cnt, j = leb(b, i)
            for _ in range(cnt):
                ln, j = leb(b, j)
                m = b[j:j + ln].decode()
                j += ln
                ln, j = leb(b, j)
                f = b[j:j + ln].decode()
                j += ln
                kind = b[j]
                j += 1
                if kind == 0:
                    _, j = leb(b, j)
                elif kind == 1:
                    j += 1
                    fl = b[j]
                    j += 1
                    _, j = leb(b, j)
                    if fl & 1:
                        _, j = leb(b, j)
                elif kind == 2:
                    fl = b[j]
                    j += 1
                    _, j = leb(b, j)
                    if fl & 1:
                        _, j = leb(b, j)
                elif kind == 3:
                    j += 2
                out.append([m, f])
        i = end
    return out


def inner_files(outer, member):
    data = outer.extractfile(member).read()
    t = tarfile.open(fileobj=io.BytesIO(data))
    files = {}
    for m in t.getmembers():
        if m.isfile():
            files[m.name.lstrip("./")] = t.extractfile(m).read()
        elif m.isdir():
            files.setdefault(m.name.lstrip("./").rstrip("/") + "/", None)
    return hashlib.sha256(data).hexdigest(), len(t.getmembers()), files


def top_level(files, prefix):
    names = set()
    for p in files:
        if not p.startswith(prefix):
            continue
        rest = p[len(prefix):]
        if not rest:
            continue
        head = rest.split("/")[0]
        if "/" in rest:
            if rest.endswith("/") and rest.count("/") == 1:
                continue  # bare directory entry; counted only if it holds files
            names.add(head)
        elif head.endswith(".py"):
            names.add(head[:-3])
    return sorted(n for n in names if n != "__pycache__")


class Predictor:
    def __init__(self, tree, builtins):
        self.tree = tree  # {"/py/std/x.py": bytes, ...}
        self.roots = ["/py/std", "/py/libs"]
        self.builtins = builtins
        self.memo = {}
        self.why = {}

    def find(self, dotted):
        parts = dotted.split(".")
        for r in self.roots:
            base = r + "/" + "/".join(parts)
            for cand in (base + ".py", base + "/__init__.py"):
                if cand in self.tree:
                    return cand
            if len(parts) == 1 and any(k.startswith(base + "/") and k.endswith(".py") for k in self.tree):
                return base + "/"  # namespace package
        return None

    def imports_of(self, path, dotted):
        if path.endswith("/"):
            return []
        try:
            mod = ast.parse(self.tree[path])
        except SyntaxError:
            return ["<syntax error>"]
        pkg = dotted if path.endswith("__init__.py") else dotted.rpartition(".")[0]
        deps = []
        for node in mod.body:  # module level only; nothing nested in try/if/def/class/with
            if isinstance(node, ast.Import):
                deps += [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.module == "__future__":
                    continue
                if node.level:
                    base = pkg.split(".") if pkg else []
                    base = base[:len(base) - (node.level - 1)] if node.level > 1 else base
                    target = ".".join(base + ([node.module] if node.module else []))
                else:
                    target = node.module
                if target:
                    deps.append(target)
        return deps

    alias = {}  # D5: empty for the frozen rule

    def ok(self, dotted):
        if dotted in self.memo:
            return self.memo[dotted]
        if dotted in self.alias:  # D5 (amended rule only)
            self.memo[dotted] = True
            r = self.ok(self.alias[dotted])
            self.memo[dotted] = r
            self.why[dotted] = "alias of " + self.alias[dotted]
            return r
        self.memo[dotted] = True  # cycle guard
        if dotted in self.builtins:
            self.why[dotted] = "built-in"
            return True
        parts = dotted.split(".")
        for k in range(1, len(parts)):
            parent = ".".join(parts[:k])
            if not self.ok(parent):
                self.memo[dotted] = False
                self.why[dotted] = "parent " + parent
                return False
        path = self.find(dotted)
        if path is None:
            self.memo[dotted] = False
            self.why[dotted] = "no source file"
            return False
        for dep in self.imports_of(path, dotted):
            if not self.ok(dep):
                self.memo[dotted] = False
                self.why[dotted] = "needs " + dep
                return False
        self.why[dotted] = "source " + path
        return True


def probe_names(contract_path):
    src = open(contract_path, encoding="utf-8").read()
    core = src[src.index("# --- probe core begin ---"):src.index("# --- probe core end ---")]
    tree = ast.parse(core)
    vals = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and \
                node.targets[0].id in ("STDLIB_NAMES", "EXTRA_NAMES"):
            vals[node.targets[0].id] = ast.literal_eval(node.value)
    return vals["STDLIB_NAMES"], vals["EXTRA_NAMES"]


def main():
    bundle, contract, out = sys.argv[1], sys.argv[2], sys.argv[3]
    inv = {"bundle_sha256": hashlib.sha256(open(bundle, "rb").read()).hexdigest(), "cpython": {}, "py_genlayer": {}}
    with tarfile.open(bundle) as outer:
        members = {m.name.lstrip("./"): m for m in outer.getmembers()}
        for key, path in PYGL.items():
            sha, n, files = inner_files(outer, members[path])
            inv["py_genlayer"][key] = {"tar_sha256": sha, "runner_json": json.loads(files["runner.json"])}
        cp_files = {}
        for key, path in CPYTHONS.items():
            sha, n, files = inner_files(outer, members[path])
            cp_files[key] = files
            rec = {"tar_sha256": sha, "tar_entries": n, "runner_json": json.loads(files["runner.json"])}
            std = top_level(files, "py/std/")
            rec["std_top_level"] = std
            rec["std_top_level_count"] = len(std)
            rec["libs_top_level"] = top_level(files, "py/libs/")
            for w in ("cpython.wasm", "cpython.det.wasm"):
                b = files[w]
                fn = wasm_function_names(b)
                pyinit = sorted({x[len("PyInit_"):] for x in fn if x.startswith("PyInit_")})
                rec[w] = {"sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b), "pyinit": pyinit,
                          "pyinit_count": len(pyinit), "function_names": len(fn),
                          "import_modules": sorted({m for m, _ in wasm_imports(b)}),
                          "genlayer_sdk_imports": sorted(f for m, f in wasm_imports(b) if m == "genlayer_sdk")}
            a, d = set(rec["cpython.wasm"]["pyinit"]), set(rec["cpython.det.wasm"]["pyinit"])
            rec["pyinit_only_in_wasm"] = sorted(a - d)
            rec["pyinit_only_in_det"] = sorted(d - a)
            rec["watch_c_modules"] = {m: (m in d) for m in WATCH_C}
            tz = sorted(p for p in files if re.search(r"(^|/)(tzdata|zoneinfo)(/|$)", p)
                        and not p.endswith((".py", ".pyc", "/")))
            rec["tz_database_files"] = tz
            rec["shipped_but_c_module_missing"] = {
                "sqlite3": ("py/std/sqlite3/__init__.py" in files, "_sqlite3" in d),
                "ssl": ("py/std/ssl.py" in files, "_ssl" in d),
                "uuid": ("py/std/uuid.py" in files, "_uuid" in d),
                "zoneinfo": ("py/std/zoneinfo/__init__.py" in files, "_zoneinfo" in d),
                "hashlib": ("py/std/hashlib.py" in files, "_hashlib" in d),
                "multiprocessing": ("py/std/multiprocessing/__init__.py" in files, "_multiprocessing" in d),
            }
            ver = {}
            m = re.search(rb'version = "([^"]+)"', files.get("py/libs/numpy/version.py", b""))
            ver["numpy"] = m.group(1).decode() if m else None
            m = re.search(rb'__version__ = "([^"]+)"', files.get("py/libs/PIL/_version.py", b""))
            ver["Pillow"] = m.group(1).decode() if m else None
            m = re.search(rb"'VERSION': '([^']+)'", files.get("py/std/_sysconfigdata__wasi_wasm32-wasi.py", b""))
            ver["sysconfig_VERSION"] = m.group(1).decode() if m else None
            det = files["cpython.det.wasm"]
            m = re.search(rb"(3\.13\.\d+) \(main, ", det) or re.search(rb"\x00(3\.13\.\d+)\x00", det)  # D6
            ver["sys_version_string_in_det_wasm"] = m.group(1).decode() if m else None
            rec["versions"] = ver
            inv["cpython"][key] = rec
        _, _, std11 = inner_files(outer, members[STD11])
        _, _, clp = inner_files(outer, members[CLP1D])
    # the 1jb45aa8 search path
    tree = {}
    for p, b in cp_files["1bk9g3zg"].items():
        if b is not None and p.startswith("py/"):
            tree["/" + p] = b
    for lib in (std11, clp):  # D4: honour each library's runner.json MapFile ("/" for std, "src/" for cloudpickle)
        src = json.loads(lib["runner.json"])["MapFile"]["file"].strip("/")
        pre = src + "/" if src else ""
        for p, b in lib.items():
            if b is not None and p.startswith(pre):
                tree["/py/libs/" + p[len(pre):]] = b
    builtins = set(inv["cpython"]["1bk9g3zg"]["cpython.det.wasm"]["pyinit"]) | CORE_BUILTINS
    pred = Predictor(tree, builtins)
    std_names, extra = probe_names(contract)
    inv["static_prediction_1jb45aa8"] = {n: {"importable": pred.ok(n), "why": pred.why.get(n)} for n in std_names + extra}
    inv["static_prediction_counts"] = {
        "stdlib_names": len(std_names),
        "stdlib_predicted_importable": sum(inv["static_prediction_1jb45aa8"][n]["importable"] for n in std_names),
    }
    # D5 (exploratory, NOT the frozen rule): the two module names that CPython 3.13 creates at
    # run time through sys.modules (os.path -> posixpath, collections.abc -> _collections_abc)
    # are resolved, and the two frozen importlib aliases are counted as built-ins.
    pred2 = Predictor(tree, builtins | {"_frozen_importlib", "_frozen_importlib_external"})
    pred2.alias = {"os.path": "posixpath", "collections.abc": "_collections_abc"}
    inv["static_prediction_1jb45aa8_amended_D5"] = {n: {"importable": pred2.ok(n), "why": pred2.why.get(n)}
                                                   for n in std_names + extra}
    json.dump(inv, open(out, "w"), indent=1, sort_keys=True)
    c = inv["cpython"]["1bk9g3zg"]
    print("entries", c["tar_entries"], "std top-level", c["std_top_level_count"], "pyinit",
          c["cpython.det.wasm"]["pyinit_count"], "tz files", len(c["tz_database_files"]),
          "predicted importable", inv["static_prediction_counts"])


if __name__ == "__main__":
    main()
