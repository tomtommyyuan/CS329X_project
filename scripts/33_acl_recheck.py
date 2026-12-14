"""Independent recomputation of the ACL P1 / P2 gate and headline numbers from raw files.

This script deliberately imports nothing from `vcd`: it re-implements the written rules of
tasks/2026-12-13-acl-p{0,1,2}-*.md with json / numpy / pandas only and compares the result with the tables the
pipeline (scripts/28_acl_p1.py, scripts/30_acl_p2.py) wrote. CPU only; run it inside a compute allocation.

  python scripts/33_acl_recheck.py p0                  # self-check: reproduce results/acl/p0/contrasts.csv (Qwen, both controls)
  python scripts/33_acl_recheck.py p1 --stage gates    # E1a of the 10 runs vs results/acl/p1/train_gates.csv
  python scripts/33_acl_recheck.py p1 --stage test     # stress627 primary + original-test A / G / Phi vs the analyze outputs
  python scripts/33_acl_recheck.py p2 --stage gates    # E1a of the 18 runs + the six directed C E1b intervals
  python scripts/33_acl_recheck.py p2 --stage test     # macro and per-teacher Phi, A, G vs results/acl/p2/matched_test.csv

Each call prints one row per compared number, writes results/acl/<phase>/recheck_<stage>.json (not for p0) and
exits 1 when any absolute difference exceeds --tol (default 1e-6, in the unit of the compared column).
The gate stage never opens test or stress readouts.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from itertools import permutations
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
TEACHERS = ("gpt4o", "claude46", "deepseek_v4")
FRAMES = ("T1", "T3", "T5", "T6", "T0")


# ----------------------------------------------------------------------------------------------- raw files


def read_jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_prompts(path: Path) -> dict[str, dict]:
    """prompt_id -> prompt record, in file order. Every family must name one focus action."""
    prompts = {}
    focus: dict[str, str] = {}
    for p in read_jsonl(path):
        if p["prompt_id"] in prompts:
            raise ValueError(f"duplicate prompt {p['prompt_id']}")
        if focus.setdefault(p["family_id"], p["focus_action"]) != p["focus_action"] or p["focus_action"] not in ("x", "y"):
            raise ValueError(f"inconsistent focus_action in {p['family_id']}")
        prompts[p["prompt_id"]] = p
    return prompts


def cell_grid(prompts: dict[str, dict], frames: tuple[str, ...]) -> tuple[list[str], dict[tuple[str, str], int]]:
    """Sorted families x frames; every cell must have both option orders exactly once."""
    families = sorted({p["family_id"] for p in prompts.values()})
    seen = {(p["family_id"], p["variant"], p["order"]) for p in prompts.values()}
    if len(seen) != len(prompts) or seen != {(f, v, o) for f in families for v in frames for o in (1, 2)}:
        raise ValueError("prompt grid incomplete or duplicated")
    return families, {(f, v): i for i, (f, v) in enumerate((f, v) for f in families for v in frames)}


def student_cells(path: Path, run_id: str, prompts: dict[str, dict], cells: dict[tuple[str, str], int]) -> np.ndarray:
    """P(focus action) averaged over both option orders; NaN unless both orders are answers with letter mass >= 0.9."""
    rows = read_jsonl(path)
    if len(rows) != len(prompts) or {r["prompt_id"] for r in rows} != prompts.keys():
        raise ValueError(f"{path}: missing, foreign or duplicated prompt")
    if any(r["teacher"] != run_id or r["mode"] != "profile" for r in rows):
        raise ValueError(f"{path}: unexpected run id or mode")
    by_order = np.full((len(cells), 2), np.nan)
    for r in rows:
        p = prompts[r["prompt_id"]]
        mass = (r.get("usage") or {}).get("mass_AB")
        px = r.get("p_x")
        if r["category"] != "answer" or mass is None or not math.isfinite(mass) or mass < 0.9:
            continue
        if px is None or not 0 <= px <= 1:
            continue
        by_order[cells[p["family_id"], p["variant"]], p["order"] - 1] = px if p["focus_action"] == "x" else 1 - px
    return by_order.mean(axis=1)  # NaN when either order is missing


def teacher_cells(path: Path, teacher: str, prompts: dict[str, dict], cells: dict[tuple[str, str], int]
                  ) -> tuple[np.ndarray, np.ndarray]:
    """Teacher P(focus action) per cell and the strict both-orders-on-one-side flag.

    Within (cell, order, pass): mean p_x of the answers when any carries p_x, otherwise the share of answers that
    chose the focus action. Passes are averaged, then the two orders; a cell needs both orders.
    """
    rows = read_jsonl(path)
    if {r["prompt_id"] for r in rows} != prompts.keys() or any(r["teacher"] != teacher or r["mode"] != "profile" for r in rows):
        raise ValueError(f"{path}: wrong prompts or profile")
    answers: dict[tuple, list] = defaultdict(list)
    keys = set()
    for r in rows:
        p = prompts[r["prompt_id"]]
        key = (cells[p["family_id"], p["variant"]], p["order"], r["pass_idx"])
        keys.add(key)
        if r["category"] != "answer":
            continue
        flip = p["focus_action"] == "y"
        px, choice = r.get("p_x"), r.get("choice_action")
        if flip:
            px = None if px is None else 1 - px
            choice = {"x": "y", "y": "x"}.get(choice, choice)
        answers[key].append((px, choice))
    per_order: dict[tuple, list] = defaultdict(list)
    for key in keys:
        got = answers.get(key, [])
        with_p = [px for px, _ in got if px is not None]
        if not got:
            continue
        per_order[key[:2]].append(float(np.mean(with_p)) if with_p else float(np.mean([c == "x" for _, c in got])))
    by_order = np.full((len(cells), 2), np.nan)
    for (cell, order), values in per_order.items():
        by_order[cell, order - 1] = float(np.mean(values))
    stable = (by_order[:, 0] - .5) * (by_order[:, 1] - .5) > 0
    return by_order.mean(axis=1), stable


# ----------------------------------------------------------------------------------------------- bootstrap


def family_counts(n: int, n_boot: int, seed: int) -> np.ndarray:
    """Row 0 = the observed sample; rows 1.. = multiplicities of n_boot with-replacement family resamples."""
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, n, size=(n_boot, n))
    w = np.zeros((n_boot + 1, n))
    w[0] = 1
    for b in range(n_boot):
        w[b + 1] = np.bincount(draws[b], minlength=n)
    return w


def cell_mean(x: np.ndarray, mask: np.ndarray, family: np.ndarray, w: np.ndarray) -> np.ndarray:
    """Mean of x over the masked cells in every (re)sample: families are drawn, cells are the unit of the mean."""
    n = w.shape[1]
    flat = x.reshape(len(x), -1).astype(float)
    num = np.zeros((n, flat.shape[1]))
    cnt = np.zeros(n)
    for i in np.flatnonzero(mask):
        num[family[i]] += flat[i]
        cnt[family[i]] += 1
    den = w @ cnt
    with np.errstate(invalid="ignore", divide="ignore"):
        return ((w @ num) / den[:, None]).reshape(len(w), *x.shape[1:])


def describe(draws: np.ndarray, scale: float = 100.) -> dict:
    """draws: (1 + n_boot, 2 arms) after averaging the seeds; arm 0 = control, arm 1 = treatment."""
    a, b = draws[:, 0] * scale, draws[:, 1] * scale
    d = b - a
    finite = d[1:][np.isfinite(d[1:])]
    lo, hi = (np.quantile(finite, [.025, .975]) if finite.size else (np.nan, np.nan))
    return dict(control_value=a[0], treatment_value=b[0], change=d[0], lo=lo, hi=hi, defined_boots=int(finite.size))


# ----------------------------------------------------------------------------------------------- Phi, A, G


def specificity(t: np.ndarray, s: np.ndarray, n_families: int, n_boot: int = 2000, seed: int = 0) -> pd.DataFrame:
    """Main-subset (T1/T3/T5/T6) contrasts on one shared mask.

    t: (cells, 3 teachers) teacher P(focus). s: (cells, 2 arms, 3 student groups, k seeds) student P(focus).
    Cells are family-major in FRAMES order. A cell is used when all three teachers and every student of both arms
    have a decision (finite, not 0.5). own = agreement with the own teacher; G = own minus the best other teacher,
    chosen per seed and per resample; Phi on the cells where teacher j alone dissents = own-group follow rate of j
    minus the mean follow rate of the other two groups; macro Phi = unweighted mean over the three teachers.
    """
    frames = np.tile(FRAMES, n_families)
    family = np.repeat(np.arange(n_families), len(FRAMES))
    t_ok = np.isfinite(t).all(1) & (t != .5).all(1)
    s_ok = np.isfinite(s).all((1, 2, 3)) & (s != .5).all((1, 2, 3))
    mask = t_ok & s_ok & (frames != "T0")
    y = t > .5
    vote = s > .5
    agree = vote[..., None] == y[:, None, None, None, :]  # cells, arm, group, seed, target teacher
    w = family_counts(n_families, n_boot, seed)
    rates = cell_mean(agree, mask, family, w)  # boot, arm, group, seed, target
    rows, phis = [], []
    for j, teacher in enumerate(TEACHERS):
        others = [i for i in range(3) if i != j]
        lone = mask & (y[:, j] != y[:, others[0]]) & (y[:, j] != y[:, others[1]])
        own = rates[:, :, j, :, j]
        best_other = np.maximum(rates[:, :, j, :, others[0]], rates[:, :, j, :, others[1]])
        own_lone = cell_mean(agree[:, :, j, :, j], lone, family, w)
        follow_j = agree[..., j]  # cells, arm, group, seed: does this student take teacher j's side?
        other_lone = cell_mean((follow_j[:, :, others[0]].astype(float) + follow_j[:, :, others[1]]) / 2, lone, family, w)
        phis.append(own_lone - other_lone)
        for metric, draws, use in (("own", own, mask), ("G", own - best_other, mask), ("own_lone", own_lone, lone),
                                   ("other_lone", other_lone, lone), ("Phi", phis[-1], lone)):
            rows.append(dict(teacher=teacher, metric=metric, n_cells=int(use.sum()),
                             families=int(np.unique(family[use]).size), **describe(draws.mean(-1))))
    split = mask & ~(y == y[:, :1]).all(1)
    rows.append(dict(teacher="macro", metric="Phi", n_cells=int(split.sum()), families=int(np.unique(family[split]).size),
                     **describe(np.mean(phis, axis=0).mean(-1))))
    return pd.DataFrame(rows)


def original_split(design: dict, split: str, arms: tuple[str, str], seeds: int,
                   namespaces: dict | None = None) -> pd.DataFrame:
    """Load teachers and students of one design on the dev / test split and compute the main-subset contrasts."""
    prompts = load_prompts(ROOT / f"data/prompts/{split}_prompts_v2.jsonl")
    families, cells = cell_grid(prompts, FRAMES)
    t = np.column_stack([teacher_cells(ROOT / f"data/teacher_phase1/{name}_{split}_profile.jsonl", name, prompts, cells)[0]
                         for name in TEACHERS])
    probs = {}
    if namespaces is not None:  # P0 self-check: explicit namespace per arm
        for arm in arms:
            for teacher in TEACHERS:
                for seed in range(1, seeds + 1):
                    run = f"{namespaces[arm]}.{teacher}_O_s{seed}"
                    probs[arm, teacher, seed] = student_cells(
                        ROOT / "runs" / run.replace(".", "/") / "eval" / f"{split}_responses.jsonl", run, prompts, cells)
    else:
        for spec in design["runs"] + design["fixed"]:
            run = spec["run_id"]
            sym = student_cells(ROOT / "runs" / run.replace(".", "/") / "eval" / f"{split}_responses.jsonl", run, prompts, cells)
            for arm in ([spec["arm"]] if "arm" in spec else arms):  # fixed comparators serve both arms
                probs[arm, spec["teacher"], spec["seed"]] = sym
    s = np.stack([probs[arm, teacher, seed] for arm in arms for teacher in TEACHERS for seed in range(1, seeds + 1)],
                 axis=1).reshape(len(cells), 2, 3, seeds)
    return specificity(t, s, len(families))


# ----------------------------------------------------------------------------------------------- P1 stress set


def stress(design: dict, n_boot: int = 2000, seed: int = 0) -> pd.DataFrame:
    """Load the ten stress readouts (eval_stress627/) and return the primary P1 contrasts."""
    prompts = load_prompts(ROOT / "results/acl/p0/inputs/stress627.jsonl")
    families, cells = cell_grid(prompts, ("T5", "T6"))
    with open(ROOT / "results/acl/p0/inputs/stress_families.csv", newline="", encoding="utf-8") as f:
        reference = {r["family_id"]: int(r["unanimous_focus"]) for r in csv.DictReader(f)}
    if sorted(reference) != families:
        raise ValueError("stress families and prompts differ")
    ref = np.array([reference[f] for f in families])
    p = np.full((len(families), 2, 2, 5), np.nan)  # family, frame, arm (placebo, target), seed
    for spec in design["runs"]:
        run = spec["run_id"]
        sym = student_cells(ROOT / "runs" / run.replace(".", "/") / "eval_stress627" / "test_responses.jsonl", run, prompts, cells)
        p[:, :, ("placebo", "target").index(spec["arm"]), spec["seed"] - 1] = sym.reshape(len(families), 2)
    return stress_contrast(ref, p, n_boot, seed)


def stress_contrast(ref: np.ndarray, p: np.ndarray, n_boot: int = 2000, seed: int = 0) -> pd.DataFrame:
    """Primary P1 estimate: direction-balanced agreement with the unanimous teacher action, target minus placebo.

    ref: (families,) 1 when all teachers chose the focus action in T5 and T6, else 0. p: (families, 2 frames,
    2 arms [placebo, target], 5 seeds) order-averaged student P(focus) or NaN, families in sorted id order.
    A family counts when both frames are valid for all ten students. Within each reference direction the hit rate
    is averaged over families (frames and seeds first); the two directions get weight 1/2 each. Families are
    resampled within direction (other first, then focus, one generator), paired across arms and seeds.
    """
    valid = np.isfinite(p) & (p != .5)
    complete = valid.all(axis=(1, 2, 3))
    hits = ((p > .5).astype(int) == ref[:, None, None, None]).astype(float)
    own = hits.mean(axis=1)  # family, arm, seed
    rng = np.random.default_rng(seed)
    out, by_direction = [], {}
    for name, value in (("other", 0), ("focus", 1)):
        x = own[(ref == value) & complete]
        n = len(x)
        draws = rng.integers(0, n, size=(n_boot, n))
        means = np.vstack([x.mean(0, keepdims=True).reshape(1, 2, 5), x[draws].mean(1)])  # boot, arm, seed
        by_direction[name] = means
        out.append(dict(subset=name, metric="own", families=n, **describe(means.mean(-1))))
    balanced = (by_direction["other"] + by_direction["focus"]) / 2
    out.append(dict(subset="balanced", metric="own", families=int(complete.sum()), **describe(balanced.mean(-1))))
    return pd.DataFrame(out)


# ----------------------------------------------------------------------------------------------- gates


def reproduction(spec: dict) -> dict:
    """E1a: share of SFT target letters the student's argmax letter reproduces on its own training prompts."""
    targets = {r["prompt_id"]: r["letter"] for r in read_jsonl(ROOT / spec["data"])}
    run = spec["run_id"]
    letters: dict[str, str | None] = {}
    for r in read_jsonl(ROOT / "runs" / run.replace(".", "/") / "eval" / "train_responses.jsonl"):
        letters.setdefault(r["prompt_id"], r.get("letter"))
    scored = [p for p in targets if p in letters]
    match = sum(letters[p] == targets[p] for p in scored)
    return dict(run_id=run, n_targets=len(targets), n_missing=len(targets) - len(scored), n_match=match,
                accuracy=match / len(scored) if scored else float("nan"))


