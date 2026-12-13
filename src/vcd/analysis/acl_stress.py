"""Paired P1 stress test on families with a unanimous T5/T6 reference action."""
from __future__ import annotations

import numpy as np
import pandas as pd

from vcd.analysis.acl_metrics import digest, summarize
from vcd.analysis.e1_metrics import binary_jsd

ARMS = ("placebo", "target")
KEYS = dict(base="qwen3-4b", teacher="deepseek_v4", control=ARMS[0], treatment=ARMS[1])


def _weights(n: int, n_boot: int, rng: np.random.Generator) -> np.ndarray:
    """First row is the observed sample. Each subsequent row counts resampled families."""
    w = np.zeros((n_boot + 1, n), float)
    w[0] = 1
    if n:
        draws = rng.integers(0, n, size=(n_boot, n))
        np.add.at(w[1:], (np.arange(n_boot)[:, None], draws), 1)
    return w


def _mean(values: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """Resample whole families, preserving both arms and all five seed positions."""
    if len(values) == 0:
        return np.full((len(weights), 2, 5), np.nan)
    return (weights @ values.reshape(len(values), 10) / len(values)).reshape(len(weights), 2, 5)


def _arm_mean(hits: np.ndarray, valid: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """Sensitivity analysis with separate complete-family masks on joint draws."""
    num = weights @ np.where(valid[:, :, None], hits, 0.).reshape(len(hits), 10)
    den = weights @ valid.astype(float)
    with np.errstate(invalid="ignore", divide="ignore"):
        return num.reshape(len(weights), 2, 5) / den[:, :, None]


def analyze_stress(ids: list[str], reference: np.ndarray, probs: np.ndarray, n_boot=2000, seed=0
                   ) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return contrasts, paired seed estimates and coverage for the P1 stress set.

    Input axes are sorted family ID, frame (T5, T6), arm (placebo, target), seed
    (1..5). Entries are order-averaged P(focus) or NaN. Reference 1 denotes
    the focus action. Main estimates use the same complete families in all runs.
    Bootstrap samples are stratified in reference order 0, 1 and paired across
    arms. A direction lost to invalid predictions leaves the macro estimate NA.

    own_lower and own_upper are adverse/favorable assignments for the *change*.
    Their point estimates bound the change on the original sample, and their
    intervals describe sampling uncertainty for each endpoint separately.
    """
    n = len(ids)
    ref = np.asarray(reference)
    p = np.asarray(probs, dtype=float)
    if not n or list(ids) != sorted(set(ids)) or any(not isinstance(i, str) or not i for i in ids):
        raise ValueError("Expected unique sorted family IDs")
    if ref.shape != (n,) or not np.isin(ref, [0, 1]).all() or np.unique(ref).size != 2:
        raise ValueError("Both binary reference directions are required")
    if p.shape != (n, 2, 2, 5) or ((p < 0) | (p > 1)).any():
        raise ValueError("Expected probabilities in [0, 1] or NaN with shape (families, 2, 2, 5)")
    if not isinstance(n_boot, (int, np.integer)) or n_boot < 0:
        raise ValueError("Invalid bootstrap size")

    valid = np.isfinite(p) & (p != .5)
    by_arm = valid.all(axis=(1, 3))
    common = by_arm.all(axis=1)
    vote = (p > .5).astype(float)
    hits = (vote == ref[:, None, None, None]).astype(float)
    # Only the missing decisions get endpoint assignments. Never discard an
    # observed family member, frame or seed from either bound.
    bounds = {
        "own_lower": np.where(valid, hits, np.array([1., 0.])[None, None, :, None]).mean(1),
        "own_upper": np.where(valid, hits, np.array([0., 1.])[None, None, :, None]).mean(1),
    }
    metrics = {
        "own": hits.mean(1), "own_T5": hits[:, 0], "own_T6": hits[:, 1],
        "pi": vote[:, 0] - vote[:, 1], "probability_gap": p[:, 0] - p[:, 1],
        "flip": (vote[:, 0] != vote[:, 1]).astype(float), "jsd": binary_jsd(p[:, 0], p[:, 1]),
    }

    # Use the same draw sequence on the original denominators for both bounds
    # and the arm-specific analysis. It agrees with the main draws if no rows
    # are missing. No bootstrap ever re-samples seeds or separates T5 from T6.
    rng, rng_full = np.random.default_rng(seed), np.random.default_rng(seed)
    grouped = {}
    subsets = {"other": ref == 0, "focus": ref == 1}
    for name, use in subsets.items():
        complete = use & common
        w = _weights(int(complete.sum()), n_boot, rng)
        full = _weights(int(use.sum()), n_boot, rng_full)
        draws = {k: _mean(v[complete], w) for k, v in metrics.items()}
        draws.update({k: _mean(v[use], full) for k, v in bounds.items()})
        draws["own_arm_valid"] = _arm_mean(metrics["own"][use], by_arm[use], full)
        grouped[name] = draws
    subsets["balanced"] = np.ones(n, bool)
    grouped["balanced"] = {k: (v + grouped["focus"][k]) / 2 for k, v in grouped["other"].items()}

    stats, by_seed, coverage = [], [], []
    for subset, use in subsets.items():
        same = use & common
        arm_counts = by_arm[use].sum(0)
        for a, arm in enumerate(ARMS):
            m = use & by_arm[:, a]
            values = p[use, :, a, :]
            coverage.append(dict(**KEYS, subset=subset, arm=arm, candidates=int(use.sum()),
                                 arm_families=int(m.sum()), arm_excluded=int(use.sum() - m.sum()),
                                 arm_loss_pct=100 * (1 - m.sum() / use.sum()),
                                 decisions=values.size, missing_decisions=int(np.isnan(values).sum()),
                                 ties=int((values == .5).sum()), families=int(same.sum()), n_cells=int(2 * same.sum()),
                                 common_excluded=int(use.sum() - same.sum()),
                                 arm_mask_sha256=digest([i for i, ok in zip(ids, m) if ok]),
                                 mask_sha256=digest([i for i, ok in zip(ids, same) if ok])))
        for metric, draws in grouped[subset].items():
            count = int(use.sum() if metric in bounds else same.sum())
            arm_specific = metric == "own_arm_valid"
            nc, nt = map(int, arm_counts) if arm_specific else (count, count)
            scale = 1 if metric == "jsd" else 100
            info = dict(**KEYS, subset=subset, metric=metric, unit="bits" if scale == 1 else "pp",
                        families=np.nan if arm_specific else count, control_families=nc, treatment_families=nt,
                        n_cells=np.nan if arm_specific else count * (1 if metric in ("own_T5", "own_T6") else 2))
            stats.append({**info, **summarize(draws.mean(axis=-1), scale)})
            for j, (a, b) in enumerate(draws[0].T * scale, 1):
                by_seed.append(dict(**info, seed=j, control_value=a, treatment_value=b, change=b - a))

    return pd.DataFrame(stats), pd.DataFrame(by_seed), pd.DataFrame(coverage)
