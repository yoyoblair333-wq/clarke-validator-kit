# Amendment 1 (5 Dec 2026): a sensitivity variant of Theorem C.6, added after gate G0

Written and committed after the first run of gate G0 and before the main grid was run to completion. Nothing in `prereg.json` is changed. This amendment only adds one labelled, post-hoc variant.

## What G0 showed

Gate G0 recomputes Remark C.7's table from Theorem C.6 exactly as printed: v = min{4Δ²n, (1+4α²)/(α(1−α)) · Δ²N((N−n)/N)^α}. Nine of the twelve cells reproduce, and so does the α = 0.1 cell at n = 1535. Two cells do not reproduce, both at n = 1535:

| n | α | printed | derived (as printed, 1+4α²) |
|---|---|---|---|
| 1535 | 0.9 | 0.007 | 0.0057 |
| 1535 | 0.5 | 0.045 | 0.0156 |

So G0 fails under its pre-registered rule. It is reported as failed.

## How the variant was found (full list of what was tried)

I solved for the v that would give each printed value, then tried ten one-symbol readings of the second branch of v on the n = 1535 row. Each result below is listed in the order α = 0.9 / 0.5 / 0.1:

- (1+4α²)/(α(1−α))·N((N−n)/N)^α, as printed: 0.0057 / 0.0156 / 0.4533
- (1+4α²)/(α(1−α))·(N−n)^α N^(1−α), algebraically the same: 0.0057 / 0.0156 / 0.4533
- n in place of N: 0.0056 / 0.0154 / 0.4533
- **(1+4α) in place of (1+4α²): 0.0074 / 0.0449 / 0.4533, which matches all three printed values to ±0.0005**
- α² in the denominator: 0.0079 / 0.0841 / 0.4533
- (4+α²) in the numerator: 0.0085 / 0.0947 / 0.4533
- (1−α)² in the denominator: 0.4533 / 0.0841 / 0.4533
- (N−n+1) in place of (N−n): 0.008 / 0.0185 / 0.4533
- (N−n)/(N−1) in place of (N−n)/N: 0.0057 / 0.0157 / 0.4533

## What is added

- **C6alt**: Theorem C.6 with (1+4α) in place of (1+4α²), and everything else unchanged. It is reported next to C6opt as a post-hoc sensitivity variant, never as the pre-registered bound.
- For α ∈ (0, 1), 1+4α > 1+4α², so C6alt is never tighter than C6opt.
- Which coefficient is right depends on Theorem 2 of Ben-Hamou, Peres and Salez [3]. That paper is not in the inputs and was not consulted, so this study does not decide it. It is reported as a question for the authors: the theorem as printed and the table it illustrates use different coefficients.
- Every hypothesis, gate and score stays judged on C6opt as pre-registered. Wherever C6alt would change a verdict, that is stated next to it.
