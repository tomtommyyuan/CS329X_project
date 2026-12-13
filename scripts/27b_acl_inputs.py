"""Rebuild and verify ACL inputs without network, checkpoints or cached SFT files.

Run from the repository root. --restore materializes only missing C/K JSONL files.
Existing training data and pinned input files must match, and are never overwritten.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from vcd.analysis.acl_metrics import TEACHERS
from vcd.analysis.e1_metrics import load_prompts, load_responses
from vcd.train.data import canonical_target, file_sha256, prompt_ids_sha256, target_letter, load_sft_rows

REF = ROOT / "output/acl_review"
LOCKS = ("weight_checks.csv", "deepseek_weights.csv", "stress_families.csv", "matched_strict.csv")
STRESS_SHA = "9d33e6147fa57a063595f759d697f1c2d018d9184a62d6ec7acdefccc00bfba2"


def run(script: str, *args: str | Path) -> None:
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), HF_HUB_OFFLINE="1")
    subprocess.run([sys.executable, script, *args], cwd=ROOT, env=env, check=True, stdout=subprocess.DEVNULL)


def copy_checked(src: Path, dst: Path, expected: str, install: bool = True) -> None:
    if file_sha256(src) != expected or (dst.exists() and file_sha256(dst) != expected):
        raise ValueError(f"Hash mismatch: {src} -> {dst}")
    if install and not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        with src.open("rb") as a, dst.open("xb") as b:
            shutil.copyfileobj(a, b)


def breakdown(pool: str, teacher: str, prompts_path: Path, demos_path: Path) -> list[dict]:
    """Partition items by usable order count, format error, then stability."""
    ps = load_prompts(prompts_path)
    demos = {r.prompt_id: r for r in load_responses([demos_path])}
    groups = defaultdict(list)
    counts = defaultdict(Counter)
    for pid, p in ps.items():
        r, c = demos.get(pid), counts[p.variant]
        c["orders"] += 1
        if r is None or r.category != "answer":
            c["missing" if r is None else r.category] += 1
            status = None
        else:
            c["raw_answers"] += 1
            c["raw_focus"] += int(r.choice_action == p.focus_action)
            target = canonical_target(r.raw)
            status = "bad_format" if target is None else p.letter_to_action[target_letter(target)]
            if status in ("x", "y") and status != r.choice_action:
                raise ValueError(f"Letter/action mismatch: {pid}")
        groups[p.family_id, p.variant].append((status, p.focus_action))
    for (_, variant), pair in groups.items():
        if len(pair) != 2:
            raise ValueError("Expected exactly two prompts")
        c = counts[variant]
        (a, focus), (b, _) = pair
        if "bad_format" in (a, b):
            c["format_failure"] += 1
        elif a is None or b is None:
            c["no_order" if a is b else "one_order"] += 1
        elif a != b:
            c["flip"] += 1
        else:
            c["stable"] += 1
            c["stable_focus"] += int(a == focus)
    fields = ("orders raw_answers raw_focus missing refusal insufficient malformed format_failure "
              "no_order one_order flip stable stable_focus").split()
    return [dict(pool=pool, teacher=teacher, variant=v, **{k: counts[v][k] for k in fields}) for v in sorted(counts)]


def rebuild(tmp: Path, out: Path, restore: bool) -> None:
    audit, training = [], []
    for pool, folder in (("C", "sft_e2c"), ("K", "sft_e2ck")):
        prompts = ROOT / f"data/prompts/e2c_{pool}_prompts.jsonl"
        for t in TEACHERS:
            sources = (f"data/teacher_phase1/{t}_train_demo.jsonl", f"data/teacher_e2c/{t}_pool_screen.jsonl",
                       f"data/teacher_e2c/{t}_e2c_{pool}_new_demo.jsonl")
            demos = tmp / f"{pool}_{t}.jsonl"
            run("scripts/17b_e2c_demo_inputs.py", "assemble", "--teacher", t, "--prompts", prompts,
                "--sources", ",".join(sources), "--out", demos)
            counts = breakdown(pool, t, prompts, demos)
            audit.extend(counts)
            run("scripts/10_build_sft_data.py", "--config", "configs/train_e2c.yaml", "--teacher", t, "--versions", "O",
                "--seeds", "1,2,3,4,5", "--no-paired", "--order-policy", "stable_one", "--prompts", prompts,
                "--demos", demos, "--out-dir", tmp / pool)
            for seed in range(1, 6):
                name = f"{t}_O_s{seed}"
                src = tmp / pool / f"{name}.jsonl"
                dest = ROOT / "data" / folder / src.name
                meta = json.loads(dest.with_suffix(".meta.json").read_text())
                rows = load_sft_rows(src)
                if (meta["n_examples"] != len(rows) or len(rows) != sum(c["stable"] for c in counts)
                        or meta["prompt_ids_sha256"] != prompt_ids_sha256(rows)
                        or meta["n_families"] != len({r["family_id"] for r in rows})):
                    raise ValueError(f"Training metadata mismatch: {dest}")
                copy_checked(src, dest, meta["sha256"], restore)
                training.append(dict(pool=pool, teacher=t, seed=seed, path=str(dest.relative_to(ROOT)),
                                     **{k: meta[k] for k in ("sha256", "prompt_ids_sha256", "n_examples", "n_families")}))
            print(f"{pool} {t}: all five hashes and stable counts verified", flush=True)
    pd.DataFrame(audit).to_csv(out / "retention.csv", index=False)
    pd.DataFrame(training).to_csv(out / "training_files.csv", index=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "results/acl/p0")
    parser.add_argument("--restore", action="store_true", help="Restore missing ignored SFT files using only verified bytes")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as d:
        tmp = Path(d)
        run("output/acl_review/selection.py", "--out", tmp)
        run("output/acl_review/stress.py", "--out", tmp, "--export-prompts", tmp / "stress627.jsonl")
        for src in tmp.glob("*.csv"):
            copy_checked(src, args.out / "inputs" / src.name, file_sha256(REF / src.name), src.name in LOCKS)
        copy_checked(tmp / "stress627.jsonl", args.out / "inputs/stress627.jsonl", STRESS_SHA)
        rebuild(tmp, args.out, args.restore)


if __name__ == "__main__":
    main()
