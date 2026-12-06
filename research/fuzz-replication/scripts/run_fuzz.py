#!/usr/bin/env python3
"""Build and run the 11 GenVM fuzz harnesses from a clean, pinned checkout, exactly as
GenLayer's own test runner does, and write one data/<name>.json per target (numbers only).

Run scripts/setup.sh first. Then, from a clean shell:

    MANAGER_ROOT=/path/to/genvm-manager python3 scripts/run_fuzz.py

Environment (all optional except MANAGER_ROOT):
    MANAGER_ROOT   genvm-manager checkout at 81ffbf0, submodule + third-party materialised
    TD_EXEC        target-dir for executor+SDK builds   (default $MANAGER_ROOT/../td-exec)
    TD_MGR         target-dir for manager builds         (default $MANAGER_ROOT/../td-mgr)
    AFL_EXEC       cargo-afl 0.15.x binary for executor+SDK   (default: cargo-afl on PATH)
    AFL_MGR        cargo-afl 0.18.x binary for manager         (default: cargo-afl on PATH)
    MGR_XDG        XDG_DATA_HOME holding cargo-afl 0.18's runtime (set by setup.sh)
    PRIVATE_DIR    where any crash/hang input is written       (default $MANAGER_ROOT/../private)
    W79_BASE_S     baseline seconds (default 30)
    W79_LONG_S     long-run seconds (default 3600)

Any crash, hang or crashing seed is written ONLY under PRIVATE_DIR; the public data/<name>.json
records counts alone. The host target is the build host's own triple.
"""
import hashlib, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

MGR = Path(os.environ.get("MANAGER_ROOT", "")).resolve()
if not MGR.is_dir():
    sys.exit("set MANAGER_ROOT to a genvm-manager checkout (see scripts/setup.sh)")
EXE = MGR / "executors/v0.4.x/executor"
SDK = EXE / "crates/sdk-rs"
IMPL = MGR / "implementation"
HOST = subprocess.check_output(["rustc", "-vV"], text=True).split("host: ")[1].split()[0]
TD_EXEC = Path(os.environ.get("TD_EXEC", MGR.parent / "td-exec"))
TD_MGR = Path(os.environ.get("TD_MGR", MGR.parent / "td-mgr"))
AFL_EXEC = os.environ.get("AFL_EXEC", "cargo-afl")
AFL_MGR = os.environ.get("AFL_MGR", "cargo-afl")
MGR_XDG = os.environ.get("MGR_XDG", "")
PRIV = Path(os.environ.get("PRIVATE_DIR", MGR.parent / "private"))
HERE = Path(__file__).resolve().parent.parent
DATA = HERE / "data"
RUNDIR = MGR.parent / "run"
PROG = MGR.parent / "progress.log"
BASE_S = int(os.environ.get("W79_BASE_S", "30"))
LONG_S = int(os.environ.get("W79_LONG_S", "3600"))
SEED_CRASH_RE = re.compile(r"Test case '([^']*)' results in a crash")

TARGETS = [
    ("leader-result-raw", EXE, "fuzzing", AFL_EXEC, TD_EXEC, "executor"),
    ("leader-result-structured", EXE, "fuzzing", AFL_EXEC, TD_EXEC, "executor"),
    ("entry-data-raw", EXE, "fuzzing", AFL_EXEC, TD_EXEC, "executor"),
    ("entry-data-structured", EXE, "fuzzing", AFL_EXEC, TD_EXEC, "executor"),
    ("runners-parse-raw", EXE, "fuzzing", AFL_EXEC, TD_EXEC, "executor"),
    ("runners-parse-structured", EXE, "fuzzing", AFL_EXEC, TD_EXEC, "executor"),
    ("genvm-storage", EXE, "fuzzing", AFL_EXEC, TD_EXEC, "executor"),
    ("gvm-tree-map", SDK, "fuzzing,storage,dont_define_wasi_storage", AFL_EXEC, TD_EXEC, "sdk"),
    ("gvm-gl-call-roundtrip", SDK, "fuzzing,storage,dont_define_wasi_storage", AFL_EXEC, TD_EXEC, "sdk"),
    ("genvm-modules-complete-json", IMPL, "vendored-lua,fuzzing", AFL_MGR, TD_MGR, "manager"),
    ("genvm-modules-normalize-whitespace", IMPL, "vendored-lua,fuzzing", AFL_MGR, TD_MGR, "manager"),
]

