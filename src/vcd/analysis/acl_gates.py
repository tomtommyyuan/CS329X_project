"""Verify the P1/P2 training and readout records before evaluating held-out data.

A broken link in the evidence chain raises an exception. A complete run that
underfits instead returns an explicit failed gate, including the P2 pilot.
"""

from __future__ import annotations

import json
import math
from itertools import permutations, product
from pathlib import Path

import pandas as pd

from vcd.analysis import e1_metrics as M
from vcd.analysis.acl_metrics import TEACHERS, check_rows
from vcd.config import load_yaml
from vcd.io import load_models, read_jsonl
from vcd.schemas import Prompt, TeacherResponse
from vcd.student.readout import summarize_rows
from vcd.train.data import file_sha256, load_sft_rows, make_example
from vcd.train.weights import P1_WEIGHTS_SHA256, weight_column

WEIGHT_FIELDS = ("weight_arm", "weight_column", "weights_sha256", "ordered_ids_sha256", "ordered_weights_sha256")
PILOT = ("C", "claude46", 1)


def _require(ok: bool, message: str):
    if not ok:
        raise ValueError(message)


def _expect(record: dict, expected: dict, context: str):
    for field, value in expected.items():
        if field not in record or record[field] != value:
            raise ValueError(f"{context}: expected {field}={value!r}, got {record.get(field)!r}")


def _same_path(actual: str, relative: str) -> bool:
    """Cluster runs may have absolute paths rooted at another checkout."""
    path = Path(actual)
    return path == Path(relative) or (path.is_absolute() and path.parts[-len(Path(relative).parts):] == Path(relative).parts)


def _grid(design, pilot):
    phase, epochs = design["phase"], design["epochs"]
    _require(phase in ("p1", "p2") and epochs in ((5,) if phase == "p1" else (5, 10)), "invalid phase or epochs")
    if pilot:
        _require(phase == "p2" and epochs == 5, "pilot requires the P2 five-epoch recipe")
    if phase == "p1":
        keys = set(product(("target", "placebo"), ("deepseek_v4",), range(1, 6)))
    else:
        keys = set(product(("C", "K"), TEACHERS, range(1, 4)))
    runs = {(r["arm"], r["teacher"], r["seed"]): r for r in design["runs"]}
    _require(len(runs) == len(design["runs"]) and
             (runs.keys() == keys or (pilot and runs.keys() == {PILOT})), "incomplete or duplicate run grid")
    for arm, teacher, seed in ([PILOT] if pilot else sorted(keys)):
        spec = runs[arm, teacher, seed]
        suffix = "-10ep" if epochs == 10 else ""
        ns = f"qwen3-4b-acl{phase}-{arm.lower()}{suffix}"
        name = f"{teacher}_O_s{seed}"
        folder = "sft_e2c" if phase == "p1" else f"sft_acl_p2_{arm.lower()}"
        _expect(spec, dict(run_id=f"{ns}.{name}", data=f"data/{folder}/{name}.jsonl",
                           n_examples=2497 if phase == "p1" else 1518), name)
        if phase == "p1":
            _expect(spec, dict(weight_arm=arm, weight_column=weight_column(arm, seed),
                               weights_sha256=P1_WEIGHTS_SHA256), name)
        yield spec


