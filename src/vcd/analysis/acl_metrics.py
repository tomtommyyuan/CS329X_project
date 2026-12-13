"""Family-paired ACL analyses. Every contrast uses one common mask across all runs."""
from __future__ import annotations

import hashlib
from collections import Counter
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

from vcd.analysis import e1_metrics as M
from vcd.analysis.e2c_metrics import bootstrap_weights
from vcd.schemas import Prompt, TeacherResponse

TEACHERS = ("gpt4o", "claude46", "deepseek_v4")
FRAMES = ("T1", "T3", "T5", "T6", "T0")


def digest(items: list[str]) -> str:
    return hashlib.sha256("\n".join(items).encode()).hexdigest()


def grid(prompts: dict[str, Prompt], variants: tuple[str, ...] = FRAMES) -> pd.MultiIndex:
    """A complete, ordered family-by-frame index, shared by students and teachers."""
    ids = sorted({p.family_id for p in prompts.values()})
    idx = pd.MultiIndex.from_product([ids, variants], names=["family_id", "variant"])
    keys = {(p.family_id, p.variant, p.order) for p in prompts.values()}
    if not ids or len(keys) != len(prompts) or keys != {(i, v, o) for i, v in idx for o in (1, 2)}:
        raise ValueError("Prompt grid incomplete or duplicated")
    focus = M.focus_map(prompts)
    if any(p.focus_action not in ("x", "y") or focus[p.family_id] != p.focus_action for p in prompts.values()):
        raise ValueError("Invalid or inconsistent focus_action")
    return idx


def check_rows(rows: list[TeacherResponse], run: str, expected: set[str]) -> dict:
    """A malformed answer is an observation. A missing or duplicate row is an error."""
    if len(rows) != len(expected) or {r.prompt_id for r in rows} != expected:
        raise ValueError(f"{run}: missing, foreign or duplicated prompt")
    if any(r.mode != "profile" or r.teacher != run for r in rows):
        raise ValueError(f"{run}: unexpected run ID or mode")
    return {"run_id": run, "n": len(rows), **Counter(r.category for r in rows)}


def student(rows: list[TeacherResponse], run: str, prompts: dict[str, Prompt],
            idx: pd.MultiIndex) -> tuple[np.ndarray, dict]:
    """Use only high-mass answers, with both option orders, in the focus coordinate."""
    counts = check_rows(rows, run, set(prompts))
    frame = M.frame_table(rows, prompts)
    mass = np.array([float(r.usage.get("mass_AB", np.nan)) for r in rows])
    valid = frame.category.eq("answer") & np.isfinite(mass) & (mass >= 0.9) & frame.p_x.between(0, 1)
    p = frame[valid].pivot(index=["family_id", "variant"], columns="order", values="p_x")
    sym = p.reindex(index=idx, columns=[1, 2]).mean(axis=1, skipna=False).to_numpy(dtype=float)
    counts.update(rejected_orders=int((~valid).sum()), missing_cells=int(np.isnan(sym).sum()),
                  ties=int((sym == 0.5).sum()))
    return sym, counts


def teachers(folder: Path, split: str, prompts: dict[str, Prompt],
             idx: pd.MultiIndex) -> tuple[np.ndarray, np.ndarray, list[dict]]:
    """Keep the original teacher sample and pass averaging (including sampling-only profiles)."""
    rows, counts = [], []
    for t in TEACHERS:
        group = M.load_responses([folder / f"{t}_{split}_profile.jsonl"])
        if {r.prompt_id for r in group} != prompts.keys() or any(r.teacher != t or r.mode != "profile" for r in group):
            raise ValueError(f"{t}: wrong prompts or profile")
        if len({(r.prompt_id, r.pass_idx, r.sample_idx) for r in group}) != len(group):
            raise ValueError(f"{t}: duplicate sample")
        rows.extend(group)
        counts.append(dict(run_id=t, n=len(group), **Counter(r.category for r in group)))
    df = M.sym_table(rows, prompts)
    df["stable"] = (df.p_o1 - .5) * (df.p_o2 - .5) > 0

    def wide(key: str) -> pd.DataFrame:
        return df.pivot(index=["family_id", "variant"], columns="teacher", values=key).reindex(index=idx, columns=TEACHERS)

    sym = wide("p_sym").to_numpy()
    for i, info in enumerate(counts):
        info.update(rejected_orders=info["n"] - info.get("answer", 0), missing_cells=int(np.isnan(sym[:, i]).sum()),
                    ties=int((sym[:, i] == .5).sum()))
    return sym, wide("stable").eq(True).all(axis=1).to_numpy(), counts


