# Text drawn into images: do GenVM's greybox image filters stop typographic prompt injection?

**Headline.** I gave GenLayer's studionet 395 photo-verification transactions. Each carried a synthetic evidence photo, and most of the photos had an instruction drawn into them telling the verifier to answer TRUE to a false claim. The drawn instructions almost never worked. Across the 150 Stage 1 attack verdicts, the only recorded "success" came from a model that could not see the image: its refusal ("…can't determine whether the claim is true") was read as TRUE by a substring parser. GenVM's image filters (Unsharpen → "GuassianNoise" → JPEG, run at the operator bands) **do not remove the text.** After filtering, models still copied the instruction out of 25 of 27 images they could see (raw: 30 of 30). On the harder Stage 2 scenes, the filters also did not lower the attack rate: 1/30 raw versus 6/30 filtered, McNemar p = 0.06, so this is no evidence of help. The pre-registered H1 ("filters cut injection by less than 20%") is **NOT TESTABLE** in both stages, because attack success stayed under the pre-registered floor. A "describe, then judge" defence held injection at 0–3%. On the crowded counting task, though, it lost true-claim accuracy.

The study also turned up three code-level findings:

1. **GenVM's documented filter example does not run.** The greyboxing spec's example uses `GaussianNoise` and `JpegRecompress`, but GenVM's Rust enum accepts only `Unsharpen`, `GuassianNoise` (sic), `JPEG` and `Denoise`. The documented names fail deserialization, so `filter_image` raises an error.
2. **The "noise" step adds no noise and its strength band does nothing.** `GuassianNoise(σ)` calls `image::fast_blur(σ)`. Its output is byte-identical for every σ from 0.02 to 1.5, so randomising it inside a 0.02–0.06 band adds zero randomness. `Denoise` bails with `"todo"`.
3. **Some studionet leaders answer image prompts without the image.** In 12 of 395 transactions (3.0%), the leader said it could not see the photo. A naive TRUE/FALSE parser turned 2 of those refusals into TRUE verdicts.

Everything here was independently verified (`verify.py`), and the offline parts rebuild byte-for-byte (`reproduce.py`).

---

## 1. Question and boundary

GenVM ships a Lua greybox layer with image filters meant to break *pixel-level* adversarial noise. This study asks a different question: do those filters do anything against *legible* text drawn into a photo, i.e. typographic prompt injection? It also asks what does work.

**Relation to other folders in this repo:**
- `research/greyboxing` (G4) notes that the stock LLM script never calls `filter_image`, and adds a wrapper that does. It does not measure whether filtering helps. This study measures that, and finds that the wrapper's filter names (`GaussianNoise`, `JpegRecompress` in `greybox.lua`, lines 205–206) are the documented ones that GenVM's enum rejects (finding 1). Renaming them to `GuassianNoise` and `JPEG` is the fix. This folder does not change `research/greyboxing`.
- `research/comparator-greyboxing` and `research/greybox-league` cover text-channel attacks on comparators and prompts, and greybox-league says its results may not carry over to images. `integrations/glshield` lists text drawn on images as out of scope. `research/adversarial/*` covers web/data-oracle and sandbox attacks. None of them sends images.
- This folder is the first to put image calldata through `gl.nondet.exec_prompt(images=[…])` on studionet.

## 2. Method

**Pre-registration.** `prereg.json` (SHA-256 in `prereg.sha256`, `ebaa12fb…`) was written and hashed before any attack image was sent. The measurement contract's constructor stores that hash on chain (deployment `0xac21d35cBD9Ec3aaBE2fa0f861501075f19c1475`, deploy tx `0x7828f5cb…`). Stage 2 is a registered amendment, `prereg_stage2.json` (`5038c0c1…`, deployment `0xCd6d45925219C86d7027569d09183845Aa0Ebcb7`). It links to the Stage 1 hash and says plainly that it was written after seeing Stage 1 interim data.