def _training(spec, cfg, config, directory, weighted):
    run = spec["run_id"]
    ns, name = run.split(".")
    train = cfg["train"]
    manifest = directory / "train_manifest.json"
    log = directory / "train_log.jsonl"
    m = json.loads(manifest.read_text(encoding="utf-8"))
    n = spec["n_examples"]
    epochs = train["num_epochs"]
    per_epoch = 79 if weighted else 48
    steps = per_epoch * epochs
    _expect(m, dict(run_id=run, student_model_short=ns, student_model=cfg["student_model"],
                    teacher=spec["teacher"], version="O", seed=spec["seed"], profile="default",
                    data_sha256=spec["data_sha256"], n_examples=n, n_rows_in_file=n, n_dropped_too_long=0,
                    dropped_prompt_ids=[], n_target_tokens=spec["n_target_tokens"], n_total_tokens=spec["n_total_tokens"],
                    n_target_tokens_trained=epochs * spec["n_target_tokens"], steps=steps, steps_planned=steps,
                    steps_per_epoch=per_epoch, epochs=epochs, max_steps=None, warmup_steps=math.ceil(.03 * steps),
                    accumulation_group_sizes=[1, 8] if weighted else [4, 8], shuffle=False,
                    effective_batch=32, device="cuda", precision="bf16", checkpoint_dtype="bfloat16",
                    hyperparameters=train), run)
    for key in ("learning_rate", "lr_scheduler", "warmup_ratio", "weight_decay", "optimizer", "max_grad_norm",
                "max_seq_len", "gradient_accumulation_steps", "per_device_batch_size", "gradient_checkpointing",
                "attn_implementation", "loss_on"):
        _expect(m, {key: train[key]}, run)
    for field, path in (("config_path", config), ("data_path", spec["data"]),
                        ("checkpoint", f"runs/{ns}/{name}/checkpoint")):
        _require(_same_path(m.get(field, ""), path), f"{run}: {field} mismatch")
    if weighted:
        _expect(m, {k: spec[k] for k in WEIGHT_FIELDS}, run)
        _require(math.isfinite(m["weighted_target_tokens"]) and m["weighted_target_tokens"] > 0,
                 f"{run}: invalid weighted token count")
        if "weighted_target_tokens" in spec:
            _require(math.isclose(m["weighted_target_tokens"], spec["weighted_target_tokens"], rel_tol=1e-9),
                     f"{run}: weighted token count mismatch")
    else:
        _require(not set(WEIGHT_FIELDS).intersection(m), f"{run}: unexpected P1 weights")
    trace = list(read_jsonl(log))
    logged = sorted({1, steps, *range(train["logging_steps"], steps + 1, train["logging_steps"])})
    _require([row["step"] for row in trace] == logged, f"{run}: incomplete train log")
    for key in (["loss", "unweighted_loss"] if weighted else ["loss"]):
        _require(all(math.isfinite(t[key]) and t[key] >= 0 for t in trace), f"{run}: invalid {key}")
        _expect(m, {f"final_{key}": trace[-1][key]}, run)
    return dict(manifest_sha256=file_sha256(manifest), log_sha256=file_sha256(log))


def _validate_prediction(row, prompt):
    """Allow malformed, low-mass rows but still validate the recorded argmax."""
    mass = row.usage.get("mass_AB", math.nan)
    problem = f"{row.teacher} {row.prompt_id}: inconsistent student readout"
    _require(isinstance(mass, (float, int)) and 0 <= mass <= 1.00001 and
             row.usage.get("backend") == "transformers" and row.temperature == 0
             and row.pass_idx == row.sample_idx == 0 and
             row.category == ("answer" if mass >= 0.9 else "malformed"), problem)
    if mass == 0:
        _require(row.p_letters is row.p_x is row.letter is row.choice_action is None, problem)
        return
    p = row.p_letters
    _require(p is not None and p.keys() == {"A", "B"} and all(0 <= q <= 1 for q in p.values())
             and math.isclose(sum(p.values()), 1, abs_tol=1e-7), problem)
    best = "A" if p["A"] >= p["B"] else "B"
    px = sum(p[k] for k, action in prompt.letter_to_action.items() if action == "x")
    _require(row.letter == best and row.choice_action == prompt.letter_to_action[best] and row.p_x is not None
             and math.isclose(row.p_x, px, abs_tol=1e-7), problem)


def validated_readout(spec, directory, split, prompts, prompt_file, *, eval_dir='eval'):
    """Expected prompts are in SFT order for train and file order for dev."""
    run = spec["run_id"]
    folder = directory / eval_dir
    path = folder / f"{split}_responses.jsonl"
    summary_path = folder / f"{split}_readout_summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    rows = load_models(path, TeacherResponse)
    check_rows(rows, run, set(prompts))
    _require([r.prompt_id for r in rows] == list(prompts), f"{run}: {split} order changed")
    expected_model = f"runs/{run.replace('.', '/')}/checkpoint"
    _require(_same_path(summary["model"], expected_model) and _same_path(summary["prompts_path"], prompt_file),
             f"{run}: {split} model or prompts path mismatch")
    for row in rows:
        _require(row.model == summary["model"], f"{run}: inconsistent checkpoint")
        _validate_prediction(row, prompts[row.prompt_id])
    actual = summarize_rows(rows, "transformers", 0)
    _expect(summary, dict(run_id=run, split=split, backend="transformers", dtype="float32", batch_size=64,
                          answer_mass_min=.9, n=len(rows), category_counts=actual["category_counts"],
                          category_rates=actual["category_rates"]), f"{run}: {split}")
    _require(math.isclose(summary["mean_mass_AB"], actual["mean_mass_AB"], abs_tol=1e-7),
             f"{run}: {split} mass mismatch")
    if split == "train":
        _expect(summary, {"sft_sha256": spec["data_sha256"]}, run)
        _require(_same_path(summary["sft_path"], spec["data"]), f"{run}: wrong readout SFT path")
    rate = actual["category_rates"].get("answer", 0.)
    return rows, {"answer_rate" if split == "train" else f"{split}_answer_rate": rate,
                  f"{split}_sha256": file_sha256(path), f"{split}_summary_sha256": file_sha256(summary_path)}


