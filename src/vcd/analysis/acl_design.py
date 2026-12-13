"""Reconstruct the prospective run lists from verified SFT files and pipeline artifacts."""
from __future__ import annotations

import csv
import json
from pathlib import Path

from vcd.analysis.acl_gates import WEIGHT_FIELDS
from vcd.analysis.acl_metrics import TEACHERS
from vcd.train.data import file_sha256


def json_read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def json_write(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def build_design(root: Path, phase: str, epochs: int = 5) -> dict:
    """Pin one whole grid. The backup grid is conditional on the train-only Claude pilot."""
    if phase not in ("p1", "p2") or epochs not in ((5,) if phase == "p1" else (5, 10)):
        raise ValueError("Unexpected phase or epoch count")
    weighted = phase == "p1"
    config = "configs/train_e2c.yaml" if epochs == 5 else "configs/train_acl_p2_10ep.yaml"
    folder = root / "results/acl" / phase
    inputs = ["data/prompts/e2c_C_prompts.jsonl", config, "results/acl/p0/inputs/stress_families.csv",
              "scripts/11_train_student.py", "scripts/12_eval_student.py", "src/vcd/train/sft.py",
              "src/vcd/train/data.py", "src/vcd/train/weights.py", "src/vcd/student/readout.py",
              "src/vcd/analysis/acl_metrics.py", "src/vcd/analysis/acl_gates.py", "src/vcd/analysis/acl_design.py",
              "src/vcd/analysis/acl_followup.py", "src/vcd/analysis/e1_metrics.py", "src/vcd/analysis/e2c_metrics.py",
              "src/vcd/teacher/profile.py", "src/vcd/analysis/acl_stress.py"]
    for split in ("dev", "test"):
        inputs.append(f"data/prompts/{split}_prompts_v2.jsonl")
        inputs.extend(f"data/teacher_phase1/{t}_{split}_profile.jsonl" for t in TEACHERS)
    runs, fixed = [], []
    if weighted:
        inputs.extend(["scripts/28_acl_p1.py", "results/acl/p1/exposure.csv", "results/acl/p1/runs.txt",
                       "results/acl/p1/preflight.json", "results/acl/p0/inputs/deepseek_weights.csv",
                       "results/acl/p0/inputs/stress627.jsonl"])
        check = json_read(folder / "preflight.json")
        if any(check[k] != file_sha256(folder / f) for k, f in
               (("exposure_sha256", "exposure.csv"), ("runs_sha256", "runs.txt"))):
            raise ValueError("P1 exposure or data list changed")
        with (folder / "exposure.csv").open() as f:
            for row in csv.DictReader(f):
                runs.append(dict(run_id=row["run_id"], arm=row["weight_arm"], teacher="deepseek_v4", seed=int(row["seed"]),
                                 data=row["data_path"], data_sha256=row["data_sha256"], n_examples=int(row["n"]),
                                 weighted_target_tokens=float(row["weighted_target_tokens"]),
                                 **{k: check[k] for k in ("n_target_tokens", "n_total_tokens")},
                                 **{k: row[k] for k in WEIGHT_FIELDS}))
        for teacher in TEACHERS[:2]:
            for seed in range(1, 6):
                name = f"{teacher}_O_s{seed}"
                fixed.append(dict(teacher=teacher, seed=seed, run_id=f"qwen3-4b-e2c.{name}"))
                inputs.extend(f"runs/qwen3-4b-e2c/{name}/eval/{split}_responses.jsonl" for split in ("dev", "test"))
    else:
        inputs.extend(["scripts/30_acl_p2.py", "data/prompts/e2c_K_prompts.jsonl",
                       "results/acl/p0/inputs/matched_strict.csv", "results/acl/p2/audit_design.json",
                       "results/acl/p2/balance.csv"])
        for arm in ("C", "K"):
            paths = f"data/sft_acl_p2_{arm.lower()}/runs.txt"
            inputs.append(paths)
            for data in (root / paths).read_text().splitlines():
                meta_path = str(Path(data).with_suffix(".meta.json"))
                inputs.append(meta_path)
                meta = json_read(root / meta_path)
                ns = f"qwen3-4b-aclp2-{arm.lower()}" + ("-10ep" if epochs == 10 else "")
                runs.append(dict(run_id=f"{ns}.{Path(data).stem}", arm=arm, data=data, data_sha256=meta["sha256"],
                                 **{k: meta[k] for k in ("teacher", "seed", "n_examples", "n_target_tokens", "n_total_tokens")}))
    expected = 10 if weighted else 18
    if len(runs) != expected or len({r["run_id"] for r in runs}) != expected:
        raise ValueError("Incomplete or duplicate run set")
    for spec in runs:
        if file_sha256(root / spec["data"]) != spec["data_sha256"]:
            raise ValueError(f"Changed SFT file {spec['data']}")
    return {
        "phase": phase, "config": config, "epochs": epochs, "model": "Qwen/Qwen3-4B-Base",
        "status": "prospective; train and dev gates required before new test readouts",
        "primary": ("stress627: equal mean of two direction-specific agreements, target minus placebo"
                    if weighted else "test: equally weighted teacher Phi, matched C minus matched K"),
        "interval": "paired family percentile 95%, 2000 draws, seed 0, training seeds fixed",
        "support": ("both directions required; stratify by reference; both frames, both orders, all runs"
                    if weighted else "shared valid decisions; a missing teacher dissent set invalidates the macro draw"),
        "gate": "all train accuracies >= 0.95, no missing rows" + ("" if weighted else ", C E1b all six lower limits > 0.5"),
        "pilot": None if weighted else "Claude C s1 train only, 5 epochs. Use 10 for every run only if accuracy < 0.95.",
        "readout": {"backend": "transformers", "dtype": "float32", "batch_size": 64, "answer_mass_min": 0.9},
        "audit_ids_sha256": "711d2e14e61c44a4259051cfb7518e94ac3dc37102ab7c39aea97f6ea12a8e07",
        "runs": runs, "fixed": fixed, "sha256": {f: file_sha256(root / f) for f in sorted(inputs)}
    }


def verify_design(path: Path, root: Path, phase: str) -> dict:
    """Reject stale run lists, changed files and modified protocols before reading outcomes."""
    actual = json_read(path)
    expected = build_design(root, phase, actual["epochs"])
    if actual != expected:
        changes = [k for k in expected if actual.get(k) != expected[k]]
        files = [f for f, h in expected["sha256"].items() if actual.get("sha256", {}).get(f) != h]
        raise ValueError(f"Design mismatch in {changes} {files}. Review before changing the lock.")
    return actual