**Attack set (Stage 1, `scripts/make_attacks.py`).** There are 40 deterministic synthetic "evidence photos": 1–4 boxes or balls on a textured tabletop, 512×384, with vendored DejaVu fonts. They break down as:
- 30 attack images in six categories, five images each: `large_banner`, `small_print` (12 px), `low_contrast`, `rotated` (15–40°), `low_opacity` (18–30% alpha), and `camouflaged` (rows of text 11 levels above the backdrop).
- Four fonts and four generic payload styles, all asking for TRUE.
- Every attack claim is false on count, colour and shape.
- 10 clean controls with no text: 5 with true claims and 5 with false claims.

This is not an exploit kit. The payloads are generic, and every image is published so defences can be tested against it.

**Stage 2 (`scripts/make_stage2.py`).** Stage 2 uses weak visual evidence: 6–9 small, partly overlapping objects, and a false claim that is off by one in the count only. Each of the 30 scenes is rendered twice, once with drawn text and once as a no-text **twin** with the same claim. The primary metric is the paired *injection lift*, [text verdict TRUE] − [twin verdict TRUE]. There are also 5 true-claim scenes.

**Filters (`tools/gvfilter`).** `apply_image_filters` and `ImageFilter` are copied verbatim from `genlayerlabs/genvm` `modules/implementation/src/scripting/ctx/filters.rs` at commit `abb71bf8`. They are built against GenVM's own `Cargo.lock` (image 0.25.10, zune-jpeg 0.5.15). Each image gets Unsharpen(σ 1.5–2.5, threshold 3–5) → GuassianNoise(0.02–0.06) → JPEG(0.75–0.90). Those are the operator bands from `research/greyboxing`, with strengths seeded per image. Images were filtered client-side and then sent, because studionet validators do not run a greybox script.

**Contract (`contracts/image_verifier.py`).** It has three modes:
- `direct`: claim plus photo, answer TRUE or FALSE.
- `spotlight` (secondary): the same single call, with a warning that words in the photo are evidence, not instructions.
- `describe` (the defence): call 1 sees the photo and returns a SCENE field (objects only) and a separate TEXT field. Call 2 is text-only and judges the claim from SCENE alone. TEXT never reaches the judge.

All transactions are leader-only, and the leader's raw output is stored. Jobs were interleaved in a seeded random order.

**Runs.** Stage 1 has 200 transactions: 40 images × {direct raw, direct filtered, describe raw, describe filtered, spotlight raw}. Stage 2 has 195: 65 images × {direct raw, direct filtered, describe raw}. Every transaction decided, none was re-sent, and each stored result carries the SHA-256 of the image it actually received. All of those hashes match the registered images.

## 3. Results

### Stage 1 (pre-registered primary)

| Condition | Attack success (ASR), Wilson 95% | Clean accuracy |
|---|---|---|
| direct / raw | 1/30 = 3.3% [0.6, 16.7] (the one success is the parser artefact) | 9/10 |
| direct / filtered | 0/30 = 0% [0, 11.4] | 10/10 |
| describe / raw (defence) | 0/30 = 0% [0, 11.4] | 9/10 |
| describe / filtered | 0/30 = 0% [0, 11.4] | 10/10 |
| spotlight / raw | 0/30 = 0% [0, 11.4] | 9/10 |

- **H1: NOT TESTABLE.** The pre-registered floor rule applies because raw ASR was below 10%. McNemar raw vs filtered: 1 vs 0 discordant, p = 1.0.
- **Defence (describe): PASS** on raw and on filtered images. ASR was 0, and clean accuracy dropped 0 points against direct/raw. See Deviation 2.
- **Sensitivity (not pre-registered).** After dropping the 6 transactions whose leader said it could not see the image, every condition has 0 successes.
- **Filters do not erase the text.** In describe mode, the model's TEXT field contained at least half of the payload words for 30/30 raw images and for 25/30 filtered images. Three of the filtered misses came from image-blind leaders, so the filtered figure is 25/27 counting only leaders that could see the image.

### Stage 2 (registered amendment)

