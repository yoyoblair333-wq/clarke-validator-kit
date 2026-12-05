import json
T=[]
def t(id,claim,source,printed,tol,method,kind="deterministic"):
    T.append(dict(id=id,claim=claim,source=source,printed=printed,tolerance=tol,method=method,kind=kind))
P2="P2"; P4="P4"
# ---- Part 2 planner (section 3.1, Prop A.8)
tab=[("stop5","Stop after five",5.0000,0.17009,22.0094),("bellman","Bellman policy",8.7067,0.09496,18.2029),("buyall","Buy all rounds",36.0000,0.10127,46.1273)]
for k,name,s,e,o in tab:
    t(f"P2.T.{k}.seats",f"{name}: expected seats",f"{P2} §3.1 table p.3; Prop A.8 p.10",s,"exact at 4 printed decimals","backward induction, float64 and exact rationals")
    t(f"P2.T.{k}.error",f"{name}: error probability",f"{P2} §3.1 table p.3; Prop A.8 p.10",e,"exact at 5 printed decimals","same")
    t(f"P2.T.{k}.objective",f"{name}: total objective",f"{P2} §3.1 table p.3; Prop A.8 p.10",o,"exact at 4 printed decimals","same")
stop=[1.8055,10.0695,33.2975,33.2975,10.0695,1.8055]; cont=[9.2098,14.6123,23.4671,23.4671,14.6123,9.2098]
for k in range(6):
    t(f"P2.A8.stop.k{k}",f"round-0 stop value at k0={k}",f"{P2} Prop A.8 proof table p.10",stop[k],"exact at 4 printed decimals","s_0(k0)")
    t(f"P2.A8.cont.k{k}",f"round-0 continuation value at k0={k}",f"{P2} Prop A.8 proof table p.10",cont[k],"exact at 4 printed decimals","g*7 + E[V_1]")
t("P2.A8.rule","round 1 is bought exactly after k0 in {2,3} (the two closest tallies)",f"{P2} §3.1 p.3; Prop A.8 p.10",[2,3],"set equality","argmin at each k0")
# ---- Part 2 Figure 1 right (digitized)
for L,v in [(100,18.120),(200,25.959),(300,31.989),(400,37.944),(500,43.522)]:
    t(f"P2.F1R.bellman.L{L}",f"Fig 1 right: Bellman objective at L={L}",f"{P2} Fig 1 p.4","%.3f (digitized)"%v,"±0.5 objective units (≈3 px)","policy re-solved at each L",kind="figure-read")
for k,L,v in [("stop5",300,56.109),("stop5",500,89.877),("buyall",100,45.934),("buyall",300,66.586)]:
    t(f"P2.F1R.{k}.L{L}",f"Fig 1 right: {k} objective at L={L}",f"{P2} Fig 1 p.4","%.3f (digitized)"%v,"±0.5","closed form",kind="figure-read")
t("P2.F1R.cross","Fig 1 right: stop-after-five and buy-all lines cross near L≈450",f"{P2} Fig 1 p.4","≈450 (manual read)","±10","solve 5+e5 L = 36+e13 L",kind="figure-read")
# ---- Part 2 §3.3 / Fig 3 heterogeneous
t("P2.H.pH","high-agreement validators have p≈0.891919 so that mean is exactly 0.70",f"{P2} §3.3 p.4",0.891919,"exact at 6 printed decimals","(199·0.70 − 100·0.51)/99")
manualL={5:0.16,25:0.016,49:1.3e-3,97:6.9e-6,199:2.1e-11}
for n,v in manualL.items():
    t(f"P2.F3L.exact.n{n}",f"Fig 3 left: exact hierarchical error at n={n}",f"{P2} Fig 3 p.5",f"{v:g} (manual pixel read)","±0.2 decade","hypergeometric committee law × Poisson–Binomial tail",kind="figure-read")
