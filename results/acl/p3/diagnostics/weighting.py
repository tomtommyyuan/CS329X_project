"""Post hoc evaluation weights for own-teacher agreement. No training or API access."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

if __package__:
    from . import check
else:
    import check


HERE = Path(__file__).resolve().parent
POINT = ["control_value", "treatment_value", "change"]
STATS = POINT + ["control_lo", "control_hi", "treatment_lo", "treatment_hi", "lo", "hi", "defined_boots"]


def compare_archive(phase: str, table: pd.DataFrame, reference: dict) -> None:
    """Check the unmodified overall and stratum results before reporting new contrasts."""
    def compare(observed, expected, keys=STATS):
        np.testing.assert_allclose([observed[k] for k in keys], [expected[k] for k in keys],
                                   atol=1e-8, rtol=0)

    row = table.set_index(["support", "group", "weighting"]).loc
    compare(row["main", "macro", "overall"], reference["own"],
            POINT + ["lo", "hi", "defined_boots", "n_cells", "families"])
    diagnostics = pd.read_csv(HERE / "sensitivity.csv")
    own = diagnostics[(diagnostics.phase == phase) & (diagnostics.metric == "own")].set_index("subset")
    for weighting, subset in [("overall", "all"), ("split", "split"), ("unanimous", "unanimous")]:
        current = row["main", "macro", weighting]
        compare(current, own.loc[subset])
        if (current.n_cells, current.families) != (own.loc[subset, "cells"], own.loc[subset, "requests"]):
            raise ValueError(f"Support differs for {phase} {weighting}")
    compare(row["stable", "macro", "overall"], own.loc["stable_teacher_orders"])

    directory = HERE.parent.parent / "p2" if phase == "p2" else HERE.parent / "transfer"
    results = pd.read_csv(directory / ("matched_test.csv" if phase == "p2" else "contrasts.csv"))
    by_teacher = results[results.subset == "main"].set_index(["teacher", "metric"])
    for teacher in check.m.TEACHERS:
        for weighting, metric in [("overall", "own"), ("split", "own_split"), ("unanimous", "own_unanimous")]:
            compare(row["main", teacher, weighting], by_teacher.loc[teacher, metric])
    seeds = pd.read_csv(directory / "per_seed.csv")
    grouped = seeds[(seeds.subset == "main") & (seeds.metric == "own") &
                    seeds.teacher.isin(check.m.TEACHERS)].groupby("seed")[POINT].mean()
    for seed in (1, 2, 3):
        compare(row["main", f"seed_{seed}", "overall"], grouped.loc[seed], POINT)


def crossover(phase: str, draws: dict[str, np.ndarray]) -> dict:
    """Compute the unconstrained zero of each paired agreement contrast."""
    def delta(subset: str) -> np.ndarray:
        rates = draws[subset].mean((2, 3))
        return rates[:, 1] - rates[:, 0]

    unanimous = delta("unanimous")
    slope = delta("split") - unanimous
    if not np.isfinite(slope).all() or np.isclose(slope, 0, rtol=0, atol=1e-14).any():
        raise ValueError(f"{phase}: no unique finite crossover in at least one estimate")
    roots = -unanimous / slope
    sample = roots[1:]  # Row zero is the original sample, not a bootstrap replicate.
    low, high = np.percentile(sample, [2.5, 97.5])
    return dict(phase=phase, support="main", group="macro",
                split_weight_pct=100 * roots[0], lo_pct=100 * low, hi_pct=100 * high,
                defined_boots=sample.size,
                no_interior_crossing_boots=int(((sample <= 0) | (sample >= 1)).sum()),
                below_zero_boots=int((sample < 0).sum()), above_one_boots=int((sample > 1).sum()),
                reversed_slope_boots=int((slope[1:] < 0).sum()))


def estimates(phase: str) -> tuple[pd.DataFrame, dict]:
    idx, t, stable, s, reference = check.inputs(phase, archive=True)
    groups, families = pd.factorize(idx.get_level_values("family_id"), sort=True)
    n = len(families)
    weights = np.vstack([np.ones(n), check.bootstrap_weights(n, reference["n_boot"], reference["seed"])])
    valid = (np.isfinite(t) & (t != .5)).all(1) & (np.isfinite(s) & (s != .5)).all((1, 2, 3))
    split = ((t > .5) != (t[:, :1] > .5)).any(1)
    # Axes: cell, K/C, teacher, training seed. Keep all students on the same cells.
    agree = (s > .5) == (t[:, None, :, None] > .5)
    records = []
    for support, keep in [("main", valid), ("stable", valid & stable)]:
        masks = {"overall": keep, "split": keep & split, "unanimous": keep & ~split}
        if support == "main":
            # Sensitivity check inspired by PersonalRewardBench. Only drop a cell
            # if all three teachers strictly prefer one action in BOTH orders.
            # This retains all split cells and any order-sensitive or tied consensus.
            masks["drop_two_order_consensus"] = keep & (split | ~stable)
        draws = {key: check.m.paired_mean(agree, mask, groups, weights) for key, mask in masks.items()}
        if support == "main":
            root = crossover(phase, draws)
        # Recompute both means inside each shared bootstrap draw before fixing the weights.
        draws["balanced"] = (draws["split"] + draws["unanimous"]) / 2
        for name, full in draws.items():
            mask = masks.get(name, keep)
            split_weight = .5 if name == "balanced" else split[mask].mean()
            values = {"macro": full.mean((2, 3))}
            if support == "main" and name != "drop_two_order_consensus":
                for j, teacher in enumerate(check.m.TEACHERS):
                    values[teacher] = full[:, :, j, :].mean(2)
                for j in range(3):
                    values[f"seed_{j+1}"] = full[:, :, :, j].mean(2)
            for group, rates in values.items():
                if not np.isfinite(rates).all():
                    raise ValueError(f"Missing a stratum in a paired draw for {phase} {support} {name}")
                records.append(dict(phase=phase, support=support, group=group, weighting=name,
                                    split_weight=split_weight, n_cells=int(mask.sum()),
                                    families=np.unique(groups[mask]).size, **check.m.summarize(rates)))
    table = pd.DataFrame(records)
    compare_archive(phase, table, reference)
    return table, root


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Write a new CSV and a sibling *_crossovers.csv.")
    args = parser.parse_args()
    tables, roots = zip(*(estimates(phase) for phase in ("p2", "p3")))
    table = pd.concat(tables, ignore_index=True)
    crossovers = pd.DataFrame(roots)
    if args.out:
        sidecar = args.out.with_name(args.out.stem + "_crossovers.csv")
        if args.out.exists() or sidecar.exists():
            raise FileExistsError("Supply new paths for both outputs.")
        table.to_csv(args.out, index=False, mode="x", float_format="%.9f")
        crossovers.to_csv(sidecar, index=False, mode="x", float_format="%.9f")
    else:
        pd.testing.assert_frame_equal(table, pd.read_csv(HERE / "weighting.csv"), rtol=0, atol=1e-8)
        pd.testing.assert_frame_equal(crossovers, pd.read_csv(HERE / "weighting_crossovers.csv"),
                                      rtol=0, atol=1e-8)
        print(f"Verified {len(table)} agreement rows and {len(crossovers)} crossovers.")
    macro = table[table.group == "macro"]
    print(macro[["phase", "support", "weighting", "split_weight", "n_cells", *POINT, "lo", "hi"]]
          .round(4).to_string(index=False))
    print(crossovers.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