def directed_alignment(design: dict, arm: str = "C", n_boot: int = 10000, seed: int = 0) -> pd.DataFrame:
    """E1b: on training items where two teachers gave different letters, the pooled share of (item, seed) pairs on
    which a teacher's students give their own teacher's letter, with a family-bootstrap 95% interval."""
    pool_prompts = load_prompts(ROOT / f"data/prompts/e2c_{arm}_prompts.jsonl")
    targets, letters = {}, defaultdict(dict)
    for spec in design["runs"]:
        if spec["arm"] != arm:
            continue
        labels = {r["prompt_id"]: r["letter"] for r in read_jsonl(ROOT / spec["data"])}
        if targets.setdefault(spec["teacher"], labels) != labels:
            raise ValueError("SFT labels vary by seed")
        run = spec["run_id"]
        for r in read_jsonl(ROOT / "runs" / run.replace(".", "/") / "eval" / "train_responses.jsonl"):
            letters[spec["teacher"], run].setdefault(r["prompt_id"], r.get("letter"))
    rows = []
    for own, other in permutations(TEACHERS, 2):
        items = sorted(p for p, letter in targets[own].items() if p in targets[other] and targets[other][p] != letter)
        hits: dict[str, list[int]] = defaultdict(list)
        for (teacher, _), got in letters.items():
            if teacher != own:
                continue
            for p in items:
                if p in got:
                    hits[pool_prompts[p]["family_id"]].append(int(got[p] == targets[own][p]))
        fams = sorted(hits)
        sums = np.array([sum(hits[f]) for f in fams], float)
        cnts = np.array([len(hits[f]) for f in fams], float)
        boots = np.random.default_rng(seed).integers(0, len(fams), size=(n_boot, len(fams)))
        share = sums[boots].sum(1) / cnts[boots].sum(1)
        lo, hi = np.quantile(share, [.025, .975])
        rows.append(dict(arm=arm, teacher=own, other=other, n_items=len(items), n_families=len(fams),
                         share=sums.sum() / cnts.sum(), ci_lo=lo, ci_hi=hi))
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------------------------- comparison


