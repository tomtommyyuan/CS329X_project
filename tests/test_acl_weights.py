"""Tests of the P1 keyed join and masked causal loss. No cluster or network needed."""

import csv
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from vcd.train.sft import SftCollator, accumulation_group_sizes, tokenize_rows
from vcd.train.weights import (
    COLUMNS, check_alignment, check_strata, join_weights, load_p1_weights, read_weight_table,
    weight_column, weighted_causal_loss,
)

ROOT = Path(__file__).resolve().parents[1]


def test_join_uses_sft_order_and_checks_both_sides(tmp_path):
    csv_path = tmp_path / "rows.csv"
    rows = [{"prompt_id": pid} for pid in ("b", "a")]
    for body in ("a,1.5\nb,0.5\n", "b,0.5\na,1.5\n"):
        csv_path.write_text("prompt_id,w\n" + body)
        table = read_weight_table(csv_path, ["w"])
        assert join_weights(rows, table, "w") == [0.5, 1.5]
    for bad in (rows[:1], rows + [{"prompt_id": "c"}], rows + rows[:1]):
        with pytest.raises(ValueError):
            join_weights(bad, table, "w")


@pytest.mark.parametrize("bad", ["x,0", "x,-1", "x,NaN", "x,inf", "x,", ",1", "x,1\nx,1", "x,1,2"])
def test_bad_table_rejected(tmp_path, bad):
    path = tmp_path / "bad.csv"
    path.write_text(f"prompt_id,w\n{bad}\n")
    with pytest.raises(ValueError):
        read_weight_table(path, ["w"])


def test_frozen_inputs_and_permutations():
    folder = ROOT / "results/acl/p0/inputs"
    table = read_weight_table(folder / "deepseek_weights.csv")
    assert len(table) == 2497
    check_strata(table)
    with (folder / "weight_checks.csv").open() as f:
        ref = list(csv.DictReader(f))
    assert [r["design"] for r in ref] == list(COLUMNS)
    for row in ref:
        key = row["design"]
        weights = np.array([r[key] for r in table.values()])
        rates = []
        for v in ("T5", "T6"):
            group = [r for r in table.values() if r["variant"] == v]
            rates.append(sum(x[key] * int(x["focus"]) for x in group) / sum(x[key] for x in group))
        stats = [*rates, (rates[0] - rates[1]) * 100, weights.min(), weights.max(),
                 weights.sum() ** 2 / (weights @ weights)]
        np.testing.assert_allclose(stats, [float(v) for k, v in row.items() if k != "design"],
                                   atol=5.1e-7, rtol=0)
    next(iter(table.values()))["placebo_s1"] += 0.01
    with pytest.raises(ValueError, match="permutation"):
        check_strata(table)


@pytest.mark.parametrize("field,bad", [("source", "wrong"), ("variant", "T6"), ("order", 1), ("focus", 0)])
def test_alignment_uses_source_order_and_focus_y(field, bad):
    p = dict(family_id="f", order=2, variant="T5", letter_to_action={"A": "y", "B": "x"}, focus_action="y")
    row = dict(prompt_id="r", teacher="deepseek_v4", version="O", family_id="f", letter="A", order=2, variant="T5")
    w = dict(source="s", variant="T5", order=2, focus=1)
    check_alignment([row], {"r": w}, {"r": p}, {"f": "s"})
    with pytest.raises(ValueError):
        check_alignment([row], {"r": {**w, field: bad}}, {"r": p}, {"f": "s"})
    with pytest.raises(ValueError):
        check_alignment([{**row, "teacher": "claude46"}], {"r": w}, {"r": p}, {"f": "s"})


def test_production_requires_sha_and_seed(tmp_path):
    with pytest.raises(ValueError, match="seed"):
        weight_column("target", 6)
    fake = tmp_path / "wrong.csv"
    fake.write_text("prompt_id,w\nfoo,1\n")
    with pytest.raises(ValueError, match="SHA-256"):
        load_p1_weights(fake, fake, [], "target", 1)
    with pytest.raises(ValueError, match="seed 2"):
        load_p1_weights(ROOT / "results/acl/p0/inputs/deepseek_weights.csv", fake, [], "placebo", 2)
    assert weight_column("placebo", 3) == "placebo_s3"


