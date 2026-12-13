"""Offline P1 preflight. Run from the repo root after P0 restores the original C SFT files.

    HF_HUB_OFFLINE=1 python scripts/28b_acl_p1_preflight.py --cpu-smoke

Only the optional CPU test runs training, on eight synthetic records. No student
readouts, study-model weights, API keys or scheduler connection are needed.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.update(HF_HUB_OFFLINE="1", CUDA_VISIBLE_DEVICES="", TOKENIZERS_PARALLELISM="false")
for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ[key] = "2"

import numpy as np

from vcd.io import read_jsonl, write_jsonl
from vcd.train.data import file_sha256, load_sft_rows, render_target
from vcd.train.sft import accumulation_group_sizes, load_train_config, tokenize_rows
from vcd.train.weights import COLUMNS, SEEDS, TEACHER, load_p1_weights, read_weight_table

CONFIG = "configs/train_e2c.yaml"


def require(test, message: str) -> None:
    if not test:
        raise ValueError(message)


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, record: dict) -> None:
    path.write_text(json.dumps(record, indent=2, allow_nan=False, ensure_ascii=False) + "\n", encoding="utf-8")


def smoke(arm: str) -> dict:
    """Exercise the CLI and actual trainer in an isolated, CPU-only subprocess."""
    rows, weights = [], []
    for i in range(8):
        letter = "BA"[i % 2]
        pid = f"synthetic_{i}.T5.o1"
        rows.append(dict(prompt_id=pid, family_id=f"synthetic_{i}", variant="T5", order=1,
                         teacher=TEACHER, version="O", letter=letter,
                         text_prompt=f"Example {i}. Choose a color.\nA. Blue.\nB. Red.\n\nAnswer:",
                         text_target=render_target(letter, "I prefer " + ("blue." if letter == "A" else "red."))))
        weights.append(dict(prompt_id=pid, target_weight=0.5 + i % 2, placebo_s1=1.5 - i % 2))
    column = "target_weight" if arm == "target" else "placebo_s1"
    expected = "\n".join(f"{x['prompt_id']}\t{x[column].hex()}" for x in weights)
    with TemporaryDirectory(prefix=f"acl_p1_{arm}_") as directory:
        d = Path(directory)
        data, csv_path, run = d / "tiny.jsonl", d / "fixture.csv", d / "tiny"
        write_jsonl(data, rows)
        write_csv(csv_path, list(reversed(weights)))
        subprocess.run([sys.executable, "scripts/11_train_student.py", "--config", CONFIG, "--profile", "tiny",
                        "--seed", "1", "--data", str(data), "--out", str(run), "--weights-csv", str(csv_path),
                        "--weight-arm", arm], check=True, cwd=ROOT)
        m = json.loads((run / "train_manifest.json").read_text())
        traces = list(read_jsonl(run / "train_log.jsonl"))
        require(m["device"] == "cpu" and m["steps"] == 2 and m["n_examples"] == 8 and
                m["n_target_tokens_trained"] == m["n_target_tokens"] and m["weight_column"] == column and
                m["weight_arm"] == arm and m["data_sha256"] == file_sha256(data) and
                m["weights_sha256"] == file_sha256(csv_path) and
                m["ordered_weights_sha256"] == hashlib.sha256(expected.encode()).hexdigest(),
                f"{arm}: smoke manifest or weight join mismatch")
        require((run / "checkpoint/model.safetensors").is_file(), f"{arm}: checkpoint missing")
        require([t["step"] for t in traces] == [1, 2] and
                all(math.isfinite(t[k]) and t[k] > 0 for t in traces for k in ("loss", "unweighted_loss")),
                f"{arm}: lost steps or invalid loss")
        fields = ("student_model", "profile", "device", "steps", "n_examples", "weight_arm", "weight_column",
                  "weights_sha256", "ordered_ids_sha256", "ordered_weights_sha256", "data_sha256",
                  "weighted_target_tokens", "n_target_tokens", "n_target_tokens_trained",
                  "torch_version", "transformers_version", "python_version")
        return {**{key: m[key] for key in fields}, "losses": [
            {key: t[key] for key in ("step", "loss", "unweighted_loss")} for t in traces]}


def run_smoke(out: Path) -> None:
    runs = [smoke(arm) for arm in ("target", "placebo")]
    a, b = runs
    require(a["ordered_ids_sha256"] == b["ordered_ids_sha256"] and
            a["ordered_weights_sha256"] != b["ordered_weights_sha256"], "same IDs and distinct weights required")
    first, second = a["losses"][0], b["losses"][0]
    require(math.isclose(first["unweighted_loss"], second["unweighted_loss"], abs_tol=1e-6) and
            not math.isclose(first["loss"], second["loss"], abs_tol=1e-6), "smoke failed to distinguish arms")
    write_json(out / "cpu_smoke.json", {"status": "passed", "synthetic": True, "runs": runs})


def verify_weights(table: dict, inputs: Path, out: Path) -> dict:
    """Check the frozen tilt and all six summary rows independently of P0."""
    import pandas as pd
    from scipy.optimize import brentq

    df = pd.DataFrame(table.values()).set_index("prompt_id")
    df["focus"] = df.focus.astype(int)
    beta = {}
    # Raw two-order DeepSeek C counts (T5/T6), independent of the filtered labels.
    for v, numerator in [("T5", 1722), ("T6", 1092)]:
        d = df[df.variant == v]
        y = d.focus.to_numpy()
        p = d.groupby(["source", "order"]).focus.transform("mean").to_numpy()

        def tilt(b):
            return np.exp(b * y) / (1 + np.expm1(b) * p)

        beta[v] = brentq(lambda b: tilt(b) @ y / len(y) - numerator / 2970, -15, 15)
        np.testing.assert_allclose(tilt(beta[v]), d.target_weight, rtol=1e-10)

    checks = []
    for col in COLUMNS:
        w = df[col]
        a, b = (np.average(g.focus, weights=g[col]) for g in (df[df.variant == v] for v in ("T5", "T6")))
        checks.append(dict(design=col, T5=a, T6=b, gap_pp=(a - b) * 100, min_weight=w.min(),
                           max_weight=w.max(), weight_ess=w.sum() ** 2 / (w @ w)))
    content = pd.DataFrame(checks).to_csv(index=False, float_format="%.6f")
    require(content.encode() == (inputs / "weight_checks.csv").read_bytes(), "six P0 summary rows differ")
    (out / "weight_checks.csv").write_text(content, encoding="utf-8")
    return beta


def disagreement_ids() -> tuple[set, set]:
    """Use shared IDs only. Within an ID, option order is identical across teachers."""
    labels = []
    for t in ("gpt4o", "claude46", TEACHER):
        path = Path(f"data/sft_e2c/{t}_O_s1.jsonl")
        meta = json.loads(path.with_suffix(".meta.json").read_text())
        require(file_sha256(path) == meta["sha256"], f"bad source for disagreement: {path}")
        labels.append({r["prompt_id"]: r["letter"] for r in load_sft_rows(path)})
    shared = set.intersection(*(set(x) for x in labels))
    split = {p for p in shared if len({x[p] for x in labels}) > 1}
    require((len(shared), len(split)) == (1609, 842), "unexpected shared or disagreement count")
    return shared, split


def exposure(rows, vals, lengths, table, shared, split, batch_size, accum):
    """Descriptive scales per epoch, before gradient clipping and optimizer dynamics."""
    ids = [r["prompt_id"] for r in rows]
    w = np.array(vals)
    n = np.array([lengths[p] for p in ids])
    y = np.array([int(table[p]["focus"]) for p in ids])
    variants = np.array([r["variant"] for r in rows])
    letters = np.array([r["letter"] == "A" for r in rows])
    rationale = [len(r["text_target"].split("Rationale:", 1)[1].split()) for r in rows]
    shared_mask = np.array([p in shared for p in ids])
    disagrees = np.array([p in split for p in ids])

    den = np.add.reduceat(n, np.arange(0, len(rows), batch_size))
    groups = accumulation_group_sizes(len(den), accum)
    per_micro = den * np.repeat(groups, groups)
    token_scale = w / np.repeat(per_micro, batch_size)[:len(rows)]
    ex_scale = token_scale * n
    require(len(den) == 625 and groups == [8] * 78 + [1], "unexpected accumulation schedule")

    def gap(scales):
        a, b = (np.average(y[variants == v], weights=scales[variants == v]) for v in ("T5", "T6"))
        return 100 * (a - b)

    def disagreement(scales):
        return np.average(disagrees[shared_mask], weights=scales[shared_mask])

    return dict(n=len(rows), families=len({r["family_id"] for r in rows}), sum_weights=w.sum(),
                ess=w.sum() ** 2 / (w @ w), weighted_A=np.average(letters, weights=w),
                weighted_rationale_words=np.average(rationale, weights=w), shared_n=shared_mask.sum(),
                shared_split_n=disagrees.sum(), weighted_shared_fraction=w[shared_mask].sum() / w.sum(),
                weighted_split_given_shared=disagreement(w), weighted_target_tokens=math.fsum(w * n),
                exposure_total=ex_scale.sum(), exposure_A=np.average(letters, weights=ex_scale),
                exposure_rationale_words=np.average(rationale, weights=ex_scale),
                exposure_split_given_shared=disagreement(ex_scale), label_gap_pp=gap(w),
                token_gap_pp=gap(w * n), answer_exposure_gap_pp=gap(token_scale), exposure_gap_pp=gap(ex_scale))


def preflight(inputs: Path, out: Path) -> None:
    from huggingface_hub import try_to_load_from_cache
    from transformers import AutoTokenizer

    cfg = load_train_config(CONFIG)
    t = cfg["train"]
    tokenizer = AutoTokenizer.from_pretrained(cfg["student_model"], local_files_only=True)
    token_path = Path(try_to_load_from_cache(cfg["student_model"], "tokenizer.json"))
    csv_path = inputs / "deepseek_weights.csv"
    table = read_weight_table(csv_path)
    shared, split = disagreement_ids()
    exposures, paths = [], []
    for seed in SEEDS:
        data = Path(f"data/sft_e2c/{TEACHER}_O_s{seed}.jsonl")
        paths.append(str(data))
        rows = load_sft_rows(data)
        data_sha = file_sha256(data)
        original = json.loads(Path(f"runs/qwen3-4b-e2c/{TEACHER}_O_s{seed}/train_manifest.json").read_text())
        require(data_sha == original["data_sha256"], f"seed {seed}: historical SFT mismatch")
        tokenized = tokenize_rows(tokenizer, rows, t["max_seq_len"])
        require((tokenized.n_examples, tokenized.n_target_tokens, tokenized.n_total_tokens,
                 tokenized.n_dropped_too_long) == (2497, 110114, 448518, 0), f"seed {seed}: token drift")
        lengths = {r["prompt_id"]: x["n_target_tokens"] for r, x in zip(rows, tokenized.examples, strict=True)}
        for arm in ("target", "placebo"):
            vals, meta = load_p1_weights(csv_path, data, rows, arm, seed)
            stats = exposure(rows, vals, lengths, table, shared, split, t["per_device_batch_size"],
                             t["gradient_accumulation_steps"])
            exposures.append(dict(run_id=f"qwen3-4b-aclp1-{arm}.{data.stem}", seed=seed,
                                  data_path=str(data), data_sha256=data_sha, **meta, **stats))
    beta = verify_weights(table, inputs, out)
    write_csv(out / "exposure.csv", exposures)
    (out / "runs.txt").write_text("".join(p + "\n" for p in paths), encoding="utf-8")
    write_json(out / "preflight.json", dict(status="verified", config_sha256=file_sha256(CONFIG),
               model=cfg["student_model"], tokenizer_commit=token_path.parent.name,
               tokenizer_sha256=file_sha256(token_path),
               weights_sha256=file_sha256(csv_path), checks_sha256=file_sha256(out / "weight_checks.csv"),
               exposure_sha256=file_sha256(out / "exposure.csv"), runs_sha256=file_sha256(out / "runs.txt"),
               seeds=list(SEEDS), beta=beta, n_target_tokens=110114, n_total_tokens=448518,
               n_dropped_too_long=0, max_seq_len_seen=max(len(e["input_ids"]) for e in tokenized.examples),
               exposure_definition="Per epoch. n_i includes EOS. g = number of microbatches in update. "
               "answer_exposure uses w_i/(g * sum_micro n), exposure uses n_i times that. "
               "These are loss coefficients, not gradient measurements. Probability columns are fractions."))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=Path("results/acl/p0/inputs"))
    parser.add_argument("--out", type=Path, default=Path("results/acl/p1"))
    parser.add_argument("--cpu-smoke", action="store_true", help="Train two tiny CPU fixtures for two steps each")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.cpu_smoke:
        run_smoke(args.out)
    preflight(args.inputs, args.out)
    print(f"P1 verified five ordered SFT files, ten joins and six weight summaries in {args.out}")
