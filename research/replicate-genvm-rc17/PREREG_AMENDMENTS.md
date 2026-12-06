# Amendments to PREREG.md

## A1, 5 Dec 2026, after the rc17 main run and before any rc19 download: rc19 not run, sources compared instead

**What changes.** Run 4 (the rc19 main run and its rerun) is dropped. In its place, `data/raw/rc19_vs_rc17_sources.txt` records the rc17 to rc19 source differences for the files this study depends on: the release filter, the release pipeline, the system suites and the snapshot code in `integration.py`.

**Why.** The disk limit on this shared machine was tightened to about 2 GB for this study's working directory while the rc17 run was in progress. The rc17 install alone, as the release job leaves it, took 3.4 GB: 1.79 GB unpacked plus about 1.74 GB of executor caches written by `genvm-post-install --precompile=true` (`data/raw/rc17_unpacked_bytes.txt`; cache sizes logged during the run). The rc19 install would need about as much. Skipping `--precompile` would mean running a different setup from the release job's, so rc19 is not run at all rather than run differently.

**Effect on the hypotheses.** None. H1-H3, NC1, NC2 and F1-F6 were all pre-registered on rc17. Only the "for comparison" rc19 row is lost.