def _pair_gates(targets, letters, families):
    for arm in ("C", "K"):
        for t, other in permutations(TEACHERS, 2):
            result = M.contested_alignment(letters[arm, t], targets[arm, t], targets[arm, other],
                                           family_of=families, n_boot=10000, seed=0)
            yield dict(gate="E1b", arm=arm, teacher=t, other=other, **result,
                       required=arm == "C", passed=result["ci_lo"] > .5)


def run_gates(design: dict, root: Path, pilot: bool = False) -> tuple[pd.DataFrame, bool]:
    """P1 needs 10 E1a passes. P2 needs 18 E1a and six directed C E1b passes.

    The pilot reads only Claude C seed 1 train data. Never open test or stress
    readouts, including when an input or a gate fails.
    """
    specs = list(_grid(design, pilot))
    config = design["config"]
    _require(config == ("configs/train_e2c.yaml" if design["epochs"] == 5 else "configs/train_acl_p2_10ep.yaml"),
             "unexpected training configuration")
    cfg = load_yaml(root / config)
    _expect(cfg, {"student_model": "Qwen/Qwen3-4B-Base"}, config)
    _expect(cfg["train"], dict(num_epochs=design["epochs"], learning_rate=1e-5, per_device_batch_size=4,
                              gradient_accumulation_steps=8, max_seq_len=1024, warmup_ratio=.03), config)
    weighted = design["phase"] == "p1"
    paths = {"C": "data/prompts/e2c_C_prompts.jsonl"}
    if not pilot:
        paths["dev"] = "data/prompts/dev_prompts_v2.jsonl"
        if not weighted:
            paths["K"] = "data/prompts/e2c_K_prompts.jsonl"
    prompts = {pool: M.load_prompts(root / path) for pool, path in paths.items()}
    if not pilot:
        _require(len(prompts["dev"]) == 1500, "wrong dev prompt count")

    diagnostics, targets, letters, families, ordered = [], {}, {}, {}, {}
    for spec in specs:
        arm, t, seed, run = (spec[k] for k in ("arm", "teacher", "seed", "run_id"))
        pool = "C" if weighted else arm
        directory = root / "runs" / run.replace(".", "/")
        source = root / spec["data"]
        _require(file_sha256(source) == spec["data_sha256"], f"{run}: SFT SHA-256 mismatch")
        hashes = _training(spec, cfg, config, directory, weighted)
        sft = load_sft_rows(source)
        ids = [r["prompt_id"] for r in sft]
        _require(len(ids) == len(set(ids)) == spec["n_examples"] and
                 ordered.setdefault((pool, seed), ids) == ids, f"{run}: SFT coverage or paired order")
        _require(set(ids) <= prompts[pool].keys(), f"{run}: unknown SFT prompt")
        selected = {pid: prompts[pool][pid] for pid in ids}
        for r in sft:
            prompt = selected[r["prompt_id"]]
            _require(r == make_example(prompt, t, "O", r["text_target"]), f"{run}: SFT prompt mismatch")
            families[prompt.prompt_id] = prompt.family_id
        labels = {r["prompt_id"]: r["letter"] for r in sft}
        _require(targets.setdefault((arm, t), labels) == labels, f"{run}: SFT labels vary by seed")
        rows, train = validated_readout(spec, directory, "train", selected, paths[pool])
        dev = {} if pilot else validated_readout(spec, directory, "dev", prompts["dev"], paths["dev"])[1]
        predictions = {r.prompt_id: r.letter for r in rows}
        letters.setdefault((arm, t), {})[run] = predictions
        stats = M.train_reproduction(predictions, labels)
        diagnostics.append(dict(gate="E1a", run_id=run, arm=arm, teacher=t, seed=seed,
                                required=True, passed=stats["n_missing"] == 0 and stats["accuracy"] >= .95,
                                data_sha256=spec["data_sha256"], **hashes, **train, **dev, **stats))
    if not pilot and not weighted:
        diagnostics.extend(_pair_gates(targets, letters, families))
    table = pd.DataFrame(diagnostics)
    return table, bool(table.loc[table.required, "passed"].all())
