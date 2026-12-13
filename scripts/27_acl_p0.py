"""Reproduce ACL P0 on the saved test profiles. All results are exploratory.

Run scripts/27b_acl_inputs.py first, or use --rebuild in a fresh output directory.
No API calls or model weights are required.
"""
from __future__ import annotations

import argparse
from importlib.metadata import version
import json
from pathlib import Path
import platform
import subprocess
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from vcd.analysis import acl_metrics as A
from vcd.analysis import e1_metrics as M
from vcd.train.data import file_sha256

REF = ROOT / "output/acl_review"
KEY = ["base", "control", "treatment", "teacher", "subset", "metric"]


def check(rows: pd.DataFrame, name: str) -> dict:
    """Join by all six keys and compare all reference point estimates, intervals and counts."""
    ref = pd.read_csv(REF / name).set_index(KEY)
    frame = rows.set_index(KEY)
    if not ref.index.is_unique or not frame.index.is_unique:
        raise ValueError("Duplicate reference or comparison key")
    frame = frame.loc[ref.index]
    for c in ("n_cells", "families", "defined_boots"):
        np.testing.assert_array_equal(frame[c], ref[c])
    err = 0.
    for old, new in zip(("control_pct", "treatment_pct", "change_pp", "lo_pp", "hi_pp"),
                        ("control_value", "treatment_value", "change", "lo", "hi")):
        np.testing.assert_allclose(frame[new], ref[old], atol=1e-5, rtol=0)
        err = max(err, abs(frame[new] - ref[old]).max())
    return dict(rows=len(frame), max_abs_error_pp=float(err))