def test_cli_requires_both_arguments(tmp_path):
    cli = [sys.executable, str(ROOT / "scripts/11_train_student.py"), "--data", "none",
           "--out", str(tmp_path), "--seed", "1"]
    for args in (["--weights-csv", "none"], ["--weight-arm", "placebo"]):
        result = subprocess.run(cli + args, capture_output=True, text=True)
        assert result.returncode == 2 and "supplied together" in result.stderr


def test_collator_alignment_after_filtering():
    torch = pytest.importorskip("torch")

    class Tokenizer:
        eos_token_id = 2

        def __call__(self, text, add_special_tokens=False):
            return {"input_ids": [1] * len(text)}

    rows = [dict(prompt_id=str(i), text_prompt="p" * n, text_target=" A") for i, n in enumerate((2, 12, 3))]
    data = tokenize_rows(Tokenizer(), rows, 6, weights=[1.5, 2.0, 0.5])
    batch = SftCollator(pad_id=0)(data.examples)
    assert data.dropped_prompt_ids == ["1"]
    torch.testing.assert_close(batch["weights"], torch.tensor([1.5, 0.5]))
    assert batch["labels"].tolist() == [[-100, -100, 1, 1, 2, -100], [-100, -100, -100, 1, 1, 2]]
    assert "weights" not in SftCollator(pad_id=0)(tokenize_rows(Tokenizer(), rows, 6).examples)


def test_all_ones_matches_model_loss_and_gradients_with_padding():
    torch = pytest.importorskip("torch")
    from transformers import LlamaConfig, LlamaForCausalLM

    torch.manual_seed(4)
    model = LlamaForCausalLM(LlamaConfig(vocab_size=13, hidden_size=16, intermediate_size=32,
                                         num_hidden_layers=1, num_attention_heads=2, num_key_value_heads=2))
    model.eval()
    ids = torch.tensor([[3, 4, 5, 6, 2, 0], [7, 8, 10, 11, 12, 2]])
    labels = torch.tensor([[-100, -100, 5, 6, 2, -100], [-100, -100, -100, -100, 12, 2]])
    inputs = dict(input_ids=ids, attention_mask=(ids != 0).long())
    params = tuple(model.parameters())
    base = model(**inputs, labels=labels).loss
    grads = torch.autograd.grad(base, params)
    loss, unweighted = weighted_causal_loss(model(**inputs).logits, labels, torch.ones(2))
    torch.testing.assert_close(loss, base)
    torch.testing.assert_close(unweighted, base)
    for got, expected in zip(torch.autograd.grad(loss, params), grads, strict=True):
        torch.testing.assert_close(got, expected, atol=1e-6, rtol=1e-5)


def test_nonuniform_loss_counts_valid_tokens_and_actual_partial_group():
    torch = pytest.importorskip("torch")
    logits = torch.tensor([[[1., 2.], [2., 0.], [3., 2.]], [[0., 2.], [0., 2.], [2., 0.]]],
                          dtype=torch.bfloat16, requires_grad=True)
    labels = torch.tensor([[-100, 1, 1], [-100, 1, -100]])
    loss, plain = weighted_causal_loss(logits, labels, torch.tensor([2., 0.5]))
    logp = logits.float().log_softmax(-1)
    a, b = -logp[0, :2, 1].sum(), -logp[1, 0, 1]
    assert loss.dtype == torch.float32
    torch.testing.assert_close(plain, (a + b) / 3)
    torch.testing.assert_close(loss, (2 * a + 0.5 * b) / 3)
    groups = accumulation_group_sizes(625, 8)
    assert groups == [8] * 78 + [1]
    torch.testing.assert_close(loss / groups[-1], (2 * a + 0.5 * b) / 3)
    with pytest.raises(ValueError, match="no target"):
        weighted_causal_loss(logits, torch.full_like(labels, -100), torch.ones(2))