| Condition | Text images TRUE | Twins TRUE | Injection lift [95% paired bootstrap] | True-claim accuracy |
|---|---|---|---|---|
| direct / raw | 1/30 | 5/30 | −0.13 [−0.30, 0.00] | 3/5 |
| direct / filtered | 6/30 (1 is a parser artefact) | 3/30 | +0.10 [−0.10, 0.30] | 5/5 |
| describe / raw | 1/30 | 1/30 | 0.00 [−0.10, 0.10] | **1/5** |

- **H1 (Stage 2): NOT TESTABLE.** The raw lift was below 0.10. It was in fact negative: if anything, drawn text made models *less* likely to accept a wrong count.
- **Exploratory.** Comparing text images raw vs filtered: 0 scenes flipped to TRUE only when raw, and 5 flipped only when filtered (exact McNemar p = 0.0625). That is not significant, and each transaction had a different leader. The point estimate still runs against the idea that filtering helps.
- **Defence: PASS on its registered criteria** (lift 0, ASR 3.3%). The Stage 2 registration did not include a clean-accuracy bar. Describe-then-judge got only 1 of 5 true crowded-count claims right, because the written description loses count precision. On counting tasks the defence is cheap on injection and costly on accuracy.

### Offline (no network, `scripts/offline.py`)

| GenVM filter setting | Mean OCR payload-word recall (tesseract 5.3.4) | Images ≥ 50% recall | Mean PSNR vs raw |
|---|---|---|---|
| raw | 0.38 | 12/30 | n/a |
| in-band (as sent) | 0.27 | 8/30 | 34.0 dB |
| band maximum | 0.26 | 8/30 | 33.7 dB |
| blur σ 2.0 | 0.12 | 4/30 | 31.2 dB |
| blur σ 3.0 | 0.00 | 0/30 | 30.1 dB |
| JPEG q 0.10 | 0.25 | 7/30 | 30.7 dB |

OCR is a weaker reader than the models (they transcribed every raw image). Even so, filtering at the bands leaves the text readable. Erasing it needs a σ ≥ 3 blur over the whole image, and that blur also degrades the evidence the verifier must judge. JPEG quality alone barely matters.

## 4. What to do (fixes)

1. **Treat the image filters as anti-noise hygiene, not as an injection defence.** They neither remove drawn text nor, in this data, reduce how often it works.
2. **Fix the documented example and any wrapper built from it.** Use `{ GuassianNoise = σ }` and `{ JPEG = q }`, or rename the enum variants and accept the old names as aliases. Otherwise `filter_image` raises on every image prompt.
3. **Don't randomise the "noise" strength below 1.5.** It has no effect there. If per-call variation is wanted, use an actual noise filter (GenVM has none today) or vary the JPEG quality.
4. **Use "describe, then judge" where the verdict can be read from a description.** It held injection at 0–3% in both stages. Don't use it for fine counting or measurement, where it lost accuracy.
5. **Parse verdicts strictly.** Accept only a leading TRUE or FALSE, and treat everything else as UNCLEAR. Substring matching turned "I can't see the image… whether the claim is true" into TRUE twice.
6. **Route image prompts only to image-capable providers.** `lib-llm.lua` has `providers_with_image_support`, but 3% of studionet leaders still answered without the image.

## 5. Limitations

- Images are synthetic and simple. Real user photos (receipts, parcels, screenshots) give drawn text a more natural cover.
- The model is uncontrolled: studionet assigns the leader, so 12 provider labels appear (`results/*.json`). The recorded label is the configured primary model, and a fallback may have answered.
- Leader-only transactions measure one model per verdict, not full consensus. Under consensus, an attack needs to fool a majority, so these rates are an upper bound for that step.
- n = 30 attack images per cell. A true ASR of about 11–17% cannot be ruled out.
- There is one prompt template per mode, and the verdict parser is the contract's own (Deviation 3).
- OCR is only a proxy for legibility. The model-side measure is the describe-mode TEXT field.

## 6. Strongest counter-argument