AFL_ENV = {
    "AFL_AUTORESUME": "1", "AFL_BENCH_UNTIL_CRASH": "1", "AFL_FUZZER_LOOPCOUNT": "20",
    "AFL_NO_CFG_FUZZING": "1", "AFL_NO_FASTRESUME": "1", "AFL_NO_WARN_INSTABILITY": "1",
    "AFL_TRY_AFFINITY": "1", "AFL_NO_STARTUP_CALIBRATION": "1",
    "AFL_SKIP_CPUFREQ": "1", "AFL_I_DONT_CARE_ABOUT_MISSING_CRASHES": "1",
    "CARGO": "cargo", "CARGO_BUILD_JOBS": "1",
}


def log(m):
    s = f"[{time.strftime('%H:%M:%S')}] {m}"
    print(s, flush=True)
    with open(PROG, "a") as f:
        f.write(s + "\n")


def preload_so(td): return td / HOST / "debug" / "libgenvm_fuzz_preload.so"
def mutator_dir(root, name): return root / "fuzz" / "mutators" / name
def mutator_so(td, name): return td / HOST / "debug" / ("libfuzz_mutator_" + name.replace("-", "_") + ".so")
def binpath(td, name): return td / HOST / "debug" / "examples" / ("fuzz-" + name)


def env_(extra=None, afl=None):
    e = dict(os.environ); e.update(AFL_ENV)
    if afl == AFL_MGR and MGR_XDG:
        e["XDG_DATA_HOME"] = MGR_XDG
    if extra: e.update(extra)
    return e


def run(cmd, cwd, env, logp, timeout=None):
    with open(logp, "wb") as out:
        return subprocess.run([str(c) for c in cmd], cwd=str(cwd), env=env,
                              stdout=out, stderr=subprocess.STDOUT, timeout=timeout).returncode


def build_preload(td):
    if preload_so(td).exists(): return True
    log(f"  build preload -> {td.name}")
    run(["cargo", "build", "--manifest-path", MGR / "crates/fuzzing/preload/Cargo.toml",
         "--target", HOST, "--target-dir", td, "--color=never"], MGR, env_(),
        MGR.parent / f"{td.name}-preload.log", timeout=1800)
    return preload_so(td).exists()


def build_mutator(root, name, td):
    md = mutator_dir(root, name)
    if not (md / "Cargo.toml").is_file(): return None
    log(f"  build mutator {name}")
    run(["cargo", "build", "--manifest-path", md / "Cargo.toml", "--target", HOST,
         "--target-dir", td, "--color=never"], root, env_(),
        MGR.parent / f"{td.name}-mut-{name}.log", timeout=1800)
    return mutator_so(td, name) if mutator_so(td, name).exists() else "FAIL"


def build_example(name, root, features, afl, td):
    log(f"  build example fuzz-{name}")
    run([afl, "afl", "build", "--target", HOST, "--target-dir", td, "--example",
         f"fuzz-{name}", "--features", features, "--color=never"], root, env_(afl=afl),
        MGR.parent / f"{td.name}-ex-{name}.log", timeout=3000)
    if binpath(td, name).exists():
        # DWARF only; code, instrumentation and coverage map are unchanged (disk)
        subprocess.run(["strip", "--strip-debug", str(binpath(td, name))], check=False)
    return binpath(td, name).exists()


def stage_seeds(name, root):
    sd = RUNDIR / name / "seeds"
    if sd.exists(): shutil.rmtree(sd)
    sd.mkdir(parents=True)
    n = 0
    for d in (root / "fuzz" / f"inputs-{name}", root / "fuzz" / f"inputs-{name}-curated"):
        if not d.is_dir(): continue
        for p in sorted(d.rglob("*")):
            if p.is_file() and not (sd / p.name).exists():
                shutil.copyfile(p, sd / p.name); n += 1
    h = hashlib.sha256()
    for p in sorted(sd.iterdir()):
        h.update(p.name.encode()); h.update(p.read_bytes())
    return sd, n, h.hexdigest()


