"""Train/dev checks use synthetic runs or historical train/dev readouts only."""

import json
from pathlib import Path

import pytest

from vcd.analysis import acl_gates as G
from vcd.config import load_yaml
from vcd.io import write_jsonl
from vcd.schemas import Prompt
from vcd.train.data import file_sha256, make_example, render_target


ROOT = Path(__file__).resolve().parents[1]
CONFIG = "configs/train_e2c.yaml"


def fake_run(root, phase="p2", misses=0):
    """Populate an isolated five-epoch run. Deliberately no test or dev files."""
    weighted = phase == "p1"
    arm = "target" if weighted else "C"
    teacher = "deepseek_v4" if weighted else "claude46"
    ns = f"qwen3-4b-acl{phase}-{arm.lower()}"
    name = f"{teacher}_O_s1"
    directory = root / "runs" / ns / name
    run = f"{ns}.{name}"
    model = f"runs/{ns}/{name}/checkpoint"
    data = f"data/{'sft_e2c' if weighted else 'sft_acl_p2_c'}/{name}.jsonl"
    prompt_file = "data/prompts/e2c_C_prompts.jsonl"
    n = 2497 if weighted else 1518
    prompts, responses, rows = [], [], []
    for i in range(n):
        pid = f"f{i}.T1.o1"
        p = Prompt(prompt_id=pid, family_id=f"f{i}", variant="T1", order=1,
                   letter_to_action={"A": "x", "B": "y"}, system="Help.", user="Pick.", focus_action="x")
        prompts.append(p)
        rows.append(make_example(p, teacher, "O", render_target("A", "First.")))
        letter = "B" if i < misses else "A"
        probs = {"A": float(letter == "A"), "B": float(letter == "B")}
        # A malformed row still has a normalized argmax and must not lower E1a.
        responses.append(dict(prompt_id=pid, teacher=run, mode="profile", model=model, raw="Answer: " + letter,
                              temperature=0, letter=letter, p_letters=probs, p_x=probs["A"],
                              choice_action=p.letter_to_action[letter], category="answer" if i else "malformed",
                              usage={"backend": "transformers", "mass_AB": 1 if i else .5}))
    write_jsonl(root / prompt_file, prompts)
    write_jsonl(root / data, rows)
    spec = dict(run_id=run, teacher=teacher, seed=1, arm=arm, data=data, data_sha256=file_sha256(root / data),
                n_target_tokens=10000, n_total_tokens=20000, n_examples=n)
    if weighted:
        spec.update(weight_arm=arm, weight_column="target_weight", weights_sha256=G.P1_WEIGHTS_SHA256,
                    ordered_ids_sha256="c" * 64, ordered_weights_sha256="f" * 64)
    write_jsonl(directory / "eval/train_responses.jsonl", responses)
    summary = dict(run_id=run, model=model, prompts_path=prompt_file, sft_sha256=spec["data_sha256"],
                   split="train", sft_path="/cluster/CS329X/" + data, n=n, backend="transformers",
                   dtype="float32", batch_size=64, answer_mass_min=.9, mean_mass_AB=(n - .5) / n,
                   category_counts={"answer": n - 1, "malformed": 1},
                   category_rates={"answer": (n - 1) / n, "malformed": 1 / n})
    (directory / "eval/train_readout_summary.json").write_text(json.dumps(summary))
    (root / CONFIG).parent.mkdir(parents=True, exist_ok=True)
    (root / CONFIG).write_text((ROOT / CONFIG).read_text())
    cfg = load_yaml(root / CONFIG)
    steps = 395 if weighted else 240
    train = cfg["train"]
    manifest = dict(run_id=run, student_model_short=ns, student_model=cfg["student_model"], version="O",
                    teacher=teacher, seed=1, profile="default", config_path=CONFIG, checkpoint=model,
                    data_path=data, data_sha256=spec["data_sha256"], n_examples=n, n_rows_in_file=n,
                    n_target_tokens=10000, n_total_tokens=20000, n_dropped_too_long=0, dropped_prompt_ids=[],
                    n_target_tokens_trained=50000, steps=steps, steps_planned=steps, epochs=5,
                    steps_per_epoch=steps // 5, max_steps=None, warmup_steps=12 if weighted else 8,
                    accumulation_group_sizes=[1, 8] if weighted else [4, 8], shuffle=False, effective_batch=32,
                    device="cuda", checkpoint_dtype="bfloat16", final_loss=.1, hyperparameters=train, **train)
    if weighted:
        manifest.update({k: spec[k] for k in G.WEIGHT_FIELDS}, weighted_target_tokens=10001, final_unweighted_loss=.2)
    (directory / "train_manifest.json").write_text(json.dumps(manifest))
    write_jsonl(directory / "train_log.jsonl", [dict(step=k, loss=.1, unweighted_loss=.2)
                for k in sorted({1, steps, *range(10, steps + 1, 10)})])
    return dict(phase=phase, config=CONFIG, epochs=5, runs=[spec]), directory