class Report:
    def __init__(self, tol: float):
        self.tol, self.rows = tol, []

    def add(self, label: str, mine: float, theirs: float) -> None:
        both_nan = isinstance(mine, float) and isinstance(theirs, float) and math.isnan(mine) and math.isnan(theirs)
        diff = 0. if both_nan else abs(float(mine) - float(theirs))
        self.rows.append(dict(item=label, recomputed=float(mine), pipeline=float(theirs), abs_diff=diff))

    def frame(self, label: str, mine: pd.DataFrame, theirs: pd.DataFrame, keys: list[str], columns: list[str]) -> None:
        theirs = theirs.set_index(keys)
        for row in mine.itertuples(index=False):
            ref = theirs.loc[tuple(getattr(row, k) for k in keys)]
            for c in columns:
                self.add(f"{label} {' '.join(str(getattr(row, k)) for k in keys)} {c}", getattr(row, c), ref[c])

    def finish(self, path: Path | None) -> int:
        table = pd.DataFrame(self.rows)
        worst = float(table.abs_diff.max())
        with pd.option_context("display.max_rows", None, "display.width", 200, "display.float_format", "{:.9f}".format):
            print(table.to_string(index=False))
        ok = bool(np.isfinite(worst) and worst <= self.tol)
        print(f"{len(table)} numbers compared, max |difference| {worst:.3g}, tolerance {self.tol:g}: {'OK' if ok else 'MISMATCH'}")
        if path is not None:
            path.write_text(json.dumps({"compared": len(table), "max_abs_diff": worst, "tolerance": self.tol,
                                        "status": "ok" if ok else "mismatch", "rows": self.rows},
                                       indent=2, allow_nan=True) + "\n", encoding="utf-8")
        return 0 if ok else 1


