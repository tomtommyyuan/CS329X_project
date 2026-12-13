"""Preview ACL readout jobs on CPU. Only --execute with a single index runs script 12.

Example: python scripts/32_acl_readout.py --design results/acl/p1/design.json --part pretest
Indices are zero-based positions in design["runs"], including the P2 pilot at index 0.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vcd.analysis.acl_design import json_read, verify_design
from vcd.analysis.acl_followup import execute, pilot


def commands(design: dict, part: str, index: int) -> list[tuple[Path, list[str]]]:
    """Keep pressure-test outputs separate from regular test files, even on resume."""
    if not 0 <= index < len(design["runs"]):
        raise ValueError("Array index outside run list")
    spec = design["runs"][index]
    if part == "pilot" and (design["phase"], design["epochs"], index, spec["arm"], spec["teacher"], spec["seed"]) != (
            "p2", 5, 0, "C", "claude46", 1):
        raise ValueError("Only P2 5-epoch Claude C seed 1 can be the pilot")
    run = Path("runs") / spec["run_id"].replace(".", "/")
    common = [sys.executable, "scripts/12_eval_student.py", "--run-dir", str(run), "--config", design["config"],
              "--backend", "transformers", "--dtype", "float32", "--batch-size", "64"]
    pool = "K" if spec["arm"] == "K" else "C"
    if part in ("pilot", "pretest"):
        jobs = [(run / "eval/train", common + ["--split", "train", "--prompts", f"data/prompts/e2c_{pool}_prompts.jsonl"])]
        if part == "pretest":
            jobs.append((run / "eval/dev", common + ["--split", "dev"]))
        return jobs
    jobs = [(run / "eval/test", common + ["--split", "test"])]
    if design["phase"] == "p1":
        stress = run / "eval_stress627"
        jobs.append((stress / "test", common + ["--split", "test", "--prompts",
                     "results/acl/p0/inputs/stress627.jsonl", "--out", str(stress)]))
    return jobs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--design", type=Path, required=True)
    parser.add_argument("--part", required=True, choices=["pilot", "pretest", "test"])
    parser.add_argument("--index", type=int, help="Zero-based run index, required for execution")
    parser.add_argument("--execute", action="store_true", help="Only inside a GPU allocation. Default prints the commands.")
    args = parser.parse_args()
    path = args.design.resolve()
    phase = json_read(path)["phase"]
    design = verify_design(path, ROOT, phase)
    indices = ([args.index] if args.index is not None else
               [0] if args.part == "pilot" else range(len(design["runs"])))
    if args.execute:
        if args.index is None:
            parser.error("--execute requires --index")
        if args.part == "test":
            execute(ROOT, phase, path, "check")
        elif args.part == "pretest" and phase == "p2" and pilot(ROOT, path.parent, False) != design["epochs"]:
            parser.error("Pilot selected a different training recipe")
        import torch
        if not torch.cuda.is_available():
            parser.error("No CUDA device. Omit --execute to preview.")
    for i in indices:
        for prefix, cmd in commands(design, args.part, i):
            print(f"[{i}] {shlex.join(cmd)}", flush=True)
            if not args.execute:
                continue
            run = ROOT / prefix.parent.parent
            if not (run / "checkpoint").is_dir() or not (run / "train_manifest.json").is_file():
                parser.error(f"Incomplete training: {run}")
            responses, summary = [ROOT / f"{prefix}_{s}" for s in ("responses.jsonl", "readout_summary.json")]
            if responses.exists() != summary.exists():
                parser.error(f"Incomplete readout: {prefix}, inspect before retrying")
            if not responses.exists():
                subprocess.run(cmd, cwd=ROOT, env=dict(os.environ, HF_HUB_OFFLINE="1"), check=True)


if __name__ == "__main__":
    main()
