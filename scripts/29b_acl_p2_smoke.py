"""Offline tiny P2 pipeline check on eight matched seed-1 positions per arm.

Each arm starts from the same cached SmolLM2 checkpoint, trains for two CPU
steps, reloads the temporary checkpoint, and reads the trained prompts back.
No dev/test prompts, Qwen weights or formal P2 output paths are used.
"""
from __future__ import annotations

import argparse
from collections import Counter
import gc
import json
import math
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vcd.io import load_models, write_jsonl
from vcd.schemas import Prompt, TeacherResponse
from vcd.student.readout import run_readout, sft_prompts
from vcd.train.acl_matched import PAIRS_HASH, TEACHERS, digest, require, validate_order
from vcd.train.data import TRAIN_VARIANTS, file_sha256, load_sft_rows
from vcd.train.sft import load_train_config, tokenize_example, train_sft


def tiny_sample(data, tokenizer, max_len):
    """Select two positions per frame with no dropped examples in any arm."""
    arms, hashes = {}, set()
    for pool in "CK":
        for t in TEACHERS:
            path = data / f"sft_acl_p2_{pool.lower()}/{t}_O_s1.jsonl"
            meta = json.loads(path.with_suffix(".meta.json").read_text())
            require(file_sha256(path) == meta["sha256"] and meta["pairs_sha256"] == PAIRS_HASH,
                    f"{path}: invalid matched file")
            arms[pool, t] = load_sft_rows(path)
            hashes.add(meta["ordered_pairs_sha256"])
    require(len(hashes) == 1, "inconsistent pairing hashes across arms")
    schedule = [{p + "_id": row["prompt_id"] for p, row in zip("CK", pair)}
                for pair in zip(arms["C", TEACHERS[0]], arms["K", TEACHERS[0]], strict=True)]
    require(digest((r["C_id"], r["K_id"]) for r in schedule) in hashes, "pair order mismatch")
    counts, indices = Counter(), []
    for idx, rows in enumerate(zip(*arms.values(), strict=True)):
        v = rows[0]["variant"]
        if counts[v] == 2:
            continue
        require(all((r["variant"], r["order"]) == (v, rows[0]["order"]) for r in rows), "misaligned pairs")
        if all(tokenize_example(tokenizer, r["text_prompt"], r["text_target"], max_len) for r in rows):
            counts[v] += 1
            indices.append(idx)
        if len(indices) == 8:
            break
    require(counts == {v: 2 for v in TRAIN_VARIANTS}, "cannot find two aligned tiny examples per frame")
    return indices, [schedule[i] for i in indices], {key: [rows[i] for i in indices] for key, rows in arms.items()}


def run_arm(folder, pool, t, sample, pairs, prompts, cfg):
    from vcd.analysis.e1_metrics import letters_of, train_reproduction

    name = f"{t}_O_s1"
    data, out = folder / f"{name}.jsonl", folder / name
    validate_order(sample, pool, pairs, prompts, t)
    write_jsonl(data, sample)
    manifest = train_sft(data, out, cfg, seed=1, max_steps=2, student_short=f"tiny-aclp2-{pool.lower()}")
    require(manifest["device"] == "cpu" and manifest["steps"] == 2 and manifest["n_examples"] == len(sample)
            and manifest["n_target_tokens_trained"] == manifest["n_target_tokens"]
            and manifest["data_sha256"] == file_sha256(data) and math.isfinite(manifest["final_loss"]),
            f"{pool} {t}: tiny training check failed")
    require(load_sft_rows(data) == sample, "training example/target mismatch")
    rows, summary = run_readout(str(out / "checkpoint"), sft_prompts(data, prompts), manifest["run_id"],
                                backend="transformers", batch_size=4, dtype="float32")
    path = out / "train_responses.jsonl"
    write_jsonl(path, rows)
    saved = load_models(path, TeacherResponse)
    ids = [r["prompt_id"] for r in sample]
    targets = {r["prompt_id"]: r["letter"] for r in sample}
    require([r.prompt_id for r in saved] == ids and all(r.teacher == manifest["run_id"] for r in saved),
            "unexpected readout identity or prompt order")
    require(all(r.letter in ("A", "B") and r.choice_action == prompts[r.prompt_id].letter_to_action[r.letter]
                and math.isfinite(r.p_x) and 0 <= r.p_x <= 1 for r in saved), "invalid readout probability/action")
    metrics = train_reproduction(letters_of(saved), targets)
    require(metrics["n_scored"] == 8 and metrics["n_missing"] == 0 and metrics["n_no_letter"] == 0,
            "missing rows or letters")
    return {**{k: manifest[k] for k in ("run_id", "device", "student_model", "torch_version", "transformers_version",
                                       "steps", "n_examples", "n_dropped_too_long", "n_target_tokens_trained",
                                       "data_sha256", "final_loss")},
            "pool": pool, "teacher": t, "ids_verified": True, "targets_verified": True,
            "ordered_target_sha256": digest((r["prompt_id"], r["text_target"]) for r in sample),
            "readout_counts": summary["category_counts"], "train_readback": metrics}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=Path("data"))
    parser.add_argument("--out", type=Path, default=Path("results/acl/p2/cpu_smoke.json"))
    args = parser.parse_args()
    os.environ.update(HF_HUB_OFFLINE="1", CUDA_VISIBLE_DEVICES="", TOKENIZERS_PARALLELISM="false")
    import torch
    from transformers import AutoTokenizer

    torch.set_num_threads(2)
    require(not torch.cuda.is_available(), "CPU only")
    cfg = load_train_config("configs/train_e2c.yaml", profile="tiny")
    tokenizer = AutoTokenizer.from_pretrained(cfg["student_model"], local_files_only=True)
    indices, pairs, arms = tiny_sample(args.data_root, tokenizer, cfg["train"]["max_seq_len"])
    report = dict(purpose="Pipeline validation only. Tiny reproduction rates are not formal P2 results.",
                  seed=1, positions_zero_based=indices, pairs=pairs, pairs_sha256=PAIRS_HASH, runs=[])
    for pool in "CK":
        path = args.data_root / f"prompts/e2c_{pool}_prompts.jsonl"
        prompts = {p.prompt_id: p for p in load_models(path, Prompt)}
        for t in TEACHERS:
            with TemporaryDirectory(prefix="acl-p2-smoke-") as tmp:
                record = run_arm(Path(tmp), pool, t, arms[pool, t], pairs, prompts, cfg)
            report["runs"].append(record)
            gc.collect()
    args.out.parent.mkdir(exist_ok=True, parents=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"All six train/save/reload/readout checks passed. Wrote {args.out}")


if __name__ == "__main__":
    main()