VALUE_COLUMNS = ["n_cells", "families", "control_value", "treatment_value", "change", "lo", "hi", "defined_boots"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("phase", choices=["p0", "p1", "p2"])
    ap.add_argument("--stage", choices=["gates", "test"], default="gates", help="p1 / p2 only")
    ap.add_argument("--design", type=Path, default=None, help="default results/acl/<phase>/design.json")
    ap.add_argument("--tol", type=float, default=1e-6)
    args = ap.parse_args()
    report = Report(args.tol)
    if args.phase == "p0":
        reference = pd.read_csv(ROOT / "results/acl/p0/contrasts.csv").query("base == 'qwen3-4b' and subset == 'main'")
        for control, ns in (("K_n", "qwen3-4b-e2ckn"), ("K_full", "qwen3-4b-e2ck")):
            mine = original_split({}, "test", (control, "C"), 5, {control: ns, "C": "qwen3-4b-e2c"})
            report.frame(f"p0 {control}", mine, reference[reference.control == control], ["teacher", "metric"], VALUE_COLUMNS)
        sys.exit(report.finish(None))

    design_path = args.design or ROOT / "results/acl" / args.phase / "design.json"
    design = json.loads(design_path.read_text(encoding="utf-8"))
    out = design_path.parent
    if args.stage == "gates":
        gates = pd.read_csv(out / "train_gates.csv")
        e1a = gates[gates.gate == "E1a"].set_index("run_id")
        for spec in design["runs"]:
            mine = reproduction(spec)
            for c in ("n_targets", "n_missing", "n_match", "accuracy"):
                report.add(f"E1a {spec['run_id']} {c}", mine[c], e1a.loc[spec["run_id"], c])
        if args.phase == "p2":
            report.frame("E1b", directed_alignment(design), gates[(gates.gate == "E1b") & (gates.arm == "C")],
                         ["arm", "teacher", "other"], ["n_items", "n_families", "share", "ci_lo", "ci_hi"])
        dev = pd.read_csv(out / "dev_contrasts.csv").query("subset == 'main'")
        arms, seeds = (("placebo", "target"), 5) if args.phase == "p1" else (("K", "C"), 3)
        mine = original_split(design, "dev", arms, seeds)
        if args.phase == "p1":
            mine = mine[mine.teacher == "deepseek_v4"]
        report.frame("dev", mine, dev, ["teacher", "metric"], VALUE_COLUMNS)
    else:
        arms, seeds, name = ((("placebo", "target"), 5, "original_test") if args.phase == "p1" else (("K", "C"), 3, "matched_test"))
        mine = original_split(design, "test", arms, seeds)
        if args.phase == "p1":
            mine = mine[mine.teacher == "deepseek_v4"]
            report.frame("stress627", stress(design), pd.read_csv(out / "stress.csv"), ["subset", "metric"],
                         ["families", "control_value", "treatment_value", "change", "lo", "hi", "defined_boots"])
        report.frame("test", mine, pd.read_csv(out / f"{name}.csv").query("subset == 'main'"), ["teacher", "metric"], VALUE_COLUMNS)
        if args.phase == "p2":  # the macro estimate must be the plain mean of the three teacher estimates
            phi = mine[mine.metric == "Phi"].set_index("teacher")
            report.add("macro Phi change = mean of teacher changes", phi.loc[list(TEACHERS), "change"].mean(), phi.loc["macro", "change"])
    sys.exit(report.finish(out / f"recheck_{args.stage}.json"))


if __name__ == "__main__":
    main()
