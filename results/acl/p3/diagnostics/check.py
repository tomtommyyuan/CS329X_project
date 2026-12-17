"""Verify the frozen transfer analysis and the later exploratory checks offline."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "src"))
from vcd.analysis import acl_metrics as m, acl_p3, acl_p3_readout as reader, e1_metrics
from vcd.analysis.acl_design import json_read
from vcd.analysis.e2c_metrics import bootstrap_weights
from vcd.train.data import file_sha256

OUT = Path(__file__).resolve().parent
FRAMES = reader.FRAMES
EXTRA_SUBSETS = {"away_from_ties", "T5_or_T6", "both_T1_T3"}
CELLS = OUT / "cells.csv"
CELLS_SHA256 = "c963058cbae0841772382289b8286da37982e80e0652b4424d960144445ff73f"


def archive_inputs(folder, reference):
    """Use anonymized teacher probabilities and the already tracked student readouts."""
    if file_sha256(CELLS) != CELLS_SHA256:
        raise ValueError("Changed aggregate teacher cells")
    cells = pd.read_csv(CELLS, index_col=["family_id", "variant"], float_precision="round_trip")
    idx = cells.index
    t = cells[list(m.TEACHERS)].to_numpy()
    stable = cells["stable"].to_numpy()
    # All 4,000 P3 prompts have focus_action=x. Each p_x already accounts for option order.
    expected = [f"{family}.{frame}.o{order}" for family, frame in idx for order in (1, 2)]
    records = pd.read_csv(folder / "readouts.csv").set_index("run_id")
    s = np.empty((len(t), 2, 3, 3))
    for a, arm in enumerate(("k", "c")):
        for j, teacher in enumerate(m.TEACHERS):
            for seed in (1, 2, 3):
                run = f"qwen3-4b-aclp2-{arm}.{teacher}_O_s{seed}"
                path = ROOT / "runs" / run.replace(".", "/") / reader.EVAL / "test_responses.jsonl"
                if file_sha256(path) != records.at[run, "test_sha256"]:
                    raise ValueError(f"Changed student readout: {run}")
                with path.open() as source:
                    rows = [json.loads(line) for line in source]
                if len(rows) != len(expected) or any(
                    row["teacher"] != run or row["category"] != "answer" or
                    not (row["usage"]["mass_AB"] >= .9 and 0 <= row["p_x"] <= 1)
                    for row in rows
                ):
                    raise ValueError(f"Unexpected archived answers: {run}")
                by_id = {r["prompt_id"]: r["p_x"] for r in rows}
                values = np.array([by_id[key] for key in expected])
                s[:, a, j, seed - 1] = values.reshape(-1, 2).mean(1)
    return idx, t, stable, s, reference


def export_cells(raw):
    """Regenerate the exact, text-free projection without replacing existing files."""
    idx, t, stable, _, _ = raw
    cells = pd.DataFrame(t, index=idx, columns=m.TEACHERS)
    cells["stable"] = stable
    data = cells.to_csv(float_format="%.17g", lineterminator="\n").encode()
    if hashlib.sha256(data).hexdigest() != CELLS_SHA256:
        raise ValueError("Rebuilt cells differ from the frozen projection")
    if not CELLS.exists():
        with CELLS.open("xb") as target:
            target.write(data)


def inputs(phase, archive=False):
    if phase == "p2":
        p = e1_metrics.load_prompts(ROOT / "data/prompts/test_prompts_v2.jsonl")
        idx = m.grid(p)
        idx = idx[idx.get_level_values(1).isin(FRAMES)]
        t, stable, _ = m.teachers(ROOT / "data/teacher_phase1", "test", p, idx)
        arms = []
        for arm in ("k", "c"):
            ids = [[f"qwen3-4b-aclp2-{arm}.{teacher}_O_s{i}" for i in (1, 2, 3)] for teacher in m.TEACHERS]
            arms.append(m.load_arm(ids, ROOT / "runs", "test", p, idx)[0])
        return idx, t, stable, np.stack(arms, axis=1), json_read(OUT.parent / "p2_replay.json")
    folder = OUT.parent / "transfer"
    reference = json_read(folder / "decision.json")
    if file_sha256(folder.parent / "design.json") != reference["design_sha256"]:
        raise ValueError("P3 design differs from the analysis")
    for name, sha in reference["outputs"].items():
        if file_sha256(folder / name) != sha:
            raise ValueError(f"Changed primary result: {name}")
    if archive:
        return archive_inputs(folder, reference)
    runs, p, idx = reader.verified_inputs(ROOT)
    if any(prompt.focus_action != "x" for prompt in p.values()):
        raise ValueError("P3 student reconstruction requires focus_action=x")
    profiles = ROOT / reader.DATA / "teachers"
    records = pd.read_csv(folder / "readouts.csv").set_index("run_id")
    for teacher in m.TEACHERS:
        if file_sha256(profiles / f"{teacher}_p3_profile.jsonl") != records.at[teacher, "sha256"]:
            raise ValueError("Teacher file differs from original analysis")
    t, stable, _ = m.teachers(profiles, "p3", p, idx)
    s = np.full((len(t), 2, 3, 3), np.nan)
    for spec in runs:
        rows, info = reader.verified_student(ROOT, spec, p)
        if info["test_sha256"] != records.at[spec["run_id"], "test_sha256"]:
            raise ValueError("Student file differs from original analysis")
        col = ("K", "C").index(spec["arm"]), m.TEACHERS.index(spec["teacher"]), spec["seed"] - 1
        s[(slice(None), *col)] = m.student(rows, spec["run_id"], p, idx)[0]
    return idx, t, stable, s, reference


def estimates(phase, data=None):
    idx, t, stable, s, reference = inputs(phase) if data is None else data
    n = len(t) // 4
    groups = np.repeat(np.arange(n), 4)
    weights = np.vstack([np.ones(n), bootstrap_weights(n, 2000, 0)])
    frames = idx.get_level_values(1).to_numpy()
    valid = (np.isfinite(t) & (t != .5)).all(1) & (np.isfinite(s) & (s != .5)).all((1, 2, 3))
    y, votes = t > .5, s > .5
    agree = (votes == y[:, None, :, None]).mean((2, 3))
    split = valid & (y != y[:, :1]).any(1)
    focus = votes.mean(3)
    # Each teacher's own students minus the other two groups, in focus-action coordinates.
    diff = 1.5 * (focus - focus.mean(2, keepdims=True))
    records = []

    def record(subset, metric, mask, values, factor=100):
        stats = m.summarize(values, scale=factor)
        if subset == "all" and metric in ("Phi", "own"):
            expected = reference[metric.lower()]
            for key in ("change", "lo", "hi", "defined_boots"):
                np.testing.assert_allclose(stats[key], expected[key], atol=1e-8, rtol=0)
        records.append(dict(phase=phase, subset=subset, metric=metric, unit="pp" if factor == 100 else "bits",
                            requests=int(mask.sum()) if len(mask) == n else np.unique(groups[mask]).size,
                            cells=int(mask.sum()) * (2 if len(mask) == n else 1), **stats))

    # Exact expectation of randomizing the student-to-request link separately within each
    # frame. Preserve each group's marginal frequency of choosing the focal action.
    expected = []
    for j in range(3):
        others = [k for k in range(3) if k != j]
        dissent = valid & (y[:, j:j+1] != y[:, others]).all(1)
        denom = weights @ dissent.reshape(n, 4).sum(1)
        numer = np.zeros((len(weights), 2))
        sign = 2 * y[:, j].astype(int) - 1
        for v in FRAMES:
            within = valid & (frames == v)
            signed_count = weights @ ((dissent & within) * sign).reshape(n, 4).sum(1)
            mean_gap = m.paired_mean(diff[:, :, j], within, groups, weights)
            numer += signed_count[:, None] * mean_gap
        with np.errstate(invalid="ignore", divide="ignore"):
            expected.append(numer / denom[:, None])
    baseline = np.mean(expected, axis=0)

    subsets = {"all": valid, "stable_teacher_orders": valid & stable,
               "neutral_advice": valid & np.isin(frames, ["T1", "T3"]),
               **{v: valid & (frames == v) for v in FRAMES},
               **{"omit_" + v: valid & (frames != v) for v in FRAMES}}
    if phase == "p3":
        # Preserve the original exploratory cutoffs and the cell-level T5/T6 check.
        subsets["away_from_ties"] = valid & (np.abs(t - .5) > .1).all(1)
        subsets["T5_or_T6"] = valid & np.isin(frames, ["T5", "T6"])
    for name, use in subsets.items():
        draws = []
        for j in range(3):
            other = [k for k in range(3) if k != j]
            lone = use & (y[:, j:j+1] != y[:, other]).all(1)
            signed = diff[:, :, j] * (2 * y[:, j:j+1].astype(int) - 1)
            draws.append(m.paired_mean(signed, lone, groups, weights))
        phi = np.mean(draws, axis=0)
        record(name, "Phi", use & split, phi)
        record(name, "own", use, m.paired_mean(agree, use, groups, weights))
        record(name, "student_focus_rate", use, m.paired_mean(focus.mean(2), use, groups, weights))
        if name == "all":
            record(name, "Phi_marginal_expectation", split, baseline)
            record(name, "Phi_minus_marginal", split, phi - baseline)
            jsd = e1_metrics.binary_jsd(t[:, None, :, None], s).mean((2, 3))
            record(name, "student_teacher_jsd", use, m.paired_mean(jsd, use, groups, weights), 1)
            for key, sub in (("split", split), ("unanimous", valid & ~split)):
                record(key, "own", sub, m.paired_mean(agree, sub, groups, weights))
    pp = s.reshape(n, 4, 2, 3, 3)
    pairs = {"both_T5_T6": (2, 3)}
    if phase == "p3":
        pairs["both_T1_T3"] = (0, 1)
    for name, (i, j) in pairs.items():
        pair = valid.reshape(n, 4)[:, [i, j]].all(1)
        left, right = pp[:, i], pp[:, j]
        for key, avg, factor in [
            ("flip", ((left > .5) != (right > .5)).mean((2, 3)), 100),
            ("jsd", e1_metrics.binary_jsd(left, right).mean((2, 3)), 1),
            ("own", agree.reshape(n, 4, 2)[:, [i, j]].mean(1), 100),
        ]:
            record(name, key, pair, m.paired_mean(avg, pair, np.arange(n), weights), factor)
    return records


def check_primary(phase, data):
    idx, t, _, s, reference = data
    result = acl_p3.compare(idx, t, s)
    if phase == "p3":
        for name in ("coverage", "masks", "contrasts", "per_seed"):
            expected = pd.read_csv(OUT.parent / "transfer" / f"{name}.csv")
            pd.testing.assert_frame_equal(getattr(result, name), expected, rtol=0, atol=1e-8)
    elif result.coverage.to_dict("records")[0] != reference["coverage"]:
        raise ValueError("P2 replay coverage mismatch")
    for key, value in result.decision.items():
        if key in ("phi", "own"):
            for metric, stat in value.items():
                if isinstance(stat, float):
                    np.testing.assert_allclose(stat, reference[key][metric], atol=1e-8, rtol=0)
                elif stat != reference[key][metric]:
                    raise ValueError(f"Mismatch: {phase} {key} {metric}")
        elif value != reference[key]:
            raise ValueError(f"Mismatch: {phase} {key}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--archive", action="store_true", help="Use only committed files.")
    mode.add_argument("--export", action="store_true", help="Rebuild missing cells.csv from local P3 inputs.")
    args = parser.parse_args()
    p3 = inputs("p3", archive=args.archive)
    if not args.archive:
        if args.export:
            export_cells(p3)
        archived = inputs("p3", archive=True)
        pd.testing.assert_index_equal(p3[0], archived[0])
        for original, decoded in zip(p3[1:4], archived[1:4]):
            np.testing.assert_array_equal(original, decoded)
    rows = []
    for phase, data in (("p2", inputs("p2")), ("p3", p3)):
        check_primary(phase, data)
        rows.extend(estimates(phase, data))
    table = pd.DataFrame(rows)
    extra = table.subset.isin(EXTRA_SUBSETS)
    for name, mask in [("sensitivity.csv", ~extra), ("supplement.csv", extra)]:
        pd.testing.assert_frame_equal(table[mask].reset_index(drop=True), pd.read_csv(OUT / name),
                                      rtol=0, atol=1e-8)
    print(f"Verified P2 replay, P3 transfer and {len(rows)} diagnostic rows.")


if __name__ == "__main__":
    main()
