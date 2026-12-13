"""CPU-only preflight, gate checks and locked readout analysis for the ACL follow-ups."""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess

import numpy as np
import pandas as pd

from vcd.analysis import acl_metrics as A
from vcd.analysis import e1_metrics as M
from vcd.analysis.acl_design import build_design, json_read, json_write, verify_design
from vcd.analysis.acl_gates import run_gates, validated_readout
from vcd.analysis.acl_stress import analyze_stress
from vcd.config import PROJECT_ROOT
from vcd.train.data import file_sha256


def csv_write(frame: pd.DataFrame, path: Path) -> None:
    frame.to_csv(path, index=False, float_format="%.9f")


def ordinary(root: Path, design: dict, split: str) -> tuple[A.Comparison, list[dict]]:
    """Use fixed C students for P1 cross-teacher terms, never P2 or the stress set."""
    prompt_file = f"data/prompts/{split}_prompts_v2.jsonl"
    prompts = M.load_prompts(root / prompt_file)
    idx = A.grid(prompts)
    if len(prompts) != {"test": 3000, "dev": 1500}[split]:
        raise ValueError(f"Unexpected {split} size")
    t, stable, counts = A.teachers(root / "data/teacher_phase1", split, prompts, idx)
    p1 = design["phase"] == "p1"
    arms = ("placebo", "target") if p1 else ("K", "C")
    probabilities = {}
    for spec in design["runs"] + design["fixed"]:
        run = spec["run_id"]
        folder = root / "runs" / run.replace(".", "/")
        if "arm" in spec:
            rows, meta = validated_readout(spec, folder, split, prompts, prompt_file)
        else:
            rows = M.load_responses([folder / "eval" / f"{split}_responses.jsonl"])
            meta = {}
        sym, status = A.student(rows, run, prompts, idx)
        counts.append(dict(**status, **meta))
        for arm in ([spec["arm"]] if "arm" in spec else arms):
            probabilities[arm, spec["teacher"], spec["seed"]] = sym
    k = 5 if p1 else 3
    s = np.stack([probabilities[arm, teacher, i] for arm in arms for teacher in A.TEACHERS
                  for i in range(1, k + 1)], axis=1).reshape(len(idx), 2, 3, k)
    result = A.compare(idx, t, stable, s, base="qwen3-4b", control=arms[0], treatment=arms[1])
    if p1:
        # Other teachers provide fixed comparators. They are never treatment arms.
        for key in ("contrasts", "framing", "per_seed"):
            setattr(result, key, getattr(result, key).query("teacher == 'deepseek_v4'").copy())
        phi = result.contrasts.query("metric == 'Phi'").change
        own = result.contrasts.query("metric == 'own_lone'").change
        np.testing.assert_allclose(phi, own, atol=1e-10, equal_nan=True)
    return result, counts


def stress(root: Path, design: dict) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, list[dict]]:
    prompt_file = "results/acl/p0/inputs/stress627.jsonl"
    prompts = M.load_prompts(root / prompt_file)
    idx = A.grid(prompts, ("T5", "T6"))
    ref = pd.read_csv(root / "results/acl/p0/inputs/stress_families.csv").sort_values("family_id")
    ids = ref.family_id.tolist()
    if len(ids) != 627 or list(idx[::2].get_level_values(0)) != ids or ref.unanimous_focus.sum() != 276:
        raise ValueError("Stress labels and prompts no longer align")
    matrix, counts = {}, []
    for spec in design["runs"]:
        run = spec["run_id"]
        directory = root / "runs" / run.replace(".", "/")
        rows, meta = validated_readout(spec, directory, "test", prompts, prompt_file, eval_dir="eval_stress627")
        sym, status = A.student(rows, run, prompts, idx)
        counts.append(dict(**status, **meta))
        matrix[spec["arm"], spec["seed"]] = sym
    probs = np.column_stack([matrix[a, i] for a in ("placebo", "target") for i in range(1, 6)])
    return (*analyze_stress(ids, ref.unanimous_focus.to_numpy(), probs.reshape(len(ids), 2, 2, 5)), counts)


def report(design: dict, main: pd.DataFrame, stress_table: pd.DataFrame | None) -> str:
    """Render the prespecified results even when the primary is negative or unsupported."""
    p1 = design["phase"] == "p1"
    lines = ["# ACL-" + design["phase"].upper() + "　结果", "",
             "差值为" + ("目标组减置换组" if p1 else "匹配 C 减匹配 K") +
             "，单位为百分点。95% 区间来自 2,000 次配对情境重抽，种子固定。", "",
             "| 题集 | 教师 | 指标 | 情境 | 对照 | 处理 | 差值 [95% CI] | 有效重抽 |",
             "|---|---|---|---:|---:|---:|---:|---:|"]
    selected = main.query("subset == 'main' and metric in ['own','G','Phi','own_lone','other_lone']")
    if p1:
        primary = stress_table.query("subset == 'balanced' and metric == 'own'").iloc[0]
        selected = pd.concat([stress_table.query("metric in ['own','own_T5','own_T6','pi','flip']"), selected])
    else:
        primary = selected.query("teacher == 'macro' and metric == 'Phi'").iloc[0]
    for r in selected.itertuples():
        lines.append(f"| {r.subset} | {r.teacher} | {r.metric} | {r.families:.0f} | {r.control_value:.2f} | "
                     f"{r.treatment_value:.2f} | {r.change:+.2f} [{r.lo:+.2f}, {r.hi:+.2f}] | {r.defined_boots} |")
    if not np.isfinite([primary.change, primary.lo, primary.hi]).all():
        verdict = "支持集不足，主效应或区间无法估计。"
    elif primary.lo > 0:
        verdict = "主效应区间全正，支持预设方向。"
    elif primary.hi < 0:
        verdict = "主效应区间全负，与预设方向相反。"
    else:
        verdict = "区间包含零，主效应方向尚不确定。"
    lines.extend(["", ("主指标为压力集两方向等权一致率。" if p1 else "主指标为三教师等权 ΔΦ。") + verdict,
                  "压力集使用教师共识答案筛选，不能估计总体准确率或证明 Φ 无损。" if p1 else
                  "池内换教师同时改变选择与理由。跨池仍有情境差异。双人盲审另见完成后的 audit_summary.md。",
                  "原 test 已用于探索。完整的翻转率、师生一致率与 JSD 见 framing.csv" +
                  (" 和 stress.csv。" if p1 else "。")])
    return "\n".join(lines).replace("nan", "NA") + "\n"


