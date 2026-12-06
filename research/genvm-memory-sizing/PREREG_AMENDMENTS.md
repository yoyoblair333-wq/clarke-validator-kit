# Amendments to the pre-registration

Each amendment is dated, says what changed and why, and says whether any measured data had been seen when it was made. `PREREG.md` itself is unchanged since commit `3eb529d1`.

## A1 (5 Dec 2026). The autodetection check gets 5 discriminating rounds (`per_gib: 4`)

- **What.** The 5 registered rounds (`per_gib: 1`) are kept and reported. 5 more rounds start the manager with `per_gib: 4` (a documented knob, `genvm-manager.yaml:15`); nothing else changes.
- **Why.** Between the pre-registration and the check, the machine lost all its swap (another study removed its swap file) and free RAM was 3.1 GiB. With `per_gib: 1` both readings the docs contrast, "free" (`MemFree`) and "available" (`MemAvailable`), give fewer than 8 permits and are raised to the floor of 8, so the registered check could not tell them apart. With `per_gib: 4`, free RAM (1.6-1.8 GiB at the time) gives 4 → raised to 8, while available RAM (5.9 GiB) would give 20.
- **Seen before the change:** the 5 registered rounds (all 8 permits).

## A2 (5 Dec 2026). The swap arm has 0.75 GiB of swap, not 1.5 GiB

- **What.** Arm `swap` uses `memory.memsw.limit_in_bytes` = 2 GiB + 768 MiB. The swap is a 768 MiB swap file made for this study in its own work folder, enabled with `swapon` and removed at the end.
- **Why.** The host swap the plan relied on was gone (see A1), and the work folder has a 2 GiB disk budget on a machine whose disk had filled earlier the same day.
- **Seen before the change:** the single-run phase (it fixes the workload: `vecdb`, as the rule picks), the admission phase and the A1 rounds. No concurrency round had run.

## A3 (5 Dec 2026). The manager keeps its inherited `oom_score_adj`

- **What.** The manager runs with the `oom_score_adj` it inherits (0); each executor is still raised to +500 by the sampler.
- **Why.** Lowering a score needs `CAP_SYS_RESOURCE`, which the build machine's root does not have (`capsh`: `!cap_sys_resource`); the first admission start failed on that write and recorded nothing. The intent (the kernel kills a run before the manager) still holds: an executor at +500 with about 1 GiB resident outranks a 30 MiB manager at 0.
- **Seen before the change:** the single-run phase and the A1 rounds.

## Note on the admission rule (no change)

The registered rule calls a run "waiting" if it starts no earlier than 0.05 s before the first run of its round *ends*, where "ends" is when the client has its result. In round 2 of the 32-permit case the fifth run started 21.73 s after submission and the first client-side end came at 21.82 s: the manager frees the permits when the executor exits, before the client has fetched the result. The rule therefore counts that round as "no run waited". It is reported as the rule gives it; the start times are printed beside it (four runs start within 0.06 s, the fifth after 20.7-23.3 s in every round).

## A4 (5 Dec 2026). The rc19 comparison is the registered minimum: nondet class only

- **What.** On `v0.6.0-rc19` only the nondet class was run (all 9 contracts, 10 runs each). The det and sync classes were not run on rc19. The test host is imported from the rc19 tag, as for rc17 from its own tag. rc19 ships executor `v0.4.0` (rc17 ships `v0.4.0-rc1`); its binaries were patched with the release's own `genvm-post-install` (patchelf), which rc17's did not need. Its manifest was trimmed to `v0.4.0` the same way, and its module ports moved the same way. Its `config/genvm-manager.yaml` differs from rc17's only in the schema comment line.
- **Why.** The work session was restarted part-way, the disk had under 3 GB free, and the two releases could not be unpacked side by side within the 2 GiB budget; rc17 was deleted before rc19 was unpacked.
- **Seen before the change:** every rc17 phase.

## A5 (5 Dec 2026). What the concurrency phase actually measured

- **What happened.** Every study on the build machine runs inside one shared 6 GiB memory cgroup. During the concurrency phase other studies' processes filled it (and the swap file: 760 of 768 MiB in use by the end, most of it not this study's). The kernel log (`data/oom_kills.tsv`) shows OOM kills triggered by that **shared** limit, taking executors of this study (scored +500) and, at least three times, other studies' processes. The 2 GiB scaled-host cgroup's own limit was never hit in the no-swap arm (`failcnt` 0, `data/cgroup_counters.json`), so the 4 no-swap kills at N = 3 cannot be attributed to the scaled host. In the swap arm, from round 2 of N = 2 on, every run was killed, some within 1.4 s of starting, which is the shared machine running out, not the workload.
- **Consequence.** No step of the swap arm had every round touch swap, so by its registered rule **H3 is not testable**. The clean rounds are reported descriptively. Nothing is re-run: the shared limit is outside this study's control.
- **Seen before the change:** all data.

## Harness change for A1 and A3

`scripts/harness.py` is the one frozen input changed after the pre-registration. The whole change is in `prereg/harness-amendments-A1-A3.diff`: a `--per-gib` option (A1) and `mgr_adj=None` in place of −500 (A3). The new hash is in `prereg/amended_inputs.sha256`. `verify.py` checks that this file is the only frozen input that changed, and that the diff adds nothing else.