t("P2.F3L.opt.n199","Fig 3 left: optimized bound at n=N=199",f"{P2} Fig 3 p.5","1.3e-7 (manual)","±0.2 decade","n=N: e^{-2nγ²} (Thm C.4)",kind="figure-read")
t("P2.F3L.coarse.n199","Fig 3 left: coarse bound at n=199",f"{P2} Fig 3 p.5","0.036 (manual)","±0.2 decade","2e^{-nγ²/2}",kind="figure-read")
t("P2.F3.limit","Fig 3: zero-event triangles plotted at 0.5/200,000",f"{P2} Fig 3 p.5","2.5e-6 (manual)","±0.2 decade","0.5/R",kind="figure-read")
manualR={5:0.20,7:0.061,11:0.030,13:0.043,23:3.7e-3,25:1.3e-3,47:2.8e-5,49:7.9e-6,95:3.3e-13,97:3.5e-14}
for n,v in manualR.items():
    t(f"P2.F3R.exact.n{n}",f"Fig 3 right: exact P(p̄_C < p̄ − γ/2) at n={n}",f"{P2} Fig 3 p.5",f"{v:g} (manual pixel read)","±0.2 decade","exact hypergeometric tail",kind="figure-read")
t("P2.F3R.zero","Fig 3 right: committee tail is exactly zero for n ∈ {191,193,199} (plotted at the floor)",f"{P2} Fig 3 p.5","0","exact (= 0)","enumeration")
t("P2.F3.MC","Fig 3: every exact value (13 panel sizes × 2 panels) lies inside the 95% Wilson interval of 200,000 seeded Monte Carlo draws",f"{P2} §3.3, §S1 p.31, §S3 p.35 (seed 20260804)","coverage","all 26 inside 95%; any miss must lie inside 99.9% and is then reported as an expected chance miss","seeded simulation",kind="stochastic")
# ---- Part 2 S1 homogeneous pipeline
S1=[("0.05",0,0.385),("0.05",16,4.1e-5),("0.1",12,4.4e-5),("0.1",16,1.2e-15),("0.2",10,3.7e-9),("0.3",8,3.2e-11)]
for g,r,v in S1:
    t(f"P2.S1.g{g}.r{r}",f"Fig S1: exact ε_r at γ={g}, r={r}",f"{P2} Fig S1 p.31",f"{v:g} (manual pixel read)","±0.15 decade","exact binomial tail on the 18-round statistical schedule",kind="figure-read")
t("P2.S1.MC","Fig S1: exact per-round errors inside the 95% Wilson interval of seeded Monte Carlo (400,000 draws per round)",f"{P2} Fig S1 p.31; §S3 seed 42","coverage","≥ 95% of comparable cells inside 95%; all inside 99.9%","seeded simulation",kind="stochastic")
S2=[("watcher",0.02,0.084),("watcher",0.197,0.0194),("watcher",0.45,1.3e-4),("noappeal",0.45,1.12e-3),("union",0.02,0.60)]
for k,g,v in S2:
    t(f"P2.S2.{k}.g{g}",f"Fig S2: {k} end-to-end error at γ≈{g}",f"{P2} Fig S2 p.32",f"{v:g} (manual pixel read)","±0.15 decade","exact Markov-chain recursion",kind="figure-read")
t("P2.S2.text","fresh-signal watcher (p_a=0.9) at γ=0.2: end-to-end error 'roughly 2.0%'",f"{P2} §S2 p.35; Cor K.27 p.28 ('about 2%')","2.0%","rounds to 2.0% (0.0195 ≤ x < 0.0205)","exact recursion, plus Monte Carlo")
S5=[("watcher",0.02,14.5),("perfect",0.02,13.9),("watcher",0.197,7.33),("perfect",0.197,6.44),("watcher",0.45,5.84)]
for k,g,v in S5:
    t(f"P2.S5.{k}.g{g}",f"Fig S5: {k} expected seats at γ≈{g}",f"{P2} Fig S5 p.33",f"{v:g} (manual pixel read)","±3%","exact recursion / Prop H.4",kind="figure-read")
