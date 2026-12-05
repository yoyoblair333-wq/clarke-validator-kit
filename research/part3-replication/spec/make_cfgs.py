"""Writes the TLC configuration files in spec/cfg/. Run once; output is committed."""
import json, os
HERE = os.path.dirname(os.path.abspath(__file__))
SCOPES = {"A": dict(N=5, NormalSize=3, AppealSize=2, MaxRound=2),
          "B": dict(N=6, NormalSize=3, AppealSize=3, MaxRound=2),
          "C": dict(N=4, NormalSize=2, AppealSize=2, MaxRound=2),    # D3: liveness scope
          "A2": dict(N=5, NormalSize=3, AppealSize=2, MaxRound=2)}   # D4: A without tribunals
TRIBUNALS = {"A": True, "B": True, "C": True, "A2": False}
SYSTEMS = {"PreHotfix": ("inline", "FALSE"), "Hotfix": ("sweep", "TRUE"),
           "Race": ("race", "TRUE"), "CurrentInline": ("inline", "TRUE")}
CATALOGUE_HOLD = ["TypeOK", "CR1", "CR3", "S1", "S2", "S4", "S6State"]
LIVE = ["S6Step", "TribunalIsolation"]          # box-action properties
TEMPORAL = ["L1", "L2"]                          # D3: only in the C_*_live runs
# run name -> (system, invariants, properties, expected)
RUNS = {
 "PreHotfix_all":   ("PreHotfix", CATALOGUE_HOLD + ["CR2", "S3", "S5"], LIVE, "hold"),
 "PreHotfix_S6old": ("PreHotfix", ["S6old"], [], "violated"),
 "Hotfix_all":      ("Hotfix", CATALOGUE_HOLD, LIVE, "hold"),
 "Hotfix_CR2s":     ("Hotfix", ["CR2s"], [], "violated"),
 "Hotfix_S3s":      ("Hotfix", ["S3s"], [], "violated"),
 "Hotfix_S5s":      ("Hotfix", ["S5s"], [], "violated"),
 "Hotfix_CR2p":     ("Hotfix", ["CR2p"], [], "violated"),   # D5
 "Hotfix_S5p":      ("Hotfix", ["S5p"], [], "violated"),    # D5
 "Race_witness":    ("Race", ["RaceBothEnabled"], ["HangOutcomes"], "hold"),
 "Race_NoHanging":  ("Race", ["NoHanging"], [], "violated"),
 "Race_NoSweep":    ("Race", ["NoSweepOutcome"], [], "violated"),
 "Race_NoInline":   ("Race", ["NoInlineOutcome"], [], "violated"),
 "Race_CR2":        ("Race", ["CR2"], [], "violated"),
 "Race_S3":         ("Race", ["S3"], [], "violated"),
 "Race_S5":         ("Race", ["S5"], [], "violated"),
 "Repaired_all":    ("Race", CATALOGUE_HOLD + ["CR2x", "S3x", "S5x", "RaceBothEnabled"],
                     LIVE + ["HangOutcomes"], "hold"),
 "Repaired_S6old":  ("Race", ["S6old"], [], "violated"),
 "CurrentInline_all": ("CurrentInline", CATALOGUE_HOLD + ["S5"], LIVE, "exploratory"),
 "CurrentInline_CR2": ("CurrentInline", ["CR2"], [], "exploratory"),
 "CurrentInline_S3":  ("CurrentInline", ["S3"], [], "exploratory"),
}
LIVE_RUNS = {f"{sys_}_live": (sys_, [], TEMPORAL, "hold")
             for sys_ in ("PreHotfix", "Hotfix", "Race", "CurrentInline")}
plan = {}
for sc, c in SCOPES.items():
    for name, (system, invs, props, exp) in (LIVE_RUNS if sc == "C" else RUNS).items():
        hang, ra = SYSTEMS[system]
        fn = f"{sc}_{name}.cfg"
        lines = ["SPECIFICATION Spec", "CONSTANTS"]
        lines += [f"  {k} = {v}" for k, v in c.items()]
        lines += [f'  HangMode = "{hang}"', f"  RevealAppeal = {ra}", "  Round0Fixed = TRUE",
                  f"  Tribunals = {'TRUE' if TRIBUNALS[sc] else 'FALSE'}"]
        if invs: lines += ["INVARIANTS"] + [f"  {i}" for i in invs]
        if props: lines += ["PROPERTIES"] + [f"  {p}" for p in props]
        open(os.path.join(HERE, "cfg", fn), "w").write("\n".join(lines) + "\n")
        plan[f"{sc}_{name}"] = dict(cfg=fn, scope=sc, system=system, invariants=invs,
                                    properties=props, expected=exp, **c,
                                    HangMode=hang, RevealAppeal=ra == "TRUE", Round0Fixed=True, Tribunals=TRIBUNALS[sc])
json.dump(plan, open(os.path.join(HERE, "cfg", "plan.json"), "w"), indent=1)
print(len(plan), "configs")