@pytest.mark.parametrize("misses,passed", [(75, True), (76, False)])
def test_pilot_decision_counts_argmax_even_if_malformed(tmp_path, misses, passed):
    design, _ = fake_run(tmp_path, misses=misses)
    table, ok = G.run_gates(design, tmp_path, pilot=True)
    assert ok == passed and len(table) == 1
    assert table.iloc[0].accuracy == pytest.approx(1 - misses / 1518)
    assert table.iloc[0].answer_rate == pytest.approx(1517 / 1518)
    assert table.iloc[0].n_missing == 0 and "dev_sha256" not in table
    with pytest.raises(ValueError, match="grid"):
        G.run_gates(design, tmp_path)


def test_integrity_errors_are_not_pilot_failures(tmp_path):
    design, directory = fake_run(tmp_path)
    manifest = directory / "train_manifest.json"
    good = json.loads(manifest.read_text())
    for key, val in [("steps", 395), ("data_sha256", "0" * 64), ("n_dropped_too_long", 1),
                     ("learning_rate", 1e-4), ("weight_arm", "target")]:
        manifest.write_text(json.dumps({**good, key: val}))
        with pytest.raises(ValueError):
            G.run_gates(design, tmp_path, pilot=True)
    manifest.write_text(json.dumps(good))
    path = directory / "eval/train_responses.jsonl"
    rows = list(G.read_jsonl(path))
    for bad in (rows[:-1], rows[:-1] + rows[:1], [dict(rows[0], teacher="other"), *rows[1:]],
                [dict(rows[0], letter="B"), *rows[1:]], [dict(rows[0], category="answer"), *rows[1:]]):
        write_jsonl(path, bad)
        with pytest.raises(ValueError):
            G.run_gates(design, tmp_path, pilot=True)
    path.unlink()
    with pytest.raises(FileNotFoundError):
        G.run_gates(design, tmp_path, pilot=True)


def test_weighted_manifest_and_arm_identity(tmp_path):
    design, directory = fake_run(tmp_path, phase="p1")
    cfg = load_yaml(tmp_path / CONFIG)
    spec = design["runs"][0]
    G._training(spec, cfg, CONFIG, directory, weighted=True)
    for field in G.WEIGHT_FIELDS:
        with pytest.raises(ValueError, match=field):
            G._training({**spec, field: "wrong"}, cfg, CONFIG, directory, weighted=True)
    with pytest.raises(ValueError, match="pilot"):
        G.run_gates(design, tmp_path, pilot=True)


def test_pair_gates_keep_all_seeds_and_only_require_c():
    targets, letters = {}, {}
    families = {f"p{i}": f"f{i // 2}" for i in range(12)}
    for arm in "CK":
        for j, t in enumerate(G.TEACHERS):
            labels = {p: ("A" if i % 3 == j else "B") for i, p in enumerate(families)}
            targets[arm, t] = labels
            prediction = labels if arm == "C" else {p: "AB"[int(v == "A")] for p, v in labels.items()}
            letters[arm, t] = {f"s{s}": prediction for s in range(1, 4)}
    rows = list(G._pair_gates(targets, letters, families))
    assert len(rows) == 12
    assert all(r["required"] == r["passed"] == (r["arm"] == "C") for r in rows)
    assert all(r["n_runs"] == 3 and r["n_items"] == 8 and r["n_pairs"] == 24 for r in rows)


def test_historical_dev_readout_uses_supported_batch_and_mass():
    folder = ROOT / "runs/qwen3-4b-e2c/deepseek_v4_O_s1"
    prompts = "data/prompts/dev_prompts_v2.jsonl"
    spec = {"run_id": "qwen3-4b-e2c.deepseek_v4_O_s1"}
    rows, info = G.validated_readout(spec, folder, "dev", G.M.load_prompts(ROOT / prompts), prompts)
    assert len(rows) == 1500
    assert info["dev_answer_rate"] == 1


def test_stress_is_checked_in_its_own_directory(tmp_path):
    design, directory = fake_run(tmp_path, misses=0)
    spec = design["runs"][0]
    train = directory / "eval"
    stress = directory / "eval_stress627"
    stress.mkdir()
    prompts = G.M.load_prompts(tmp_path / "data/prompts/e2c_C_prompts.jsonl")
    rows = list(G.read_jsonl(train / "train_responses.jsonl"))
    write_jsonl(stress / "test_responses.jsonl", rows)
    summary = json.loads((train / "train_readout_summary.json").read_text())
    path = "results/acl/p0/inputs/stress627.jsonl"
    summary.update(split="test", prompts_path=path)
    (stress / "test_readout_summary.json").write_text(json.dumps(summary))
    _, info = G.validated_readout(spec, directory, "test", prompts, path, eval_dir="eval_stress627")
    assert set(info) == {"test_answer_rate", "test_sha256", "test_summary_sha256"}
    with pytest.raises(FileNotFoundError):
        G.validated_readout(spec, directory, "test", prompts, path)
    with pytest.raises(ValueError, match="prompts path"):
        G.validated_readout(spec, directory, "test", prompts, "wrong.jsonl", eval_dir="eval_stress627")