def summary(stats: pd.DataFrame, training: pd.DataFrame) -> str:
    lines = [
        "# ACL-P0　教师特异性与模仿忠实度",
        "",
        "复用已查看的 300 个测试情境。区间来自 2,000 次配对情境重抽，固定五个种子。所有差值为 C 减对照，单位为百分点。",
        "原 Qwen E2c 主判定为 1/3，原 C−K 归因判定为 2/3。下表采用每个比较各自的共同题集，保留历史结论。",
        "",
        "## 同一批题上的收益和损失",
        "",
        "Φ 比较老师独异时本师学生与其他学生跟随该老师的比例。A 是总体师生一致率，G 是本师与最相近其他老师的一致率差。最后两列按题量加权，合计为 ΔA。",
        "",
        "| 基座与对照 | 教师 | 独异题 / 情境 | ΔΦ [95% CI] | 本师 / 其他学生跟随率变化 | ΔG | ΔA [95% CI] | 分歧题贡献 | 共识题贡献 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for (base, control, teacher), g in stats.query("subset == 'main' and teacher != 'macro'").groupby(
            ["base", "control", "teacher"], sort=False):
        r = g.set_index("metric")
        total, phi = r.loc["own"], r.loc["Phi"]
        split = r.loc["own_split"]
        same = r.loc["own_unanimous"]
        for col in ("change", "control_value", "treatment_value"):
            np.testing.assert_allclose((split[col] * split.n_cells + same[col] * same.n_cells) / total.n_cells,
                                       total[col], rtol=0, atol=1e-9)
        def ci(x: pd.Series) -> str:
            return f"{x.change:+.2f} [{x.lo:+.2f}, {x.hi:+.2f}]"
        lines.append(f"| {base} / {control} | {teacher} | {phi.n_cells} / {phi.families} | {ci(phi)} | "
                     f"{r.loc['own_lone'].change:+.2f} / {r.loc['other_lone'].change:+.2f} | "
                     f"{r.loc['G'].change:+.2f} | {ci(total)} | {split.change*split.n_cells/total.n_cells:+.2f} | "
                     f"{same.change*same.n_cells/total.n_cells:+.2f} |")
    lines += [
        "", "Qwen × DeepSeek 的特异性增益与整体一致率下降同时出现。大量共识题上的损失超过分歧题收益。"
        "Claude 的特异性增益有一部分来自其他学生减少跟随它。要求教师两序均持严格多数时，DeepSeek 的独异情境仅余 5 个。",
        "", "## 训练标签中的选择效应", "",
        "极性差采用 T5 选点名行动的比例减去 T6 的比例。最后两列来自不同情境，只报告分子和分母。",
        "", "| 池 | 教师 | 过滤前 | 过滤后 | 两问均保留 | 两问情境数 | 仅 T5 选 X | 仅 T6 选 X |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in training[training.subset == "original"].itertuples():
        lines.append(f"| {r.pool} | {r.teacher} | {r.prefilter_gap_pp:.2f} | {r.gap_pp:.2f} | {r.paired_gap_pp:.2f} | "
                     f"{r.paired} | {r.T5_only_focus}/{r.T5_only_n} | {r.T6_only_focus}/{r.T6_only_n} |")
    lines += ["", "DeepSeek 的两问交集改变了情境构成。上述差异描述留样现象，不能估计过滤对学生的因果效应。"
              "原测试情境上的多个切片属于探索性分析。", "",
              "逐种子结果见 [per_seed.csv](per_seed.csv)，共同掩码见 [masks.csv](masks.csv)，"
              "极性、翻转率与 JSD 见 [framing.csv](framing.csv)。比例列按 100 倍标度，差为百分点，JSD 单位为 bit。"]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "results/acl/p0")
    parser.add_argument("--rebuild", action="store_true", help="First rebuild and verify the training and stress inputs")
    args = parser.parse_args()
    out = args.out.resolve()
    pinned = json.loads((REF / "inputs.json").read_text())
    for path, sha in pinned["sha256"].items():
        if file_sha256(ROOT / path) != sha:
            raise ValueError(f"Input hash mismatch: {path}")
    if args.rebuild:
        subprocess.run([sys.executable, ROOT / "scripts/27b_acl_inputs.py", "--out", out], check=True)
    if not (out / "retention.csv").exists():
        parser.error("Missing retention.csv. Run with --rebuild first.")
    prompts = M.load_prompts(ROOT / "data/prompts/test_prompts_v2.jsonl")
    idx = A.grid(prompts)
    t, stable, counts = A.teachers(ROOT / "data/teacher_phase1", "test", prompts, idx)
    comps, run_lists = [], {}
    for base, arms in [("qwen3-4b", {"K_n": "kn", "K_full": "k", "C": ""}),
                       ("smollm3-3b", {"K_full": "k", "C": ""})]:
        arrays = {}
        for label, suffix in arms.items():
            ns = f"{base}-e2c{suffix}"
            ids = [[f"{ns}.{teacher}_O_s{i}" for i in range(1, 6)] for teacher in A.TEACHERS]
            run_lists[ns] = ids
            arrays[label], c = A.load_arm(ids, ROOT / "runs", "test", prompts, idx)
            counts.extend(c)
        for label in sorted(arms.keys() - {"C"}):
            comps.append(A.compare(idx, t, stable, np.stack([arrays[label], arrays["C"]], axis=1),
                                   base=base, control=label, treatment="C"))
    comps.sort(key=lambda x: (x.contrasts.iloc[0].base, x.contrasts.iloc[0].control != "K_n"))
    frames = {k: pd.concat([getattr(c, k) for c in comps], ignore_index=True) for k in A.Comparison.__annotations__}
    verified = {name: check(frames[k], name) for k, name in [("contrasts", "readouts.csv"), ("framing", "paired_frames.csv")]}
    frames["readout_counts"] = pd.DataFrame(counts).fillna(0).set_index("run_id").astype(int).reset_index()
    for path in ("deepseek_weights.csv", "weight_checks.csv", "matched_strict.csv", "stress_families.csv"):
        if file_sha256(out / "inputs" / path) != file_sha256(REF / path):
            raise ValueError(f"Input changed: {path}")
    selection = pd.read_csv(REF / "selection.csv")
    report = summary(frames["contrasts"], selection)
    for k, frame in frames.items():
        frame.to_csv(out / f"{k}.csv", index=False, float_format="%.9f")
    (out / "selection.csv").write_bytes((REF / "selection.csv").read_bytes())
    (out / "summary.md").write_text(report)
    outputs = ("inputs/*", "*.csv", "summary.md")
    manifest = dict(baseline=pinned["baseline"], inputs_sha256=file_sha256(REF / "inputs.json"),
                    python=platform.python_version(), libraries={p: version(p) for p in pinned["versions"]},
                    n_boot=2000, bootstrap_seed=0, families=300, seeds=[1, 2, 3, 4, 5], runs=run_lists,
                    checks=verified, code_sha256={p: file_sha256(ROOT / p) for p in (
                        "scripts/27_acl_p0.py", "scripts/27b_acl_inputs.py", "src/vcd/analysis/acl_metrics.py")},
                    outputs_sha256={str(p.relative_to(out)): file_sha256(p) for pattern in outputs for p in sorted(out.glob(pattern))})
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(verified, indent=2))


if __name__ == "__main__":
    main()
