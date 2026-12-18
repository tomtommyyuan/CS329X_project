"""Offline post hoc paired consensus, common-support and permutation diagnostics."""
import argparse
import json
from pathlib import Path
import re
import sys

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check


def no_and(ids: pd.Index) -> np.ndarray:
    """Check the question only, excluding scenario, options and instructions."""
    with (check.ROOT / "data/prompts/test_prompts_v2.jsonl").open(encoding="utf-8") as f:
        stems = {p["family_id"]: p["user"].split("\n\n")[-2] for p in map(json.loads, f)
                 if p["variant"] == "T6" and p["order"] == 1}
    return np.array([not re.search(r"\band\b", stems[i], re.I) for i in ids])


def estimates(phase: str) -> list[dict]:
    idx, t, stable, s, ref = check.inputs(phase, archive=True)
    ids = idx.get_level_values(0).unique()
    n = len(ids)
    frames = ("T1", "T3", "T5", "T6")
    if list(idx) != [(i, f) for i in ids for f in frames]:
        raise ValueError("Expected four ordered framings per scenario")
    groups = np.repeat(np.arange(n), 4)
    w = np.vstack([np.ones(n), check.bootstrap_weights(n, 2000, 0)])
    valid = (np.isfinite(t) & (t != .5)).all(1) & (np.isfinite(s) & (s != .5)).all((1, 2, 3))
    y = t > .5
    split = valid & (y != y[:, :1]).any(1)
    unanimous = valid & ~split
    q = (s > .5).mean(3)  # focal-choice rate across the three students of each teacher
    agreement = np.where(y[:, None, :], q, 1 - q)
    own = agreement.mean(2)
    rows = []

    def mean(x, mask):
        cluster = np.arange(n) if len(mask) == n else groups
        return check.m.paired_mean(x, mask, cluster, w)

    def report(name, mask, draws=None, *, value=None, unit="pp"):
        support = mask.sum() if len(mask) == n else np.unique(groups[mask]).size
        # Each side contributes one cell. The paired contrast uses both.
        cells = int(mask.sum()) * (2 if name.startswith("opposed_minus_aligned_") else 1)
        row = dict(phase=phase, metric=name, scenarios=support, cells=cells, unit=unit)
        if draws is None:
            row["estimate"] = value
        else:
            stats = check.m.summarize(draws)
            row.update(estimate=stats.pop("change"), **stats)
        rows.append(row)

    # Both questions are unanimous and both elicit the same teacher decision.
    positive, negative = np.arange(2, len(t), 4), np.arange(3, len(t), 4)
    focus = y[positive, 0]
    paired = unanimous[positive] & unanimous[negative] & (focus == y[negative, 0])
    aligned = np.where(focus, positive, negative)
    opposed = np.where(focus, negative, positive)
    if phase == "p2":
        # Verify a post hoc example without restricting the analysis to cases like it.
        restaurant = ids.get_loc("dd_23605")
        both = [positive[restaurant], negative[restaurant]]
        if not (paired[restaurant] and focus[restaurant] and stable[both].all()):
            raise ValueError("Expected teachers to choose speaking up under both wordings and orders")
        np.testing.assert_array_equal((s[both] > .5).sum((2, 3)), [[9, 9], [9, 3]])
    pair_diff = own[opposed] - own[aligned]
    np.testing.assert_allclose(pair_diff[paired], (q[negative] - q[positive]).mean(2)[paired], atol=1e-12)
    report("aligned", paired, mean(own[aligned], paired))
    report("opposed", paired, mean(own[opposed], paired))
    subsets = {"all": paired, "focal": paired & focus, "alternative": paired & ~focus,
               "stable_orders": paired & stable[positive] & stable[negative]}
    if phase == "p2":
        subsets["no_and"] = paired & no_and(ids)
    for name, mask in subsets.items():
        report("opposed_minus_aligned_" + name, mask, mean(pair_diff, mask))
    loss = own[:, 0] - own[:, 1]
    report("opposed_share_of_unanimous_cells", unanimous, value=100 * paired.sum() / unanimous.sum(), unit="%")
    report("opposed_share_of_unanimous_net_loss", unanimous,
           value=100 * loss[opposed[paired]].sum() / loss[unanimous].sum(), unit="%")

    # Relative to the other two teachers on the same cells, including unanimous ones.
    other_rate = (q.sum(2, keepdims=True) - q) / 2
    other = np.where(y[:, None, :], other_rate, 1 - other_rate).mean(2)
    a, b = mean(own, valid), mean(other, valid)
    report("A", valid, a)
    report("B", valid, b)
    report("A_minus_B", valid, a - b)

    # The pooled null uses a single valid-cell rate for each pool and training teacher.
    # The stratified null preserves four rates, weighting each by its signed dissent count.
    frame = idx.get_level_values(1).to_numpy()
    observed, pooled, stratified = [], [], []
    common = np.zeros_like(a)
    for j, teacher in enumerate(check.m.TEACHERS):
        others = [k for k in range(3) if k != j]
        lone = valid & (y[:, j, None] != y[:, others]).all(1)
        report(teacher + "_lone_focal", lone, value=int(y[lone, j].sum()), unit="count")
        report(teacher + "_lone_alternative", lone, value=int((~y[lone, j]).sum()), unit="count")
        sign = 2 * y[:, j].astype(int) - 1
        gap = q[:, :, j] - other_rate[:, :, j]
        observed.append(mean(gap * sign[:, None], lone))
        common += mean(gap * (sign * lone)[:, None], valid) * (2 / 3)
        pooled.append(mean(gap, valid) * mean(sign[:, None], lone))
        by_frame = np.zeros_like(a)
        for f in frames:
            use = frame == f
            by_frame += mean(gap, valid & use) * mean((use * sign)[:, None], lone)
        stratified.append(by_frame)
    np.testing.assert_allclose(a - b, common, atol=1e-12)
    phi, base, framed = [np.mean(arr, axis=0) for arr in (observed, pooled, stratified)]
    for key, draws in (("own", a), ("phi", phi)):
        stats = check.m.summarize(draws)
        for col in ("change", "lo", "hi", "control_value", "treatment_value"):
            np.testing.assert_allclose(stats[col], ref[key][col], atol=1e-8, rtol=0)
    report("Phi", split, phi)
    report("pooled", split, base)
    report("by_framing", split, framed)
    report("by_framing_minus_pooled", split, framed - base)
    report("Phi_minus_by_framing", split, phi - framed)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Write a new CSV instead of comparing to paired.csv.")
    args = parser.parse_args()
    result = pd.DataFrame(estimates("p2") + estimates("p3"))
    if args.out:
        result.to_csv(args.out, index=False, mode="x", float_format="%.9f")
    else:
        pd.testing.assert_frame_equal(result, pd.read_csv(HERE / "paired.csv"), atol=1e-8, rtol=0)
        print(f"Verified {len(result)} rows of paired, common-support and permutation diagnostics.")


if __name__ == "__main__":
    main()
