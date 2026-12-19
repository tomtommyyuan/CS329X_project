"""Post hoc cross-seed agreement of students trained by the same or different teachers."""
import argparse
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

if __package__:
    from . import check
else:
    import check


HERE = Path(__file__).resolve().parent
PAIRS = list(combinations(range(3), 2))


def pair_agreement(votes: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return within- and between-teacher rates by cell, pool and distinct seed pair."""
    diagonal = np.eye(3, dtype=bool)
    within, between = [], []
    for left, right in PAIRS:
        # Rows are the three teachers at the first seed, columns at the second.
        matches = votes[:, :, :, None, left] == votes[:, :, None, :, right]
        within.append(matches[:, :, diagonal].mean(2))
        between.append(matches[:, :, ~diagonal].mean(2))
    return np.stack(within, axis=2), np.stack(between, axis=2)


def estimates(phase: str) -> list[dict]:
    idx, t, _, s, ref = check.inputs(phase, archive=True)
    groups, families = pd.factorize(idx.get_level_values("family_id"), sort=True)
    n = len(families)
    weights = np.vstack([np.ones(n), check.bootstrap_weights(n, ref["n_boot"], ref["seed"])])
    valid = (np.isfinite(t) & (t != .5)).all(1) & (np.isfinite(s) & (s != .5)).all((1, 2, 3))
    teachers, students = t > .5, s > .5
    split = valid & (teachers != teachers[:, :1]).any(1)
    masks = {"all": valid, "split": split, "unanimous": valid & ~split}
    archived = pd.read_csv(HERE / "sensitivity.csv").set_index(["phase", "subset", "metric"])

    def mean(values, mask):
        return check.m.paired_mean(values, mask, groups, weights)

    def verify(metric, subset, mask, draws):
        stats = check.m.summarize(draws)
        row = archived.loc[phase, subset, metric]
        if (mask.sum(), np.unique(groups[mask]).size) != (row.cells, row.requests):
            raise ValueError(f"Different support for {phase} {subset} {metric}")
        for key, value in stats.items():
            np.testing.assert_allclose(value, row[key], atol=1e-8, rtol=0)
            if subset == "all" and key in ref[metric.lower()]:
                np.testing.assert_allclose(value, ref[metric.lower()][key], atol=1e-8, rtol=0)

    # Recover absolute specificity for each pool, including both level intervals.
    focal = students.mean(3)
    specificity = []
    for j in range(3):
        others = [k for k in range(3) if k != j]
        lone = valid & (teachers[:, j:j+1] != teachers[:, others]).all(1)
        advantage = focal[:, :, j] - focal[:, :, others].mean(2)
        signed = np.where(teachers[:, j:j+1], advantage, -advantage)
        specificity.append(mean(signed, lone))
    verify("Phi", "all", split, np.mean(specificity, axis=0))
    own = (students == teachers[:, None, :, None]).mean((2, 3))
    within, between = pair_agreement(students)
    rows = []
    for subset, mask in masks.items():
        verify("own", subset, mask, mean(own, mask))
        a, b = mean(within, mask), mean(between, mask)
        for metric, values, unit in [("within_teacher", a, "%"), ("between_teacher", b, "%"),
                                     ("within_minus_between", a - b, "pp")]:
            by_pair = {f"{i+1}-{j+1}": values[:, :, k] for k, (i, j) in enumerate(PAIRS)}
            for pair, draws in {"pooled": values.mean(2), **by_pair}.items():
                rows.append(dict(phase=phase, subset=subset, seed_pair=pair, metric=metric,
                                 scenarios=np.unique(groups[mask]).size, cells=int(mask.sum()),
                                 level_unit=unit, **check.m.summarize(draws)))
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Write a new CSV instead of comparing to teacher_gap.csv.")
    args = parser.parse_args()
    result = pd.DataFrame(estimates("p2") + estimates("p3"))
    # Compute from full-precision rates before CSV rounding. No within-teacher subtraction.
    pooled = result[(result.seed_pair == "pooled") & (result.metric == "between_teacher")]
    for phase, rows in pooled.groupby("phase"):
        data = rows.set_index("subset")
        net = -data.cells * data.change  # C - K disagreement, summed over cells in points
        np.testing.assert_allclose(net["unanimous"] + net["split"], net["all"], rtol=0, atol=1e-8)
        if net["all"] <= 0:
            raise ValueError(f"No net increase in between-teacher disagreement for {phase}")
        print(f"{phase} unanimous share of net increase in between-teacher disagreement: "
              f"{net['unanimous'] / net['all']:.6%} ({data.cells['unanimous'] / data.cells['all']:.2%} of cells)")
    if args.out:
        result.to_csv(args.out, mode="x", index=False, float_format="%.9f")
    else:
        pd.testing.assert_frame_equal(result, pd.read_csv(HERE / "teacher_gap.csv"), rtol=0, atol=1e-8)
        print(f"Verified {len(result)} cross-seed rows, own-teacher agreement and absolute specificity.")


if __name__ == "__main__":
    main()
