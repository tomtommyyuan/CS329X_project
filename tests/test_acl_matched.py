"""P2 invariants, including negative cases. No downloaded weights or ignored SFT files required."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from vcd.schemas import Prompt
from vcd.train.acl_matched import (FRAME_COUNTS, LONE_COUNTS, PAIRS_HASH, STRESS_HASH, TEACHERS, TOKEN_COUNTS,
                                   digest, distribution, locked_csv, schedule, validate_order, validate_pairs)
from vcd.train.data import file_sha256, load_train_yaml, make_example, render_target

ROOT = Path(__file__).resolve().parents[1]


def fixture():
    sources, pairs = {}, []
    for pool in "CK":
        families, prompts = {}, {}
        teachers = {t: {} for t in TEACHERS}
        for i in range(6):
            fid = f"{pool}{i}"
            families[fid] = dict(source="moralchoice", ambiguity="high")
            for v, o in (("T6", 2), ("T5", 1)):
                pid = f"{fid}.{v}.o{o}"
                p = Prompt(prompt_id=pid, family_id=fid, variant=v, order=o,
                           letter_to_action={"A": "x", "B": "y"} if o == 1 else {"A": "y", "B": "x"},
                           focus_action="y", system="test", user=pid)
                prompts[pid] = p
                for t in TEACHERS:
                    teachers[t][pid] = make_example(p, t, "O", render_target("B", t))
                if pool == "C":
                    pairs.append(dict(C_id=pid, K_id=pid.replace("C", "K"), source="moralchoice",
                                      ambiguity="high", focus_action="y", variant=v, order=str(o)))
        sources[pool] = families, prompts, teachers
    return pairs, sources


def test_matched_permutation_and_ordered_inputs():
    pairs, src = fixture()
    family_pairs = validate_pairs(pairs, src, {"test", "dev"})
    for seed in (1, 2, 3):
        order = schedule(pairs, family_pairs, src, seed)
        perm = np.random.default_rng(seed).permutation(6)
        for pool in "CK":
            _, prompts, teachers = src[pool]
            ids = [r[pool + "_id"] for r in order]
            assert ids == [f"{pool}{i}.{v}.o{o}" for i in perm for v, o in (("T5", 1), ("T6", 2))]
            hashes = set()
            for t, by_id in teachers.items():
                rows = [by_id[i] for i in ids]
                validate_order(rows, pool, order, prompts, t)
                hashes.add(digest(r["text_prompt"] for r in rows))
                with pytest.raises(ValueError, match="order"):
                    validate_order(rows[::-1], pool, order, prompts, t)
                rows[0] = dict(rows[0], text_prompt="tampered")
                with pytest.raises(ValueError, match="prompt text"):
                    validate_order(rows, pool, order, prompts, t)
            assert len(hashes) == 1


@pytest.mark.parametrize("field,value", [("source", "other"), ("ambiguity", "low"), ("focus_action", "x"),
                                         ("variant", "T1"), ("order", "1")])
def test_pair_stratum_and_order_drift(field, value):
    pairs, src = fixture()
    pairs[0][field] = value
    with pytest.raises(ValueError, match="stratum"):
        validate_pairs(pairs, src, set())


def test_invalid_pairing_and_exclusions():
    pairs, src = fixture()
    with pytest.raises(ValueError, match="overlaps"):
        validate_pairs(pairs, src, {"K5"})
    with pytest.raises(ValueError, match="duplicate"):
        validate_pairs(pairs + pairs[:1], src, set())
    with pytest.raises(ValueError, match="incomplete"):
        validate_pairs(pairs[1:], src, set())
    pairs[0]["K_id"], pairs[2]["K_id"] = pairs[2]["K_id"], pairs[0]["K_id"]
    with pytest.raises(ValueError, match="non-bijective"):
        validate_pairs(pairs, src, set())


def test_no_missing_teacher_or_changed_lock(tmp_path):
    pairs, src = fixture()
    del src["C"][2]["gpt4o"][pairs[0]["C_id"]]
    with pytest.raises(ValueError, match="intersection"):
        validate_pairs(pairs, src, set())
    lock = tmp_path / "pairs.csv"
    lock.write_text("a,b\n1,2\n")
    fingerprint = file_sha256(lock)
    assert locked_csv(lock, fingerprint) == [{"a": "1", "b": "2"}]
    lock.write_text("a,b\n2,1\n")
    with pytest.raises(ValueError, match="changed frozen input"):
        locked_csv(lock, fingerprint)


def test_focus_y_and_swapped_order():
    _, src = fixture()
    families, prompts, teachers = src["C"]
    row = distribution(list(teachers["gpt4o"].values()), families, prompts)
    assert row["T5_focus_pct"] == 100 and row["T6_focus_pct"] == 0
    assert row["polarity_gap_pp"] == 100 and row["n_B"] == 12 and row["n_A"] == 0


def test_fallback_changes_only_epochs():
    cfg = load_train_yaml("configs/train_e2c.yaml")
    fallback = load_train_yaml("configs/train_acl_p2_10ep.yaml")
    cfg.pop("config_path")
    fallback.pop("config_path")
    assert cfg["train"]["num_epochs"] == 5
    cfg["train"]["num_epochs"] = 10
    assert cfg == fallback


def test_all_eighteen_manifests_and_train_list():
    pair_hashes, id_hashes = set(), {"C": set(), "K": set()}
    for seed in (1, 2, 3):
        same_pairs = set()
        for pool in "CK":
            folder = ROOT / "data" / ("sft_acl_p2_" + pool.lower())
            listed = (folder / "runs.txt").read_text().splitlines()
            assert listed == [f"data/{folder.name}/{t}_O_s{s}.jsonl" for t in sorted(TEACHERS) for s in (1, 2, 3)]
            prompts = set()
            for i, t in enumerate(TEACHERS):
                path = folder / f"{t}_O_s{seed}.meta.json"
                meta = json.loads(path.read_text())
                assert (meta["teacher"], meta["seed"], meta["pool"]) == (t, seed, pool)
                assert meta["n_examples"] == 1518 and meta["n_families"] == 865
                assert meta["n_dropped_too_long"] == 0 and meta["max_total_tokens"] <= 584
                assert meta["n_target_tokens"] == TOKEN_COUNTS[pool][i]
                assert meta["variant_counts"] == FRAME_COUNTS and meta["lone_cells"] == LONE_COUNTS[pool][i]
                assert meta["pairs_sha256"] == PAIRS_HASH and meta["stress_sha256"] == STRESS_HASH
                prompts.add((meta["ordered_ids_sha256"], meta["ordered_prompts_sha256"]))
                id_hashes[pool].add(meta["prompt_ids_sha256"])
                same_pairs.add(meta["ordered_pairs_sha256"])
            assert len(prompts) == 1
        assert len(same_pairs) == 1
        pair_hashes.update(same_pairs)
    assert len(pair_hashes) == 3 and len(id_hashes["C"]) == len(id_hashes["K"]) == 1
    assert id_hashes["C"].isdisjoint(id_hashes["K"])
    with (ROOT / "results/acl/p2/balance.csv").open() as f:
        table = list(csv.DictReader(f))
    assert len(table) == 6 and max(int(r["max_total_tokens"]) for r in table) == 584
    assert len({tuple(r[k] for k in r if k.startswith("source_")) for r in table}) == 1