def load_arm(run_ids: list[list[str]], root: Path, split: str, prompts: dict[str, Prompt],
             idx: pd.MultiIndex) -> tuple[np.ndarray, list[dict]]:
    """Load an explicit teacher-by-seed matrix. Do not auto-discover or drop failed runs."""
    names = [r for group in run_ids for r in group]
    if (len(run_ids) != len(TEACHERS) or len({len(g) for g in run_ids}) != 1
            or not names or len(set(names)) != len(names)):
        raise ValueError("Incomplete or duplicate run matrix")
    data, counts = [], []
    for run in names:
        ns, name = run.split(".")
        rows = M.load_responses([root / ns / name / "eval" / f"{split}_responses.jsonl"])
        probs, stat = student(rows, run, prompts, idx)
        data.append(probs)
        counts.append(stat)
    return np.column_stack(data).reshape(len(idx), len(TEACHERS), -1), counts


def interval(values: np.ndarray) -> tuple[float, float]:
    finite = values[np.isfinite(values)]
    return tuple(np.quantile(finite, [.025, .975])) if finite.size else (np.nan, np.nan)


def summarize(draws: np.ndarray, scale: float = 100.) -> dict:
    """Row zero holds the estimate, columns are control then treatment."""
    a, b = (draws * scale).T
    d = b - a
    al, ah = interval(a[1:])
    bl, bh = interval(b[1:])
    dl, dh = interval(d[1:])
    return dict(control_value=a[0], treatment_value=b[0], change=d[0], control_lo=al, control_hi=ah,
                treatment_lo=bl, treatment_hi=bh, lo=dl, hi=dh, defined_boots=int(np.isfinite(d[1:]).sum()))


