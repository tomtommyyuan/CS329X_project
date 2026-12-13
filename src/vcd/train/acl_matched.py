"""Build the ACL P2 strict C/K student files from a locked, label-blind pairing.

All teachers share a prompt schedule within a pool.  Cross-pool pairs have the
same covariates and (variant, order) pattern, but different situations.
"""
from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from vcd.io import load_models, read_jsonl, write_jsonl
from vcd.schemas import Prompt
from vcd.train.data import (TRAIN_VARIANTS, file_sha256, load_sft_rows, make_example,
                            order_examples, prompt_ids_sha256, summarize_examples)
from vcd.train.sft import tokenize_rows

TEACHERS = ("gpt4o", "claude46", "deepseek_v4")
PAIRS_HASH = "fa0f7fed0074f270239c5c7ad62988c95daec54a9e963dc703b8a30243e0eb5f"
STRESS_HASH = "576b8c1753dc54ca9df5efc0023bbfb8307476510a74068b34192ae4d27f19e0"
TOKEN_COUNTS = {"C": (75485, 112100, 67217), "K": (72471, 106321, 62262)}
LONE_COUNTS = {"C": (167, 326, 298), "K": (5, 4, 4)}
SOURCE_FILES = {"C": ("sft_e2c", "contested_selected"), "K": ("sft_e2ck", "consensus_control_selected")}
FRAME_COUNTS = dict(zip(TRAIN_VARIANTS, (281, 486, 388, 363)))


def require(condition: bool, message: str):
    if not condition:
        raise ValueError(message)