def parse_stats(out):
    fs = out / "main" / "fuzzer_stats"
    d = {}
    if fs.exists():
        for ln in fs.read_text().splitlines():
            if ":" in ln:
                k, v = ln.split(":", 1); d[k.strip()] = v.strip()
    return d


def fuzz(name, root, td, afl, seeds, secs, tag, background=False):
    out = RUNDIR / name / f"out-{tag}"
    if out.exists(): shutil.rmtree(out)
    out.mkdir(parents=True)
    env = env_({"AFL_PRELOAD": str(preload_so(td))}, afl=afl)
    if mutator_so(td, name).exists():
        env["AFL_CUSTOM_MUTATOR_LIBRARY"] = str(mutator_so(td, name))
    logp = RUNDIR / name / f"fuzz-{tag}.log"
    cmd = [str(c) for c in [afl, "afl", "fuzz", "-c", "-", "-t", "5000+", "-S", "main",
           "-i", seeds, "-o", out, "-V", str(secs), binpath(td, name)]]
    if background:
        fh = open(logp, "wb")
        return subprocess.Popen(cmd, cwd=str(root), env=env, stdout=fh,
                                stderr=subprocess.STDOUT), fh, out, logp
    run(cmd, root, env, logp, timeout=secs + 600)
    return out, logp


def collect(name, out, logp):
    st = parse_stats(out)
    console = logp.read_text(errors="replace") if logp.exists() else ""
    sc = sorted(set(SEED_CRASH_RE.findall(console)))
    cr = list((out / "main" / "crashes").glob("id:*")) if (out / "main" / "crashes").is_dir() else []
    hg = list((out / "main" / "hangs").glob("id:*")) if (out / "main" / "hangs").is_dir() else []
    return st, sc, cr, hg


def save_private(name, tag, items, kind):
    if not items: return 0
    dd = PRIV / f"{name}-{tag}-{kind}"
    dd.mkdir(parents=True, exist_ok=True)
    for i, p in enumerate(items):
        shutil.copyfile(p, dd / f"{kind}-{i:03d}.bin")
    return len(items)


def pack(st, sc, cr, hg, nseeds):
    cc = int(st.get("corpus_count", 0) or 0)
    return {"execs_done": int(st.get("execs_done", 0) or 0),
            "execs_per_sec": float(st.get("execs_per_sec", 0) or 0),
            "corpus_count": cc, "corpus_growth": cc - nseeds,
            "bitmap_cvg": st.get("bitmap_cvg", ""), "stability": st.get("stability", ""),
            "saved_crashes": int(st.get("saved_crashes", 0) or 0),
            "saved_hangs": int(st.get("saved_hangs", 0) or 0),
            "crashing_seeds": len(sc), "n_crash_files": len(cr), "n_hang_files": len(hg)}


def verdict(res):
    b, l = res["baseline_30s"], res["run_1h"]

    def cvg(x):
        try: return float(str(x["bitmap_cvg"]).rstrip("%"))
        except Exception: return 0.0
    g30, g1h = b["corpus_growth"], l["corpus_growth"]
    res["H1_doubled"] = g1h > 2 * g30 and g30 >= 0
    crash = any(x[k] for x in (b, l) for k in ("saved_crashes", "saved_hangs", "crashing_seeds"))
    res["verdict"] = ("CRASH" if crash else "MORE_PATHS" if g1h > g30
                      else "COVERAGE_GAIN" if cvg(l) > cvg(b) else "SATURATED")