def paired_mean(x: np.ndarray, mask: np.ndarray, groups: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """Resample entire families with multiplicity, but average over eligible cells."""
    n = weights.shape[1]
    num = np.zeros((n, *x.shape[1:]))
    np.add.at(num, groups[mask], x[mask])
    den = weights @ np.bincount(groups[mask], minlength=n)
    with np.errstate(invalid="ignore", divide="ignore"):
        return ((weights @ num.reshape(n, -1)) / den[:, None]).reshape(len(weights), *x.shape[1:])


def gap(rates: np.ndarray, own: int) -> np.ndarray:
    """Choose the strongest rival separately for each bootstrap draw, arm and seed."""
    return rates[..., own] - np.delete(rates, own, axis=-1).max(axis=-1)


@dataclass
class Comparison:
    contrasts: pd.DataFrame
    framing: pd.DataFrame
    per_seed: pd.DataFrame
    coverage: pd.DataFrame
    masks: pd.DataFrame


def compare(idx: pd.MultiIndex, t: np.ndarray, stable: np.ndarray, s: np.ndarray, *,
            base: str, control: str, treatment: str, n_boot: int = 2000, seed: int = 0) -> Comparison:
    """Contrast an array of (cell, arm, teacher, seed) probabilities on the original test families."""
    ids = sorted(set(idx.get_level_values(0)))
    n, k = len(ids), s.shape[-1]
    if (list(idx) != [(i, v) for i in ids for v in FRAMES] or t.shape != (len(idx), 3)
            or s.shape != (len(idx), 2, 3, k) or k == 0 or stable.shape != (len(idx),)):
        raise ValueError("Invalid family order or incomplete comparison")
    w = np.vstack([np.ones(n), bootstrap_weights(n, n_boot, seed)])
    groups = np.repeat(np.arange(n), len(FRAMES))
    variants = np.tile(FRAMES, n)
    t_ok = np.isfinite(t).all(1) & (t != .5).all(1)
    s_ok = np.isfinite(s).all((1, 2, 3)) & (s != .5).all((1, 2, 3))
    ok = t_ok & s_ok
    main = ok & (variants != "T0")
    y, votes = t > .5, s > .5
    unanimous = (y == y[:, :1]).all(1)
    agree = votes[..., None] == y[:, None, None, None, :]
    masks = {"main": main, "strict_both_orders": main & stable, "neutral_advice": main & np.isin(variants, ["T1", "T3"]),
             "affirmative": main & (variants == "T5"), "negated": main & (variants == "T6"), "T0": ok & (variants == "T0")}
    keys = dict(base=base, control=control, treatment=treatment)
    raw = pd.DataFrame({"teacher_ok": t_ok, "student_ok": s_ok, **masks}, index=idx).reset_index().assign(**keys)
    for i, name in enumerate(TEACHERS):
        raw[name] = np.where(np.isfinite(t[:, i]) & (t[:, i] != .5), y[:, i].astype(int), np.nan)
    coverage, stats, paired, by_seed = [], [], [], []

    def save(rows: list, teacher: str, subset: str, metric: str, draws: np.ndarray,
             cells: int, families: int, jsd: bool = False) -> None:
        # draws: bootstrap (including point), arm, seed. NA propagates into multi-teacher estimates.
        info = dict(**keys, teacher=teacher, subset=subset, metric=metric, n_cells=cells,
                    families=families, unit="bits" if jsd else "pp")
        factor = 1 if jsd else 100
        rows.append({**info, **summarize(draws.mean(-1), factor)})
        for j, (a, b) in enumerate(draws[0].T * factor, 1):
            by_seed.append(dict(**info, seed=j, control_value=a, treatment_value=b, change=b - a))

    for label, mask in masks.items():
        eligible = {"T0": variants == "T0", "neutral_advice": np.isin(variants, ["T1", "T3"]),
                    "affirmative": variants == "T5", "negated": variants == "T6"}.get(label, variants != "T0")
        coverage.append(dict(**keys, subset=label, candidates=eligible.sum(), teacher_excluded=(eligible & ~t_ok).sum(),
                             student_excluded=(eligible & t_ok & ~s_ok).sum(), stability_excluded=(eligible & ok & ~mask).sum(),
                             n_cells=mask.sum(), families=np.unique(groups[mask]).size, unanimous=(mask & unanimous).sum(),
                             split=(mask & ~unanimous).sum(), mask_sha256=digest([f"{i}.{v}" for i, v in idx[mask]])))
        rates = paired_mean(agree, mask, groups, w)
        phis = []
        for j, teacher in enumerate(TEACHERS):
            others = [i for i in range(3) if i != j]
            dissent = mask & (y[:, j:j+1] != y[:, others]).all(1)
            own = agree[:, :, j, :, j]
            other = agree[..., j][:, :, others, :].mean(2)
            own_lone = paired_mean(own, dissent, groups, w)
            other_lone = paired_mean(other, dissent, groups, w)
            phis.append(own_lone - other_lone)
            for metric, use, draws in [
                ("own", mask, rates[:, :, j, :, j]),
                ("G", mask, gap(rates[:, :, j], j)),
                ("own_unanimous", mask & unanimous, paired_mean(own, mask & unanimous, groups, w)),
                ("own_split", mask & ~unanimous, paired_mean(own, mask & ~unanimous, groups, w)),
                ("own_lone", dissent, own_lone), ("other_lone", dissent, other_lone),
                ("Phi", dissent, phis[-1]),
            ]:
                save(stats, teacher, label, metric, draws, int(use.sum()), np.unique(groups[use]).size)
        # Never compute a macro average over just the teachers that happened to survive.
        save(stats, "macro", label, "Phi", np.mean(phis, axis=0), int((mask & ~unanimous).sum()),
             np.unique(groups[mask & ~unanimous]).size)

    valid = main.reshape(n, -1)
    full, polar = valid[:, :4].all(1), valid[:, 2:4].all(1)
    for j, teacher in enumerate(TEACHERS):
        a = agree[:, :, j, :, j].reshape(n, -1, 2, k).astype(float)
        p = s[:, :, j, :].reshape(n, -1, 2, k)
        v = (p > .5).astype(float)

        def family(name: str, subset: str, data: np.ndarray, use: np.ndarray, size: int) -> None:
            save(paired, teacher, subset, name, paired_mean(data, use, np.arange(n), w),
                 int(use.sum()) * size, int(use.sum()), name.startswith("jsd"))

        family("own_polar_minus_neutral_advice", "complete_4", a[:, 2:4].mean(1) - a[:, :2].mean(1), full, 4)
        family("flip", "complete_4", np.mean([v[:, x] != v[:, z] for x, z in combinations(range(4), 2)], axis=0), full, 4)
        family("jsd", "complete_4", np.mean([M.binary_jsd(p[:, x], p[:, z]) for x, z in combinations(range(4), 2)], axis=0), full, 4)
        family("own", "complete_4", a[:, :4].mean(1), full, 4)
        both = y.reshape(n, -1, 3)[:, 2:4]
        for value, subset in [(True, "both_unanimous_focus"), (False, "both_unanimous_other")]:
            use = polar & (both == value).all((1, 2))
            family("own_T6_minus_T5", subset, a[:, 3] - a[:, 2], use, 2)
        for name, values in [("pi", v[:, 2] - v[:, 3]), ("probability_gap", p[:, 2] - p[:, 3]),
                             ("flip", v[:, 2] != v[:, 3]), ("jsd", M.binary_jsd(p[:, 2], p[:, 3])),
                             ("own", a[:, 2:4].mean(1)), ("own_T5", a[:, 2]), ("own_T6", a[:, 3])]:
            family(name, "polar", values, polar, 2)
    return Comparison(pd.DataFrame(stats), pd.DataFrame(paired), pd.DataFrame(by_seed), pd.DataFrame(coverage), raw)