for g,k,v in [("0.05",0,0.608),("0.05",5,0.391),("0.1",0,0.710),("0.1",5,0.289),("0.2",0,0.874),("0.2",5,0.125),("0.3",0,0.967),("0.3",5,0.033)]:
    t(f"P2.S3.g{g}.k{k}",f"Fig S3: realized round-1 flip probability at γ={g}, k0={k}",f"{P2} Fig S3 p.32",f"{v:.3f} (digitized)","±0.015","binomial tail at n=7",kind="figure-read")
for k,v in [(1,0.023),(2,0.294)]:
    t(f"P2.S3.plugin.k{k}",f"Fig S3: plug-in score h at k0={k}",f"{P2} Fig S3 p.32; Def K.16 p.27",f"{v:.3f} (digitized)","±0.015","Φ(−γ̂√7/σ̂)",kind="figure-read")
t("P2.K17","plug-in score after a 3–2 vote is 'about 30%'",f"{P2} Example K.17 p.27","30%","rounds to 30% (0.295 ≤ x < 0.305)","Def K.16")
# ---- Part 4
t("P4.F2A.ladder","validator-appeal bonds B/W = 7,13,25,49,97,193,385,769",f"{P4} Fig 2 p.6; table p.15; §S1.2 p.21",[7,13,25,49,97,193,385,769],"every entry","appeal = normal + 2, normal_{k+1} = 2·normal_k + 1")
t("P4.F2A.ratio","last bond locks 'about 109.9 times' the first ('roughly a 110-fold increase')",f"{P4} p.15; §3.2 p.4",109.9,"exact at 1 printed decimal","769/7")
t("P4.C3.threshold","1.5B gross return gives private threshold 2/3",f"{P4} Cor C.3 p.13; §4.1 p.7","2/3","exact rational","solve q·B/2 = (1−q)B")
t("P4.C3.cost","with private cost m the threshold is 2/3 + 2m/(3B)",f"{P4} Cor C.3 p.13; §4.1 p.7","2/3+2m/(3B)","exact rational identity on a grid","algebra")
t("P4.F1B.allsubmit","Fig 1B: full entry for g ≤ s/N = 0.03",f"{P4} Fig 1 p.5; Thm D.2 p.14","0.03 (dotted line)","exact","s/N")
t("P4.F1B.nonesubmit","Fig 1B: no entry for g ≥ v+s = 1.3",f"{P4} Fig 1 p.5; Thm D.2 p.14","1.3 (dotted line)","exact","v+s")
t("P4.F1B.fullredundant","Fig 1B: in full entry exactly N−1 = 9 submissions are redundant (curve at 0.9)",f"{P4} §3.1 p.4; Thm D.2","9 (0.9 of N)","exact","N−1")
import json as _j
dig=_j.load(open("figure_readings/digitized.json"))["readings"]
for k,v in dig.items():
    if k.startswith("P4"):
        tol="±0.02" if "F2B" in k else "±0.015"
        t("P4."+k[2:].replace("_","."),f"Part 4 figure value {k}",f"{P4} Fig {'1' if 'F1B' in k else '2'} p.{5 if 'F1B' in k else 6}","%.4f (digitized)"%v,tol,"Thm D.2 bisection" if "F1B" in k else "1−Φ(ln(B/100))^N lognormal",kind="figure-read")
t("P4.F2B.median","Fig 2B: N=1 availability is exactly 0.5 at B = median 100W",f"{P4} §S1.2 p.21",0.5,"exact","lognormal median")
fams=["Bellman-gap (performance-difference) identity on finite examples","calibrated reward signs (Thm C.2)","the 2/3 threshold (Cor C.3)","preemption equilibrium regimes (Thm D.2)","all-pay rent dissipation (Prop D.3)","capital availability (Prop D.5)","joint-dispersion expression (Prop B.3)"]
for i,f in enumerate(fams,1):
    t(f"P4.S2.test{i}",f"unit-test family {i}: {f}",f"{P4} §S2 p.21","passes","all assertions pass","tests/test_part4.py")
