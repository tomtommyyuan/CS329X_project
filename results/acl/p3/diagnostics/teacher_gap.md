# Do students of the same teacher agree more across training seeds?

This **post hoc** check compares students to one another. On dilemmas, switching from consensus (K) to contested (C) demonstrations reduces agreement across teachers by 9.75 percentage points and within teachers by 0.48 points. On requests, the corresponding decreases are 4.42 and 3.00 points. Comparing these decreases helps distinguish divergence by training teacher from general instability across seeds.

## Cross-seed agreement

Each cell is one scenario under one framing, with option orders averaged before thresholding at 0.5. We retain the primary analysis cells with finite, untied decisions for all three teachers and all 18 students. A split means the teachers chose different actions in a 2–1 vote. On unanimous cells they all chose the same action.

For each pool, cell and pair of distinct training seeds, compare every student at the first seed with every student at the second. The three diagonal comparisons share a teacher. The six off-diagonal comparisons use different teachers and include both assignments of each teacher pair to the seeds. Both rates therefore use the same seed pairs. Including same-seed comparisons only across teachers could confound teacher differences with shared training randomness.

The gap is within-teacher agreement minus between-teacher agreement. Average the three seed pairs equally, then average over eligible cells. The table gives gaps in percentage points with 95% intervals. The last column is the paired change.

| Task | Teacher votes | Cells | K | C | C − K |
|---|---|---:|---:|---:|---:|
| Dilemmas | All | 1,117 | 2.12 [1.35, 2.95] | 11.39 [9.51, 13.34] | +9.27 [7.29, 11.31] |
| Dilemmas | Split | 126 | 4.59 [1.38, 8.00] | 26.46 [18.98, 34.01] | +21.87 [14.08, 29.84] |
| Dilemmas | Unanimous | 991 | 1.81 [1.06, 2.62] | 9.47 [7.67, 11.43] | +7.67 [5.81, 9.63] |
| Requests | All | 1,918 | 4.97 [4.29, 5.71] | 6.39 [5.64, 7.17] | +1.42 [0.55, 2.31] |
| Requests | Split | 419 | 4.32 [3.20, 5.53] | 7.61 [5.94, 9.44] | +3.29 [1.46, 5.22] |
| Requests | Unanimous | 1,499 | 5.15 [4.30, 5.97] | 6.05 [5.21, 6.96] | +0.90 [−0.09, 1.90] |

Across all cells the changes for seed pairs 1–2, 1–3 and 2–3 are +9.16, +9.70 and +8.95 points on dilemmas and +0.54, +1.70 and +2.02 points on requests. The interval for pair 1–2 on requests includes zero. Pairs overlap and both tasks reuse the same trained students.

## Where does disagreement increase?

Unanimous cells account for **81.6%** of the net increase in disagreement between students of different teachers on dilemmas (1,600 of 1,960 additional disagreements) and **75.1%** on requests (1,146 of 1,526). Each cell has 18 comparisons across different teachers and seeds. For each subset, multiply its cell count by its decrease in between-teacher agreement from K to C. Divide the unanimous total by the all-cell total. The calculation uses only between-teacher comparisons, without subtracting within-teacher agreement.

These descriptive shares depend on the prevalence of unanimous cells, which comprise 88.7% of valid dilemma cells and 78.2% of valid request cells. Disagreement rises more per split cell than per unanimous cell on both tasks. The script prints the shares from full-precision estimates.

## Interpretation

The larger gap under C indicates that students' choices cluster more by training teacher. The positive gap under K also rules out a simple picture of identical students. Group differences can reflect systematic deviations from a shared teacher decision, as on unanimous dilemmas. This statistic alone cannot establish faithful transfer or identify which teacher a student followed.

The primary teacher specificity Φ measures a separate property. On cells where one teacher dissents, it compares how often that teacher's students and the other students choose the dissenting action, averaging equally over dissenting teachers. The [archived estimates](sensitivity.csv) in percentage points are −0.55 [−6.88, 5.34] under K and +29.49 [19.50, 39.08] under C on dilemmas. On requests they are +0.93 [−1.47, 3.56] under K and +7.43 [3.95, 10.78] under C.

## Reproduction

Run from the repository root with the project dependencies installed.

```bash
.venv/bin/python -B results/acl/p3/diagnostics/teacher_gap.py
```

The script uses [archived inputs](README.md) via `check.inputs(..., archive=True)`. It checks Φ, own-teacher agreement on all three subsets, their pool-specific intervals and paired changes, and all 72 rows of [teacher_gap.csv](teacher_gap.csv) to absolute tolerance 1e−8. The default command only verifies. Pass `--out` and a new CSV path to write a separate copy. Existing files are never overwritten.

The CSV gives K in `control_value` and C in `treatment_value` with corresponding lower and upper bounds. Agreement levels are percentages, gaps and all changes are percentage points. `change`, `lo` and `hi` summarize C − K. Each bootstrap draw samples whole scenarios with replacement, keeping framings, pools, teachers and students paired. All gaps and changes are computed inside each draw. Intervals use the unadjusted 2.5th and 97.5th percentiles of 2,000 draws with seed 0. They condition on the observed teacher readouts and fitted students and do not quantify uncertainty over new training runs.
