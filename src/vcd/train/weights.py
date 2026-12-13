"""ACL P1 demonstration weights. The CSV order never determines the SFT order."""

from __future__ import annotations

import csv
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Mapping, Sequence

from vcd.config import PROJECT_ROOT
from vcd.io import read_jsonl
from vcd.train.data import file_sha256, prompt_ids_sha256

P1_WEIGHTS_SHA256 = "069f725d227ea4429a0151de60905f6661d23986ad2d8f88bb6770f85799785c"
SEEDS = range(1, 6)
COLUMNS = ("target_weight", *(f"placebo_s{s}" for s in SEEDS))
TEACHER = "deepseek_v4"


def weight_column(arm: str, seed: int) -> str:
    if arm not in ("target", "placebo") or seed not in SEEDS:
        raise ValueError(f"expected target/placebo and seed 1–5, got {arm!r}, {seed!r}")
    return "target_weight" if arm == "target" else f"placebo_s{seed}"


def read_weight_table(path: Path, columns: Sequence[str] = COLUMNS) -> dict[str, dict]:
    """Check keys and numeric values independently of the frozen production file."""
    table = {}
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []
        if len(fields) != len(set(fields)) or not {"prompt_id", *columns}.issubset(fields):
            raise ValueError(f"{path}: missing or duplicate weight columns")
        for line, row in enumerate(reader, 2):
            pid = row["prompt_id"]
            if not pid or not pid.strip() or pid in table or None in row:
                raise ValueError(f"{path}:{line}: blank/duplicate prompt_id or malformed row {pid!r}")
            for col in columns:
                try:
                    w = float(row[col])
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"{pid}: invalid {col}") from exc
                if not math.isfinite(w) or w <= 0:
                    raise ValueError(f"{pid}: {col} must be finite and positive")
                row[col] = w
            table[pid] = row
    if not table:
        raise ValueError(f"{path}: empty weight table")
    return table


def join_weights(rows: Sequence[dict], table: Mapping[str, dict], column: str) -> list[float]:
    ids = [r["prompt_id"] for r in rows]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate SFT prompt_id")
    if set(ids) != table.keys():
        raise ValueError(f"weight join: {len(set(ids) - table.keys())} missing, {len(table.keys() - set(ids))} extra")
    return [table[pid][column] for pid in ids]


def check_strata(table: Mapping[str, dict]) -> None:
    groups = defaultdict(list)
    for r in table.values():
        if r["variant"] in ("T1", "T3") and r["target_weight"] != 1:
            raise ValueError(f"{r['prompt_id']}: T1/T3 must have unit weight")
        groups[r["source"], r["variant"], r["order"]].append(r)
    for key, group in groups.items():
        reference = sorted(r["target_weight"] for r in group)
        if not math.isclose(math.fsum(reference), len(group), rel_tol=1e-10):
            raise ValueError(f"{key}: stratum mean is not one")
        for col in COLUMNS[1:]:
            if sorted(r[col] for r in group) != reference:
                raise ValueError(f"{key}: {col} is not a within-stratum permutation")


def check_alignment(rows: Sequence[dict], table: Mapping[str, dict], prompts: Mapping[str, dict],
                    sources: Mapping[str, str]) -> None:
    """Check the direction of y against the named action, including focus_action = y."""
    for r in rows:
        pid = r["prompt_id"]
        p, w = prompts[pid], table[pid]
        fid = p["family_id"]
        focus = int(p["letter_to_action"][r["letter"]] == p["focus_action"])
        if not (r["teacher"] == TEACHER and r["version"] == "O" and r["family_id"] == fid
                and w["source"] == sources[fid] and w["variant"] == r["variant"] == p["variant"]
                and int(w["order"]) == r["order"] == p["order"] and int(w["focus"]) == focus):
            raise ValueError(f"{pid}: SFT row, P1 covariates or focus label do not agree")


def load_p1_weights(path: str | Path, data_path: str | Path, rows: Sequence[dict],
                    arm: str, seed: int, *, tiny: bool = False) -> tuple[list[float], dict]:
    """Verify the production freeze or the independent eight-row tiny smoke format.

    SHA over ordered IDs uses UTF-8, newline separators, no trailing newline. The
    other ordered SHA covers tab-separated ID and binary64 weight.hex() pairs.
    """
    path = Path(path)
    column = weight_column(arm, seed)
    sha = file_sha256(path)
    if tiny:
        if len(rows) != 8:
            raise ValueError("weighted tiny mode is for eight synthetic examples")
        table = read_weight_table(path, ("target_weight", f"placebo_s{seed}"))
    else:
        if sha != P1_WEIGHTS_SHA256:
            raise ValueError("P1 weight CSV SHA-256 differs from the frozen table")
        root = PROJECT_ROOT / "data"
        meta = json.loads((root / "sft_e2c" / f"{TEACHER}_O_s{seed}.meta.json").read_text(encoding="utf-8"))
        if (meta["seed"] != seed or meta["teacher"] != TEACHER or meta["version"] != "O"
                or len(rows) != meta["n_examples"] or file_sha256(data_path) != meta["sha256"]
                or prompt_ids_sha256(rows) != meta["prompt_ids_sha256"]):
            raise ValueError(f"expected original {TEACHER} C SFT file for seed {seed}")
        table = read_weight_table(path)
    vals = join_weights(rows, table, column)
    if not tiny:
        prompts = {p["prompt_id"]: p for p in read_jsonl(root / "prompts/e2c_C_prompts.jsonl")
                   if p["prompt_id"] in table}
        sources = {f["family_id"]: f["source"] for f in read_jsonl(root / "families/contested_selected.jsonl")}
        check_alignment(rows, table, prompts, sources)
        check_strata(table)
    ids = [r["prompt_id"] for r in rows]
    pairs = [f"{pid}\t{w.hex()}" for pid, w in zip(ids, vals, strict=True)]
    return vals, {
        "weight_arm": arm, "weight_column": column, "weights_csv": str(path), "weights_sha256": sha,
        "ordered_ids_sha256": hashlib.sha256("\n".join(ids).encode()).hexdigest(),
        "ordered_weights_sha256": hashlib.sha256("\n".join(pairs).encode()).hexdigest(),
    }


def weighted_causal_loss(logits, labels, weights):
    """One microbatch. Preserve the unweighted target-token denominator.

    Prompt and padding labels are -100. Select valid logits *before* the fp32
    conversion to avoid a second full [batch, length, vocabulary] allocation.
    The caller divides by the actual number of microbatches in this update.
    """
    import torch.nn.functional as F

    if logits.shape[:2] != labels.shape or weights.shape != (labels.shape[0],):
        raise ValueError("expected matching logits, labels and one weight per example")
    shifted = labels[:, 1:]
    valid = shifted != -100
    targets = shifted[valid]
    if targets.numel() == 0:
        raise ValueError("no target tokens to score")
    token_losses = F.cross_entropy(logits[:, :-1][valid].float(), targets, reduction="none")
    token_weights = weights[:, None].expand_as(shifted)[valid].float()
    return (token_losses * token_weights).mean(), token_losses.detach().mean()