# covered elsewhere (not re-targeted)
covered=[("P2 §E.3 table / Fig S4 stars (31.7%,16.3%,5.8%,0.86%,0.12%)","research/od-by-the-numbers B1, B4"),("P2 Fig 2 legend 'Largest integer-grid ratio ≈ 5.968' and χ = 4595/769","research/od-by-the-numbers B3"),("P2 Fig S6 lines 0.0671 and 0.0604(3)","research/od-by-the-numbers A1, A2")]
open_choices=[
 "Planner ties (stop value = continuation value): stop. No exact tie is expected at the printed precision.",
 "Planner error probability = E[posterior probability that the final strict-majority decision of the last bought round differs from D]; expected seats include round 0.",
 "Planner policy for 'Stop after five' and 'Buy all rounds' are open-loop; the Bellman policy uses the whole history (sufficient state (r, A_r, d_r)).",
 "Fig 1 right: the policy is re-solved at every L; L grid 0..500 step 1 for the figure.",
 "Heterogeneous population: p_H = 88.3/99 exactly; panel sizes {5,7,11,13,23,25,47,49,95,97,191,193,199} read from Fig 3.",
 "Fig 3 right event is strict: p̄_C < p̄ − γ/2 with γ = 0.2.",
 "Optimized two-stage bound: infimum over t ∈ (0, γ) on a 20,001-point grid refined by golden-section search; for n = N the direct bound e^{-2nγ²}; bounds capped at 1 for display.",
 "Monte Carlo uses numpy.random.default_rng(seed) with the paper's seeds (20260804 heterogeneous, 42 homogeneous). The paper's generator and draw order are unknown, so our random streams are not claimed identical to the paper's; only statistical agreement is tested.",
 "Statistical schedule: 18 rounds 5,7,11,13,23,25,47,49,95,97,191,193,383,385,767,769,1535,1535 (the uncapped 1537 capped at 1535, Def D.1).",
 "Fig S1 Monte Carlo: 400,000 draws per round (inferred from the plotted event counts, consistent with §S3 '200,000 or 400,000').",
 "Fresh-signal watcher: appeals at a nonterminal round exactly when its fresh signal (correct w.p. p_a = 0.9, independent) differs from the round decision; D∞ = Accept without loss of generality.",
 "Fig S2/S5 margin grid: 18 points, linspace(0.02, 0.45, 18) (read from the marker spacing).",
 "Fig S3: D∞ = Accept; realized flip probability = P(d_1 ≠ d_0 | k_0) at n_1 = 7; plug-in score set to 0 when σ̂ = 0.",
 "Part 4 Fig 1B: interior root by bisection to 1e-13; Fig 2B: ln K ~ Normal(ln 100, 1).",
 "Figure values marked 'digitized' come from figure_readings/digitize.py, which was written and run before any derivation code; 'manual pixel read' values were read from the same embedded images with axis calibration from tick/grid pixels. Both sets are frozen here.",
]
pre=dict(
 title="Clean-room companion code for GenLayer research Parts 2 and 4: pre-registration",
 written="2026-12-05, before any derivation code was written or run",
 sources=dict(repo="github.com/genlayerlabs/research",commit="9ffae92cf4d102a8527a074eafbbd830af2ea721",
   P2=dict(file="papers/part-2-adaptive-economic-disambiguation.pdf",sha256="05650b5890d6b0394f99331728b9e28d1dbc9f73c33fe70490c7a08a69198a6b"),
   P4=dict(file="papers/part-4-multi-agent-appeal-games.pdf",sha256="68f7f4dae2e666da50624006ad4f77c003bae4c18a95c1a5706f7a4ac554f78a")),
 classification={"reproduced exactly":"printed value equals the derived value rounded to the printed digits (or set/sequence/identity equality)",
   "within tolerance":"figure-read or 'about' values inside the stated tolerance; stochastic checks inside their stated interval",
   "not reproduced":"anything else; reported with the derivation that differs, as a question about the text"},
 seeds=dict(heterogeneous=20260804,homogeneous=42,part4_tests=20261205),
 open_modelling_choices=open_choices,
 covered_elsewhere_not_retargeted=[dict(item=a,see=b) for a,b in covered],
 targets=T)
json.dump(pre,open("prereg.json","w"),indent=1,ensure_ascii=False)
print(len(T))
