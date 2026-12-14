"""P3 transfer estimates for four question frames, plus an offline replay on P2."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from vcd.analysis import acl_metrics as metrics
from vcd.analysis import e1_metrics
from vcd.analysis.acl_metrics import TEACHERS
from vcd.analysis.e2c_metrics import bootstrap_weights

FRAMES = ("T1", "T3", "T5", "T6")
MIN_DEFINED = 1900


@dataclass
class Comparison:
    contrasts: pd.DataFrame
    coverage: pd.DataFrame
    masks: pd.DataFrame
    per_seed: pd.DataFrame
    decision: dict


def _decision(contrasts: pd.DataFrame, n_boot: int, seed: int) -> dict:
    """Apply the planned two-interval rule. No conclusions from sparse bootstrap support."""
    macro = contrasts[contrasts.teacher == "macro"].set_index("metric")

    def endpoint(metric: str) -> dict:
        row = macro.loc[metric]
        info = {k: int(row[k]) for k in ("n_cells", "families", "defined_boots")}
        for k in ("control_value", "treatment_value", "change", "lo", "hi"):
            info[k] = float(row[k]) if np.isfinite(row[k]) else None
        if info["defined_boots"] < MIN_DEFINED or info["change"] is None:
            direction = "insufficient_support"
        elif info["lo"] > 0:
            direction = "positive"
        elif info["hi"] < 0:
            direction = "negative"
        else:
            direction = "inconclusive"
        return {**info, "direction": direction}

    phi, own = endpoint("Phi"), endpoint("own")
    joint = phi["direction"] == "positive" and own["direction"] == "negative"
    status = "supported" if joint else "inconclusive"
    if "insufficient_support" in (phi["direction"], own["direction"]):
        status = "insufficient_support"
    return dict(status=status, joint_supported=joint, control="K", treatment="C", unit="pp",
                n_boot=n_boot, seed=seed, min_defined=MIN_DEFINED, phi=phi, own=own)


def compare(idx: pd.MultiIndex, t: np.ndarray, s: np.ndarray, *,
            n_boot: int = 2000, seed: int = 0) -> Comparison:
    """Compare C against K on one common mask.

    Inputs are symmetrized focus-action probabilities. Use NaN for missing or
    invalid responses. Axis order is (cell, teacher) and (cell, arm K/C, teacher,
    seed 1/2/3), respectively. Each family occurs once per frame in FRAMES order.
    Intervals resample complete families and condition on the three training seeds.
    """
    t, s = np.asarray(t, dtype=float), np.asarray(s, dtype=float)
    if not isinstance(idx, pd.MultiIndex) or idx.nlevels != 2 or not len(idx):
        raise ValueError("Expected a nonempty two-level family and frame index")
    ids = sorted(set(idx.get_level_values(0)))
    if (list(idx) != [(i, v) for i in ids for v in FRAMES] or t.shape != (len(idx), 3)
            or s.shape != (len(idx), 2, 3, 3)):
        raise ValueError("Expected four ordered frames, three teachers and 18 students")
    if n_boot < 0 or any(np.any((x < 0) | (x > 1)) for x in (t, s)):
        raise ValueError("Expected nonnegative n_boot and probabilities in [0,1] or NaN")

    n = len(ids)
    groups = np.repeat(np.arange(n), len(FRAMES))
    # Draw from every request, including those lacking a valid cell. Share each
    # draw across both arms, teachers, fixed model seeds and both endpoints.
    w = np.vstack([np.ones(n), bootstrap_weights(n, n_boot, seed)])
    t_ok = (np.isfinite(t) & (t != .5)).all(1)
    s_ok = (np.isfinite(s) & (s != .5)).all((1, 2, 3))
    main = t_ok & s_ok
    y, votes = t > .5, s > .5
    unanimous = main & (y == y[:, :1]).all(1)
    split = main & ~unanimous
    keys = dict(base="qwen3-4b", control="K", treatment="C", subset="main")
    masks = pd.DataFrame(dict(teacher_ok=t_ok, student_ok=s_ok, main=main, unanimous=unanimous, split=split),
                         index=idx.set_names(["family_id", "variant"])).reset_index()
    coverage = dict(**keys, candidates=len(idx), candidate_families=n, teacher_excluded=int((~t_ok).sum()),
                    student_excluded=int((t_ok & ~s_ok).sum()), n_cells=int(main.sum()),
                    families=int(np.unique(groups[main]).size), unanimous=int(unanimous.sum()),
                    split=int(split.sum()), split_families=int(np.unique(groups[split]).size),
                    mask_sha256=metrics.digest([f"{i}.{v}" for i, v in idx[main]]))

    rows, by_seed = [], []

    def save(teacher: str, metric: str, use: np.ndarray, draws: np.ndarray) -> None:
        # draws: (point plus resamples, K/C, paired seed). No replacement
        # of an absent teacher with a smaller denominator in macro statistics.
        info = dict(**keys, teacher=teacher, metric=metric, unit="pp", n_cells=int(use.sum()),
                    families=int(np.unique(groups[use]).size))
        stats = metrics.summarize(draws.mean(axis=-1))
        rows.append({**info, **stats, "sufficient_support": stats["defined_boots"] >= MIN_DEFINED})
        for j, (a, b) in enumerate(draws[0].T * 100, 1):
            by_seed.append(dict(**info, seed=j, control_value=a, treatment_value=b, change=b - a))

    per_teacher = []
    for j, teacher in enumerate(TEACHERS):
        others = [i for i in range(3) if i != j]
        lone = main & (y[:, j:j+1] != y[:, others]).all(1)
        masks[f"{teacher}_lone"] = lone
        coverage[f"{teacher}_lone_cells"] = int(lone.sum())
        coverage[f"{teacher}_lone_families"] = int(np.unique(groups[lone]).size)
        follows = votes == y[:, None, j, None, None]
        own = follows[:, :, j, :]
        own_lone = metrics.paired_mean(own, lone, groups, w)
        other_lone = metrics.paired_mean(follows[:, :, others, :].mean(2), lone, groups, w)
        estimates = {
            "Phi": (lone, own_lone - other_lone),
            "own": (main, metrics.paired_mean(own, main, groups, w)),
            "own_lone": (lone, own_lone), "other_lone": (lone, other_lone),
            "own_split": (split, metrics.paired_mean(own, split, groups, w)),
            "own_unanimous": (unanimous, metrics.paired_mean(own, unanimous, groups, w)),
        }
        per_teacher.append(estimates)
        for metric, (use, draws) in estimates.items():
            save(teacher, metric, use, draws)

    # The union gives the support size. Each teacher has weight one third,
    # regardless of how often it dissents. NaN propagates on unsupported draws.
    for metric in per_teacher[0]:
        support, draws = zip(*(estimates[metric] for estimates in per_teacher))
        save("macro", metric, np.logical_or.reduce(support), np.mean(draws, axis=0))
    contrasts = pd.DataFrame(rows)
    return Comparison(contrasts, pd.DataFrame([coverage]), masks, pd.DataFrame(by_seed),
                      _decision(contrasts, n_boot, seed))


def replay_p2(root: Path) -> Comparison:
    """Recompute P2 from the saved test profiles and all 18 original runs, using only the four P3 frames."""
    root = Path(root)
    prompts = e1_metrics.load_prompts(root / "data/prompts/test_prompts_v2.jsonl")
    full_idx = metrics.grid(prompts)
    idx = full_idx[full_idx.get_level_values("variant").isin(FRAMES)]
    # Keep all source prompt IDs for file integrity checks. Both profile loaders
    # reindex to the four-frame grid before returning the symmetrized probabilities.
    t, _, _ = metrics.teachers(root / "data/teacher_phase1", "test", prompts, idx)
    arms = []
    for arm in ("k", "c"):
        runs = [[f"qwen3-4b-aclp2-{arm}.{teacher}_O_s{j}" for j in (1, 2, 3)] for teacher in TEACHERS]
        probs, _ = metrics.load_arm(runs, root / "runs", "test", prompts, idx)
        arms.append(probs)
    result = compare(idx, t, np.stack(arms, axis=1))
    reference = root / "results/acl/p2"
    old = pd.read_csv(reference / "matched_test.csv")
    fields = ["n_cells", "families", "control_value", "treatment_value", "change", "lo", "hi", "defined_boots"]
    expected = old[old.subset == "main"].set_index(["teacher", "metric"])
    actual = result.contrasts.set_index(["teacher", "metric"])
    keys = [(teacher, metric) for teacher in TEACHERS for metric in ("Phi", "own")] + [("macro", "Phi")]
    np.testing.assert_allclose(actual.loc[keys, fields], expected.loc[keys, fields], atol=1e-7, rtol=0)
    mask = pd.read_csv(reference / "coverage.csv").query("subset == 'main'").mask_sha256.item()
    if result.coverage.mask_sha256.item() != mask:
        raise ValueError("Historical P2 common mask differs")
    # P2 did not publish a macro A row. Check the equally weighted mean plus
    # the paired interval obtained independently from the archived cell data.
    np.testing.assert_allclose(actual.loc[("macro", "own"), ["change", "lo", "hi"]].to_numpy(dtype=float),
                               [-3.1533, -5.1814, -1.1298], atol=5e-5, rtol=0)
    return result