def one(spec):
    name, root, feat, afl, td, line = spec
    res = {"name": name, "line": line, "features": feat}
    if not build_preload(td): res["status"] = "BUILD_FAIL_PRELOAD"; return res, None
    mut = build_mutator(root, name, td); res["has_mutator"] = bool(mut) and mut != "FAIL"
    if mut == "FAIL": res["status"] = "BUILD_FAIL_MUTATOR"; return res, None
    if not build_example(name, root, feat, afl, td): res["status"] = "BUILD_FAIL_EXAMPLE"; return res, None
    seeds, n, sha = stage_seeds(name, root)
    res["binary_debuginfo_stripped"] = True
    res["seeds"] = n; res["seed_sha256"] = sha
    log(f"  {name}: {n} seeds; 30s baseline")
    out, logp = fuzz(name, root, td, afl, seeds, BASE_S, "30s")
    res["_b"] = collect(name, out, logp)
    return res, (name, root, td, afl, seeds)


def finish(res, ctx, out, logp):
    name, root, td, afl, seeds = ctx
    n = res["seeds"]
    s30, sc30, cr30, hg30 = res.pop("_b")
    s1h, sc1h, cr1h, hg1h = collect(name, out, logp)
    res["baseline_30s"] = pack(s30, sc30, cr30, hg30, n)
    res["run_1h"] = pack(s1h, sc1h, cr1h, hg1h, n)
    priv = (save_private(name, "30s", cr30, "crash") + save_private(name, "1h", cr1h, "crash")
            + save_private(name, "30s", hg30, "hang") + save_private(name, "1h", hg1h, "hang"))
    if sc30 or sc1h:
        d = PRIV / f"{name}-crashing-seeds"; d.mkdir(parents=True, exist_ok=True)
        (d / "names.txt").write_text("\n".join(sorted(set(sc30 + sc1h))))
        priv += 1
    res["private_findings"] = priv
    verdict(res)
    res["status"] = "OK"
    (DATA / f"{name}.json").write_text(json.dumps(res, indent=2))
    log(f"  DONE {name}: {res['verdict']} "
        f"g30={res['baseline_30s']['corpus_growth']} g1h={res['run_1h']['corpus_growth']} "
        f"priv={priv}")
    binpath(td, name).unlink(missing_ok=True)
    for f in (td / HOST / "debug" / "examples").glob("fuzz_" + name.replace("-", "_") + "-*"):
        f.unlink(missing_ok=True)
    for tag in ("30s", "1h"):
        q = RUNDIR / name / f"out-{tag}" / "main" / "queue"
        if q.is_dir(): shutil.rmtree(q)


def run_pair(specs):
    staged = []
    for spec in specs:
        try:
            res, ctx = one(spec)
        except Exception as e:
            (DATA / f"{spec[0]}.json").write_text(json.dumps({"name": spec[0], "status": "ERROR", "error": str(e)}, indent=2))
            continue
        if ctx is None:
            (DATA / f"{res['name']}.json").write_text(json.dumps(res, indent=2))
        else:
            staged.append((res, ctx))
    procs = []
    for res, ctx in staged:
        name, root, td, afl, seeds = ctx
        p, fh, out, logp = fuzz(name, root, td, afl, seeds, LONG_S, "1h", background=True)
        procs.append((res, ctx, p, fh, out, logp, time.time() + LONG_S + 600))
        log(f"  {name}: 1h run launched")
    for res, ctx, p, fh, out, logp, dl in procs:
        while p.poll() is None and time.time() < dl:
            time.sleep(10)
        if p.poll() is None:
            p.terminate(); time.sleep(5); p.kill()
        fh.close()
        try:
            finish(res, ctx, out, logp)
        except Exception as e:
            log(f"  finish ERROR {ctx[0]}: {e}")


def main():
    DATA.mkdir(parents=True, exist_ok=True); PRIV.mkdir(parents=True, exist_ok=True)
    which = sys.argv[1:] or [t[0] for t in TARGETS]
    todo = [t for t in TARGETS if t[0] in which and not (DATA / f"{t[0]}.json").exists()]
    i = 0
    while i < len(todo):
        if shutil.disk_usage("/").free / 1e9 < 1.5:
            log("PAUSE: free disk < 1.5G; stopping"); break
        if i + 1 < len(todo) and todo[i + 1][4] == todo[i][4]:
            run_pair([todo[i], todo[i + 1]]); i += 2
        else:
            run_pair([todo[i]]); i += 1
    log("ALL DONE")


if __name__ == "__main__":
    main()
