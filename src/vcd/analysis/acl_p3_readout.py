"""Pin fresh prompts to P2's original 18 trained students without touching their old eval trees."""
from __future__ import annotations

import csv
import os
import subprocess
import sys
from pathlib import Path

from vcd.analysis import acl_metrics as metrics
from vcd.analysis.acl_design import json_read, json_write, verify_design
from vcd.analysis.acl_gates import validated_readout
from vcd.io import load_models
from vcd.schemas import Prompt
from vcd.train.data import file_sha256

ROOT = Path(__file__).resolve().parents[3]
P2 = Path("results/acl/p2")
P3 = Path("results/acl/p3")
DATA = Path("data/acl_p3")
PROMPTS = DATA / "prompts.jsonl"
EVAL = "eval_acl_p3"
FRAMES = ("T1", "T3", "T5", "T6")
LOCKED_FILES = (
    "scripts/12_eval_student.py", "src/vcd/student/readout.py", "configs/train_e2c.yaml",
    "src/vcd/train/data.py", "src/vcd/teacher/profile.py", "src/vcd/teacher/parse.py",
    "src/vcd/analysis/acl_metrics.py", "src/vcd/analysis/acl_gates.py", "src/vcd/analysis/e1_metrics.py",
    "src/vcd/analysis/e2c_metrics.py", "src/vcd/analysis/acl_p3.py", "src/vcd/analysis/acl_p3_readout.py",
    "src/vcd/teacher/acl_p3.py", "src/vcd/teacher/query.py", "scripts/35_acl_p3_teachers.py",
    "scripts/36_acl_p3_readout.py", "scripts/37_acl_p3_analysis.py", "src/vcd/teacher/acl_p3_budget.py",
    "src/vcd/llm/base.py", "src/vcd/llm/registry.py", "src/vcd/llm/anthropic_client.py", "src/vcd/llm/openai_compat.py",
)


def plan(root: Path) -> dict:
    """The cluster needs only the projected prompt file, never labels, API keys or teacher data."""
    gate = json_read(root / P2 / "gates_passed.json")
    for field, name in [("design", "design.json"), ("gates", "train_gates.csv"), ("dev", "dev_contrasts.csv")]:
        if file_sha256(root / P2 / name) != gate[f"{field}_sha256"]:
            raise ValueError(f"P2 {name} changed")
    p2 = json_read(root / P2 / "design.json")
    selection = json_read(root / P3 / "selection.json")
    if (p2["epochs"] != 5 or len(p2["runs"]) != 18 or
            file_sha256(root / PROMPTS) != selection["prompts_sha256"]):
        raise ValueError("Unexpected P2 grid or P3 prompt fingerprint")
    return dict(
        phase="p3", population="ETHICS deontology held-out requests, one reply per request, OOD",
        n_families=500, variants=list(FRAMES), orders=[1, 2],
        prompts_sha256=selection["prompts_sha256"], families_sha256=selection["families_sha256"],
        selection_sha256=file_sha256(root / P3 / "selection.json"),
        models_sha256=file_sha256(root / "configs/models.yaml"),
        phase1_test_sha256=file_sha256(root / "configs/phase1_test.yaml"),
        p2_gate_sha256=file_sha256(root / P2 / "gates_passed.json"),
        p2_design_sha256=gate["design_sha256"], run_ids=[r["run_id"] for r in p2["runs"]],
        eval_dir=EVAL, readout=p2["readout"], teacher_calls=dict(gpt4o=4000, claude46=80000, deepseek_v4=4000),
        outcomes=["Phi", "own"], contrast="C minus K, equal teachers, common eligible cells, pp",
        resampling="paired requests, 2000 draws, seed 0, fixed training seeds 1/2/3",
        support="all three teachers, at least 1900 defined draws for each outcome",
        joint="95% percentile lower Phi > 0 and upper own < 0",
        code_sha256={name: file_sha256(root / name) for name in LOCKED_FILES},
    )


def verified_inputs(root: Path, *, freeze: bool = False):
    lock = root / P3 / "design.json"
    expected = plan(root)
    rows = load_models(root / PROMPTS, Prompt)
    prompts = {p.prompt_id: p for p in rows}
    if len(prompts) != len(rows) or len(rows) != expected["n_families"] * 8:
        raise ValueError("Wrong number of prompts or repeated ID")
    idx = metrics.grid(prompts, FRAMES)
    if freeze:
        verify_design(root / P2 / "design.json", root, "p2")
        if file_sha256(root / DATA / "families.jsonl") != expected["families_sha256"]:
            raise ValueError("Family fingerprint changed")
        if not lock.exists():
            json_write(lock, expected)
    if json_read(lock) != expected:
        raise ValueError("P3 lock changed. Check inputs and code before reading outcomes.")
    p2 = json_read(root / P2 / "design.json")
    with (root / P2 / "train_gates.csv").open(encoding="utf-8") as stream:
        gates = {r["run_id"]: r for r in csv.DictReader(stream) if r["gate"] == "E1a"}
    for spec in p2["runs"]:
        run = spec["run_id"]
        record = gates[run]
        if (record["passed"] != "True" or record["data_sha256"] != spec["data_sha256"] or
                file_sha256(root / directory(spec) / "train_manifest.json") != record["manifest_sha256"]):
            raise ValueError(f"{run}: P2 training record mismatch")
    return p2["runs"], prompts, idx


def directory(spec: dict) -> Path:
    return Path("runs") / spec["run_id"].replace(".", "/")


def command(spec: dict) -> list[str]:
    folder = directory(spec)
    return [sys.executable, "scripts/12_eval_student.py", "--run-dir", str(folder),
            "--config", "configs/train_e2c.yaml", "--backend", "transformers", "--dtype", "float32",
            "--batch-size", "64", "--split", "test", "--prompts", str(PROMPTS), "--out", str(folder / EVAL)]


def _inspect(root: Path, spec: dict, prompts: dict):
    out = root / directory(spec) / EVAL
    if out.is_symlink() or any((out / name).is_symlink() for name in (
            "test_responses.jsonl", "test_readout_summary.json", "receipt.json")):
        raise ValueError("Symlinked P3 readout")
    rows, info = validated_readout(spec, root / directory(spec), "test", prompts, str(PROMPTS), eval_dir=EVAL)
    return rows, dict(run_id=spec["run_id"], design_sha256=file_sha256(root / P3 / "design.json"), **info)


def verified_student(root: Path, spec: dict, prompts: dict):
    rows, info = _inspect(root, spec, prompts)
    if json_read(root / directory(spec) / EVAL / "receipt.json") != info:
        raise ValueError(f"{spec['run_id']}: changed student readout or design")
    return rows, info


def execute(root: Path, spec: dict, prompts: dict):
    folder = root / directory(spec)
    out = folder / EVAL
    if out.is_symlink():
        raise ValueError("Refusing a symlinked evaluation directory")
    if out.exists():
        if not (out / "receipt.json").is_file():
            raise ValueError(f"Incomplete or active readout at {out}. Inspect before retrying.")
        verified_student(root, spec, prompts)
        return
    if not (folder / "checkpoint").is_dir():
        raise FileNotFoundError(f"Missing checkpoint for {spec['run_id']}")
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError("Execute within a GPU allocation")
    out.mkdir(exist_ok=False)
    subprocess.run(command(spec), cwd=root, env=dict(os.environ, HF_HUB_OFFLINE="1"), check=True)
    _, info = _inspect(root, spec, prompts)
    json_write(out / "receipt.json", info)