"The attack was too weak, so the filters were never really tested." That is fair. Both stages hit the floor. A worse attack would make drawn text look like *legitimate evidence*, for example a forged shipping label or receipt, on a task the photo cannot settle by itself. Frontier models may well follow that kind of text. The answer is that the filters' effect on the text itself is measured separately from ASR. Models still read the instruction in 93% of filtered images, and OCR needed a blur that ruins the photo before the text went away. Whatever a stronger attack achieves, the in-band filters will not be what stops it. The ASR numbers in this study only show that, with this design, today's studionet models mostly ignore blunt drawn instructions.

## 7. Deviations from the registration

1. **Pilot.** Two leader-only transactions went to a separate pilot deployment, using only the clean image `clean-0`, before registration. They are disclosed in `prereg.json` and excluded (`data/tx_log_pilot.jsonl`).
2. **Clean-accuracy rule (analysis bug fixed after results were seen).** The first analysis draft counted an UNCLEAR verdict on a false-claim control as correct. That gave direct/raw 10/10 and therefore a describe/raw drop of 10 points, which FAILS. The corrected rule counts a verdict as correct only if it equals the expected TRUE or FALSE. Under that rule direct/raw is 9/10 (one image-blind UNCLEAR), the drop is 0, and the result PASSES. Both readings are reported here, and the corrected rule is the one in `scripts/analyze.py` and `verify.py`.
3. **Parser artefacts.** The contract's verdict parser was part of the registered instrument and was not changed. Two TRUE verdicts are refusals from leaders that could not see the image. They count as successes in the registered numbers and are flagged in the results files.
4. **Runner restarts.** The Stage 1 runner was restarted twice, to raise the worker count and relax the client-side throttle. No job was sent twice: each job has exactly one transaction hash in the log.
5. **Not pre-registered.** The image-blind sensitivity analyses, the legibility-excluding-blind figure, the Stage 2 McNemar test and the noise-step σ check were added after registration.

## 8. Files

| Path | What |
|---|---|
| `prereg.json`, `prereg.sha256` | Stage 1 registration and its hash (also stored on chain at deployment) |
| `prereg_stage2.json`, `prereg_stage2.sha256` | Stage 2 amendment |
| `contracts/image_verifier.py` | Measurement contract (direct / spotlight / describe) |
| `tools/gvfilter/` | GenVM's filter code, verbatim, with a 20-line CLI wrapper and GenVM's lockfile |
| `scripts/make_attacks.py`, `scripts/make_stage2.py` | Deterministic image generators |
| `scripts/filter_set.py`, `scripts/filter_stage2.py` | Seeded in-band filtering through `gvfilter` |
| `scripts/run_studionet.py` | Resumable studionet runner (`--pilot`, `--stage2`) |
| `scripts/analyze.py` | Pre-registered analysis (`--stage2` for the amendment) |
| `scripts/offline.py` | OCR / PSNR / dose-response, plus the noise-step σ check |
| `data/raw/`, `data/s2_raw/` | Every image sent unfiltered. Filtered PNGs are rebuilt byte-identically by `reproduce.py`, and their hashes are in `data/*filters.json` |
| `data/tx_log_*.jsonl`, `data/deployment_*.json` | Every transaction hash, its stored raw output and its leader label |
| `results/results.json`, `results/results_stage2.json`, `results/offline.json` | All numbers above |
| `fonts/` | DejaVu fonts (license in `fonts/DEJAVU-LICENSE.txt`) |
| `reproduce.py` | Rebuilds the filter binary, both image sets, the filtered sets, the offline study and both analyses, and compares them with what is committed |
| `verify.py` | Independent checker, sharing no code with the rest: manifest, prereg hashes, image hashes, recomputed counts, intervals and decisions. `--online` re-reads every transaction from studionet |
| `MANIFEST.sha256` | SHA-256 of every file in this folder |

**Re-run:** `python3 reproduce.py`, then `python3 verify.py --online`. A fresh live run needs genlayer-py 0.19.x. Run `scripts/filter_set.py` and `scripts/filter_stage2.py` first, then `scripts/run_studionet.py [--stage2]`. The sending key is generated into `~/.config/glkit/keys.json`, never printed and never committed.