def analyze(root: Path, design: dict, out: Path) -> None:
    p1 = design["phase"] == "p1"
    comparison, counts = ordinary(root, design, "test")
    main = comparison.contrasts
    files = {"original_test" if p1 else "matched_test": main, "per_seed": comparison.per_seed.assign(dataset="test"),
             "coverage": comparison.coverage.assign(dataset="test"), "framing": comparison.framing,
             "masks": comparison.masks}
    extra = None
    if p1:
        extra, seeds, coverage, stress_counts = stress(root, design)
        files["stress"] = extra
        for name, df in [("per_seed", seeds), ("coverage", coverage)]:
            files[name] = pd.concat([files[name], df.assign(dataset="stress627")], ignore_index=True)
        files["stress_readouts"] = pd.DataFrame(stress_counts)
    files["test_readouts"] = pd.DataFrame(counts)
    text = report(design, main, extra)
    for name, frame in files.items():
        csv_write(frame, out / f"{name}.csv")
    (out / "summary.md").write_text(text)
    paths = [out / f"{name}.csv" for name in files] + [out / "summary.md", out / "gates_passed.json"]
    json_write(out / "manifest.json", {"phase": design["phase"], "verified": {f.name: file_sha256(f) for f in paths}})


def pilot(root: Path, out: Path, record: bool) -> int:
    """The sole fallback trigger is training reproduction on C Claude seed 1."""
    path = out / "design.json"
    design = verify_design(path, root, "p2")
    result, ok = run_gates(design, root, pilot=True)
    decision = {"design_sha256": file_sha256(path), "epochs": 5 if ok else 10, "pilot": result.iloc[0].to_dict()}
    dest = out / "pilot_decision.json"
    if dest.exists() or not record:
        if json_read(dest) != decision:
            raise ValueError("Pilot decision no longer matches its evidence")
    else:
        json_write(dest, decision)
    return decision["epochs"]


def execute(root: Path, phase: str, path: Path, stage: str) -> None:
    out = path.parent
    if stage == "prepare":
        epochs = 10 if path.name == "design_10ep.json" else 5
        design = build_design(root, phase, epochs)
        if path.exists() and json_read(path) != design:
            raise ValueError("Refusing to overwrite a different study design")
        json_write(path, design)
        return
    design = verify_design(path, root, phase)
    if stage == "verify":
        print(f"Verified {len(design['runs'])} planned runs, {len(design['sha256'])} files, {design['epochs']} epochs")
        return
    if stage == "pilot":
        if phase != "p2" or design["epochs"] != 5:
            raise ValueError("Use the primary P2 design for the pilot")
        print(f"Pilot selected {pilot(root, out, True)} epochs")
        return
    if phase == "p2" and pilot(root, out, False) != design["epochs"]:
        raise ValueError("Selected epoch count does not match the pilot")
    mark = out / "gates_passed.json"
    table = out / "train_gates.csv"
    if stage == "gates":
        if mark.exists():
            raise ValueError("Gates already recorded. Use --stage check to verify the record.")
        gates, passed = run_gates(design, root)
        csv_write(gates, table)
        if not passed:
            raise ValueError("Training gates failed. Stop before test.")
        dev, _ = ordinary(root, design, "dev")
        csv_write(dev.contrasts, out / "dev_contrasts.csv")
        csv_write(dev.coverage, out / "dev_coverage.csv")
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        json_write(mark, {"design_sha256": file_sha256(path), "gates_sha256": file_sha256(table),
                          "code_commit": commit, "dev_sha256": file_sha256(out / "dev_contrasts.csv")})
        return
    frozen = json_read(mark)
    if (frozen["design_sha256"] != file_sha256(path) or frozen["gates_sha256"] != file_sha256(table)
            or frozen["dev_sha256"] != file_sha256(out / "dev_contrasts.csv")):
        raise ValueError("Gate evidence changed")
    gates, passed = run_gates(design, root)
    if not passed or table.read_text() != gates.to_csv(index=False, float_format="%.9f"):
        raise ValueError("Training or dev records changed after gate checks")
    if stage == "analyze":
        analyze(root, design, out)
    else:
        print("All required gates and frozen inputs verified")


def main(phase: str) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--design", type=Path, default=PROJECT_ROOT / "results/acl" / phase / "design.json")
    parser.add_argument("--stage", choices=("prepare", "verify", "pilot", "gates", "check", "analyze"),
                        required=True, help="Prepare/verify inputs, evaluate the P2 pilot, run/check train/dev gates or analyze locked test outputs")
    args = parser.parse_args()
    try:
        execute(PROJECT_ROOT, phase, args.design.resolve(), args.stage)
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))
