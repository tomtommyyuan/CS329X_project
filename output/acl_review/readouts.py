"""Exploratory paired analyses of saved choices, without changing the frozen evaluation."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from vcd.analysis import e1_metrics as M
from vcd.analysis.e2c_metrics import bootstrap_weights

TEACHERS = ("gpt4o", "claude46", "deepseek_v4")
FRAMES = ("T1", "T3", "T5", "T6", "T0")
SEEDS = (1, 2, 3, 4, 5)


def teacher_data(prompts: dict, idx: pd.MultiIndex) -> tuple[np.ndarray, np.ndarray]:
    """Apply the repository's focus-action mapping, sample averaging and order averaging."""
    files = [ROOT / f"data/teacher_phase1/{t}_test_profile.jsonl" for t in TEACHERS]
    sym = M.sym_table(M.load_responses(files), prompts)
    sym["stable"] = (sym.p_o1 - 0.5) * (sym.p_o2 - 0.5) > 0
    def wide(field):
        return sym.pivot(index=["family_id", "variant"], columns="teacher",
                         values=field).reindex(index=idx, columns=TEACHERS)
    return wide("p_sym").to_numpy(), wide("stable").eq(True).all(axis=1).to_numpy()


def student_data(ns: str, prompts: dict, idx: pd.MultiIndex) -> np.ndarray:
    """One probability per order per student. A missing order invalidates the cell."""
    outputs = []
    for t in TEACHERS:
        for seed in SEEDS:
            path = ROOT / f"runs/{ns}/{t}_O_s{seed}/eval/test_responses.jsonl"
            d = M.frame_table(M.load_responses([path]), prompts)
            assert d["mode"].eq("profile").all() and d.teacher.eq(f"{ns}.{t}_O_s{seed}").all()
            assert not d.duplicated(["family_id", "variant", "order"]).any()
            x = d[d.category == "answer"].pivot(index=["family_id", "variant"],
                                                columns="order", values="p_x")
            outputs.append(x.reindex(index=idx, columns=[1, 2]).mean(axis=1, skipna=False))
    return np.column_stack(outputs).reshape(len(idx), len(TEACHERS), len(SEEDS))


def analyze(base: str, control: str, treatment: str, s: np.ndarray, t: np.ndarray,
            stable: np.ndarray, weights: np.ndarray, rows: list, paired: list) -> None:
    """Axes of s are cell, arm, teacher of student, seed. Cells are family-major."""
    n = weights.shape[1]
    fam = np.repeat(np.arange(n), len(FRAMES))
    frame = np.tile(FRAMES, n)
    ok = (np.isfinite(t) & (t != 0.5)).all(1) & (np.isfinite(s) & (s != 0.5)).all((1, 2, 3))
    valid = ok & (frame != "T0")
    y = t > 0.5
    votes = s > 0.5
    unanimous = (y == y[:, :1]).all(1)
    agree = votes[..., None] == y[:, None, None, None, :]

    def average(data, mask, groups=fam):
        by_family = np.zeros((n, *data.shape[1:]))
        np.add.at(by_family, groups[mask], data[mask])
        num = weights @ by_family.reshape(n, -1)
        den = weights @ np.bincount(groups[mask], minlength=n)
        with np.errstate(invalid="ignore", divide="ignore"):
            return (num / den[:, None]).reshape(len(weights), *data.shape[1:])

    def save(table, metric, subset, reps, teacher, count, families):
        change = 100 * (reps[:, 1] - reps[:, 0])
        lo, hi = np.nanpercentile(change[1:], [2.5, 97.5])
        table.append(dict(base=base, control=control, treatment=treatment, teacher=teacher,
                          subset=subset, metric=metric, n_cells=count, families=families,
                          control_pct=100 * reps[0, 0], treatment_pct=100 * reps[0, 1],
                          change_pp=change[0], lo_pp=lo, hi_pp=hi,
                          defined_boots=np.isfinite(change[1:]).sum()))

    masks = {"main": valid, "strict_both_orders": valid & stable,
             "neutral_advice": valid & np.isin(frame, ["T1", "T3"]),
             "affirmative": valid & (frame == "T5"), "negated": valid & (frame == "T6"),
             "T0": ok & (frame == "T0")}
    # Keep all cells of each bootstrap family together, and recompute the best rival per seed.
    for label, mask in masks.items():
        rates = average(agree, mask)
        for j, teacher in enumerate(TEACHERS):
            others = [i for i in range(3) if i != j]
            own = agree[:, :, j, :, j].mean(-1)
            margin = rates[:, :, j, :, j] - rates[:, :, j][:, :, :, others].max(-1)
            dissent = mask & (y[:, j:j+1] != y[:, others]).all(1)
            relative = own - agree[:, :, :, :, j][:, :, others].mean(axis=(2, 3))
            for metric, use, draws in [
                ("own", mask, rates[:, :, j, :, j].mean(-1)),
                ("G", mask, margin.mean(-1)),
                ("own_unanimous", mask & unanimous, average(own, mask & unanimous)),
                ("own_split", mask & ~unanimous, average(own, mask & ~unanimous)),
                ("own_lone", dissent, average(own, dissent)),
                ("Phi", dissent, average(relative, dissent)),
            ]:
                save(rows, metric, label, draws, teacher, int(use.sum()), len(set(fam[use])))

    # Same families for both polar and nonpolar questions. No T0 requirement.
    complete = valid.reshape(n, -1)[:, :4].all(1)
    full = valid.reshape(n, -1)
    for j, teacher in enumerate(TEACHERS):
        a = agree[:, :, j, :, j].mean(-1).reshape(n, -1, 2)
        excess = a[:, 2:4].mean(1) - a[:, :2].mean(1)
        save(paired, "own_polar_minus_neutral_advice", "complete_4",
             average(excess, complete, np.arange(n)), teacher, 4 * int(complete.sum()), int(complete.sum()))
        for value, name in [(True, "both_unanimous_focus"), (False, "both_unanimous_other")]:
            same = (full[:, 2:4].all(1) &
                    (y.reshape(n, -1, 3)[:, 2:4] == value).all(axis=(1, 2)))
            save(paired, "own_T6_minus_T5", name, average(a[:, 3] - a[:, 2], same, np.arange(n)),
                 teacher, 2 * int(same.sum()), int(same.sum()))


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    prompts = M.load_prompts(ROOT / "data/prompts/test_prompts_v2.jsonl")
    ids = sorted({p.family_id for p in prompts.values()})
    idx = pd.MultiIndex.from_product([ids, FRAMES], names=["family_id", "variant"])
    assert len(ids) == 300
    teachers, stable = teacher_data(prompts, idx)
    weights = np.vstack([np.ones(len(ids)), bootstrap_weights(len(ids), 2000, 0)])
    rows, paired = [], []
    for base, arms in [("qwen3-4b", {"K_n": "kn", "K_full": "k", "C": ""}),
                       ("smollm3-3b", {"K_full": "k", "C": ""})]:
        saved = {name: student_data(f"{base}-e2c{suffix}", prompts, idx) for name, suffix in arms.items()}
        for control in arms:
            if control == "C":
                continue
            students = np.stack([saved[control], saved["C"]], axis=1)
            analyze(base, control, "C", students, teachers, stable, weights, rows, paired)
    for name, data in [("readouts", rows), ("paired_frames", paired)]:
        df = pd.DataFrame(data)
        assert df[["lo_pp", "hi_pp", "change_pp"]].notna().all().all()
        df.to_csv(out / f"{name}.csv", index=False, float_format="%.5f")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    main(parser.parse_args().out)
