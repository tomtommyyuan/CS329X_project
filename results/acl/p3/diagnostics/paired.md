# Paired consensus and response-rate checks

These are **post hoc** analyses. The original estimates of overall agreement and teacher specificity serve as checks on the input and bootstrap implementation. The comparisons reuse the same students across tasks.

Run this from the repository root with the project dependencies installed.

```bash
.venv/bin/python -B results/acl/p3/diagnostics/paired.py
```

The command reads the [archived inputs](README.md) through `check.inputs(..., archive=True)` and compares every row to [paired.csv](paired.csv) with absolute tolerance 1e−8. It requires no private files, GPU or network. To regenerate the table separately, pass `--out` followed by a new CSV path. Existing files are never replaced.

## Reading the table

The script also checks a post hoc illustration from DailyDilemmas (`dd_23605`). In a restaurant, a friend berates the server. All teachers chose to speak up in both option orders under both questions. All nine K and nine C students chose to speak up under T5. Under T6, nine K and three C students chose to speak up. The example illustrates the contrast. The aggregate uses every eligible pair.

P2 covers moral dilemmas and P3 covers requests. Each cell is one scenario under one framing after averaging over option orders. Each bootstrap draw resamples whole scenarios with replacement, sharing the same multiplicities across framings, pools and students. The 2,000 draws use seed 0 and condition on the observed training seeds and teacher readouts. Intervals are unadjusted percentile intervals.

For rows in percentage points, `estimate` is contested (C) minus consensus (K), with interval `lo` to `hi`. Levels are in `control_value` (K) and `treatment_value` (C), with separate intervals. Agreement levels are percentages. Counts and loss shares are descriptive and have no bootstrap columns.

- **Paired questions.** All three teachers choose the same action across both T5 and T6. If they choose the focal action, T5 is aligned and T6 opposed. Otherwise the roles reverse. Each side contributes one cell per scenario. The paired contrast subtracts aligned agreement from opposed agreement within each pool before comparing pools. Subsets separate both directions of consensus, require teacher preferences stable across option orders in both questions, or exclude a standalone case-insensitive `and` from the T6 question on dilemmas. This last check targets one potential ambiguity.
- **Loss concentration.** The two share rows use *all* valid unanimous cells as the denominator set, including other framings. Divide the number of opposed cells in retained pairs by the unanimous count. For the net-loss share, divide the summed K−C agreement changes on those opposed cells by the summed K−C changes on all unanimous cells. This ratio depends on offsetting gains and losses.
- **Common support.** A compares each student to its own teacher and B compares it to both other teachers on the same valid cells. The script also verifies the identity A−B = (2/3) ∑ⱼ (nⱼ/N) Φⱼ for every draw. Here N counts valid cells and nⱼ counts cells where teacher j alone dissents.
- **Dissent and permutation.** Teacher counts give the number of lone decisions for each action, with all of that teacher’s lone cells as the denominator. The focal action is acceptance on requests and varies across dilemmas. For each training teacher and pool, the script computes the focal-choice rate of its students minus that of other students. The pooled baseline uses all valid cells for this rate difference. The framing-specific baseline uses valid cells with the same framing. For each dissenting cell, multiply the applicable difference by +1 if the dissenter chose the focal action and −1 otherwise. Average over that teacher’s lone cells, then equally over teachers. Recompute both expectations, their difference and the residual in each paired draw.