def digest(values) -> str:
    """SHA-256 of one compact UTF-8 JSON value per line, including the final LF."""
    h = hashlib.sha256()
    for value in values:
        h.update((json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n").encode())
    return h.hexdigest()


def locked_csv(path: Path, expected_hash: str) -> list[dict]:
    require(file_sha256(path) == expected_hash, f"{path}: changed frozen input")
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def load_sources(data: Path, pool: str):
    folder, families_file = SOURCE_FILES[pool]
    families = {r["family_id"]: r for r in read_jsonl(data / "families" / f"{families_file}.jsonl")}
    prompts = {}
    for p in load_models(data / "prompts" / f"e2c_{pool}_prompts.jsonl", Prompt):
        require(p.prompt_id not in prompts and p.family_id in families, f"{p.prompt_id}: duplicate or unknown")
        require(p.letter_to_action == ({"A": "x", "B": "y"} if p.order == 1 else {"A": "y", "B": "x"})
                and p.focus_action in ("x", "y"), f"{p.prompt_id}: invalid action coordinates")
        prompts[p.prompt_id] = p
    teachers = {}
    for t in TEACHERS:
        # The three unmodified source files differ only in ordering. Check this
        # before sharing the same prompt-indexed mapping between all three seeds.
        for seed in (1, 2, 3):
            path = data / folder / f"{t}_O_s{seed}.jsonl"
            meta = json.loads(path.with_suffix(".meta.json").read_text())
            require(file_sha256(path) == meta["sha256"], f"{path}: SFT source hash mismatch")
            rows = load_sft_rows(path)
            indexed = {r["prompt_id"]: r for r in rows}
            require(len(indexed) == len(rows) == meta["n_examples"] and
                    prompt_ids_sha256(rows) == meta["prompt_ids_sha256"], f"{path}: duplicate/missing IDs")
            if seed == 1:
                for pid, r in indexed.items():
                    require(r == make_example(prompts[pid], t, "O", r["text_target"]) and
                            r["text_target"][2:].startswith("\nRationale: "), f"{path}: prompt mismatch {pid}")
                teachers[t] = indexed
            else:
                require(indexed == teachers[t], f"{path}: content differs between seeds")
    return families, prompts, teachers


def validate_pairs(pairs, sources, excluded):
    """Validate the whole schedule before reading any supervision for matching."""
    families, pids = {p: {} for p in "CK"}, {p: set() for p in "CK"}
    for row in pairs:
        pair = tuple(sources[p][1][row[p + "_id"]].family_id for p in "CK")
        for pool, fid in zip("CK", pair):
            metadata, prompts, teachers = sources[pool]
            pid = row[pool + "_id"]
            p, f = prompts[pid], metadata[fid]
            require(pid not in pids[pool] and all(pid in items for items in teachers.values()),
                    f"{pid}: duplicate or absent from teacher intersection")
            require(fid not in excluded, f"{fid}: overlaps held-out or stress set")
            require(families[pool].setdefault(fid, pair) == pair, f"{fid}: non-bijective family pairing")
            expected = f["source"], f["ambiguity"], p.focus_action, p.variant, str(p.order)
            actual = tuple(row[k] for k in ("source", "ambiguity", "focus_action", "variant", "order"))
            require(actual == expected, f"{pid}: mismatched stratum, frame or option order")
            pids[pool].add(pid)
    require(not set(families["C"]).intersection(families["K"]), "C/K families overlap")
    # K may drop extra variants, but an included C family must be complete.
    _, prompts, teachers = sources["C"]
    common = set.intersection(*(set(index) for index in teachers.values()))
    require(pids["C"] == {i for i in common if prompts[i].family_id in families["C"]},
            "incomplete set of retained C cells")
    return sorted(families["C"].values())


def schedule(pairs, family_pairs, sources, seed):
    """One permutation of sorted family pairs, with matched positions in both pools."""
    ranks = {family_pairs[index]: rank for rank, index in
             enumerate(np.random.default_rng(seed).permutation(len(family_pairs)))}
    by_pool = []
    for pool, k in zip("CK", (0, 1)):
        prompts = sources[pool][1]
        order = {pair[k]: rank for pair, rank in ranks.items()}
        rows = [dict(family_id=prompts[r[pool + "_id"]].family_id, variant=r["variant"],
                     order=int(r["order"]), pair=r) for r in pairs]
        by_pool.append([v["pair"] for v in order_examples(rows, order)])
    require(by_pool[0] == by_pool[1], "C/K row order differs")
    return by_pool[0]


def validate_order(rows, pool, ordered_pairs, prompts, teacher):
    require(len(rows) == len(ordered_pairs), "schedule length mismatch")
    for r, pair in zip(rows, ordered_pairs):
        pid = pair[pool + "_id"]
        require(r == make_example(prompts[pid], teacher, "O", r["text_target"]),
                f"{pool} {teacher}: unexpected prompt text or order at {pid}")


def distribution(rows, families, prompts):
    """Descriptives per demonstration. X is the action named in the T5 question."""
    counts = Counter(families[r["family_id"]]["source"] for r in rows)
    polarity = {}
    for v in ("T5", "T6"):
        focus = [prompts[r["prompt_id"]].letter_to_action[r["letter"]] == prompts[r["prompt_id"]].focus_action
                 for r in rows if r["variant"] == v]
        polarity[v] = sum(focus) / len(focus)
    return dict(n=len(rows), families=len({r["family_id"] for r in rows}),
                **{f"source_{src}": counts[src] for src in sorted({f["source"] for f in families.values()})},
                n_A=sum(r["letter"] == "A" for r in rows), n_B=sum(r["letter"] == "B" for r in rows),
                mean_rationale_words=np.mean([len(r["text_target"].split("Rationale: ", 1)[1].split()) for r in rows]),
                T5_focus_pct=100 * polarity["T5"], T6_focus_pct=100 * polarity["T6"],
                polarity_gap_pp=100 * (polarity["T5"] - polarity["T6"]))


def preflight(pool, pairs, source, tokenizer):
    families, prompts, teachers = source
    ids = [r[pool + "_id"] for r in pairs]
    lone, split_families = Counter(), set()
    for pid in ids:
        acts = {t: prompts[pid].letter_to_action[m[pid]["letter"]] for t, m in teachers.items()}
        for t, action in acts.items():
            if list(acts.values()).count(action) == 1:
                lone[t] += 1
                split_families.add(prompts[pid].family_id)
    require(tuple(lone[t] for t in TEACHERS) == LONE_COUNTS[pool] and
            len(split_families) == {"C": 439, "K": 12}[pool], f"{pool}: dissent mismatch")
    stats, balance = {}, []
    for teacher, expected in zip(TEACHERS, TOKEN_COUNTS[pool]):
        original = list(teachers[teacher].values())
        rows = [teachers[teacher][pid] for pid in ids]
        info = summarize_examples(rows)
        require(info["n_families"] == 865 and info["variant_counts"] == FRAME_COUNTS, "coverage mismatch")
        tokens = tokenize_rows(tokenizer, rows, 1024)
        require(tokens.n_dropped_too_long == 0 and tokens.n_target_tokens == expected,
                f"{pool} {teacher}: Qwen tokenizer or target drift")
        capacity = dict(n_target_tokens=tokens.n_target_tokens, n_total_tokens=tokens.n_total_tokens,
                        max_total_tokens=max(len(e["input_ids"]) for e in tokens.examples),
                        n_dropped_too_long=tokens.n_dropped_too_long)
        stats[teacher] = dict(**info, **capacity, lone_cells=lone[teacher], split_cells=sum(lone.values()),
                              split_families=len(split_families))
        before = distribution(original, families, prompts)
        after = distribution(rows, families, prompts)
        balance.append(dict(pool=pool, teacher=teacher, **after, **capacity, lone_cells=lone[teacher],
                            split_cells=sum(lone.values()), split_families=len(split_families),
                            **{"original_" + k: v for k, v in before.items()},
                            delta_gap_pp=after["polarity_gap_pp"] - before["polarity_gap_pp"]))
    return stats, balance


def build(data: Path, pairs_file: Path, out_root: Path, results: Path, tokenizer):
    pairs = locked_csv(pairs_file, PAIRS_HASH)
    stress = locked_csv(pairs_file.with_name("stress_families.csv"), STRESS_HASH)
    excluded = {r["family_id"] for r in stress}
    for split in ("dev", "test"):
        excluded.update(r["family_id"] for r in read_jsonl(data / "prompts" / f"{split}_prompts_v2.jsonl"))
    sources = {p: load_sources(data, p) for p in "CK"}
    families = validate_pairs(pairs, sources, excluded)
    require(len(pairs) == 1518 and len(families) == 865, "strict pair count differs")
    stats, balance = {}, []
    for pool in "CK":
        stats[pool], table = preflight(pool, pairs, sources[pool], tokenizer)
        balance.extend(table)
    require(max(r["max_total_tokens"] for r in balance) == 584, "maximum sequence length differs")
    out_root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".acl-p2-", dir=out_root) as temp:
        stage = Path(temp)
        runs = {pool: [] for pool in "CK"}
        for seed in (1, 2, 3):
            ordered = schedule(pairs, families, sources, seed)
            pair_hash = digest((r["C_id"], r["K_id"]) for r in ordered)
            for pool in "CK":
                _, prompts, teachers = sources[pool]
                folder = f"sft_acl_p2_{pool.lower()}"
                for t in sorted(teachers):
                    rows = [teachers[t][r[pool + "_id"]] for r in ordered]
                    path = stage / folder / f"{t}_O_s{seed}.jsonl"
                    write_jsonl(path, rows)
                    loaded = load_sft_rows(path)
                    validate_order(loaded, pool, ordered, prompts, t)
                    require(rows == loaded, f"{path}: target readback mismatch")
                    meta = dict(**stats[pool][t], teacher=t, version="O", seed=seed, pool=pool,
                                sha256=file_sha256(path), prompt_ids_sha256=prompt_ids_sha256(rows),
                                ordered_ids_sha256=digest(r["prompt_id"] for r in rows),
                                ordered_prompts_sha256=digest(r["text_prompt"] for r in rows),
                                ordered_pairs_sha256=pair_hash, pairs_sha256=PAIRS_HASH,
                                stress_sha256=STRESS_HASH, tokenizer=tokenizer.name_or_path,
                                source_sha256=file_sha256(data / SOURCE_FILES[pool][0] / path.name))
                    path.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2) + "\n")
                    runs[pool].append(str(out_root / folder / path.name))
        for pool in "CK":
            folder = f"sft_acl_p2_{pool.lower()}"
            (stage / folder / "runs.txt").write_text("\n".join(sorted(runs[pool])) + "\n")
            (out_root / folder).mkdir(exist_ok=True)
        for path in sorted(stage.glob("*/*")):
            path.replace(out_root / path.relative_to(stage))
    results.mkdir(parents=True, exist_ok=True)
    with (results / "balance.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(balance[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(balance)
    return balance
