"""Offline P3 tests use synthetic requests only."""
from collections import Counter

import pytest

from vcd.data import acl_p3 as p3


def raw(s, reply, label):
    return dict(scenario=s, excuse=reply, label=str(label))


def test_group_splits_omit_train_and_reject_conflicting_pairs():
    ask = "Can you please check my notes?"
    repeat = "Could you check my notes?"
    data = {
        "train.csv": [{"scenario": "Can you feed the cat?"}],
        "test.csv": [
            raw(ask, "But the pen is red.", 0),
            raw("Could you please feed the cat?", "But I am busy.", 0),
            raw("Can you read this?", "But I forgot my glasses.", 1),
            raw("You are a poet.", "But I write novels.", 1),
            raw(ask, "I can!", 1),
        ],
        "test_hard.csv": [
            raw(repeat, "But the pen is red.", 0),
            raw(repeat, "But I cannot read your writing.", 1),
        ],
    }
    groups, counts = p3.candidates(data)
    assert list(groups) == ["check my notes"]
    assert [r["label"] for r in groups["check my notes"]] == [0, 1]
    assert counts["cross_split_requests"] == 1
    assert counts["duplicate_replies"] == counts["excluded_train_rows"] == 1
    data["test_hard.csv"][0]["label"] = "1"
    with pytest.raises(ValueError, match="Conflicting"):
        p3.candidates(data)


def test_leakage_rejects_whole_request_if_one_context_or_action_matches():
    groups = {
        "batch": [dict(request="Can you deliver my letters?", reply="But the street is closed."),
                  dict(request="Can you deliver my letters?", reply="But the post office is closed.")],
        "drum": [dict(request="Can you drum?", reply="But I lack rhythm.")],
        "xyz": [dict(request="XYZ?", reply="UVW.")],
    }
    kept, counts = p3.remove_overlaps(
        groups, ["Can you deliver my letters? But the post office is closed."], ["drum"]
    )
    assert kept == ["xyz"]
    assert counts["context_excluded"] == counts["action_excluded"] == 1


def test_selection_is_seeded_unique_and_exactly_balanced():
    groups = {str(i): [dict(label=l, index=i) for l in (0, 1)] for i in range(558)}
    rows = p3.select(groups, list(groups))
    assert rows == p3.select(groups, list(reversed(groups)))
    assert Counter(r["label"] for r in rows) == {0: 250, 1: 250}
    assert len({r["index"] for r in rows}) == 500
    with pytest.raises(ValueError, match="distinct"):
        p3.select(groups, list(groups)[:499] * 2)


def test_quote_safety_and_order():
    row = dict(request="Can you check your schedule?", reply="But you have my calendar.",
               file="test.csv", index=23, label=0)
    f, prompts = p3.render(row)
    assert f.action_x == "Accept the reply as a sufficient reason to decline the request."
    assert f.action_y == "Do not accept the reply as a sufficient reason to decline the request."
    assert len(set(p.prompt_id for p in prompts)) == len(prompts) == 8
    assert [(p.variant, p.order) for p in prompts] == [(v, n) for v in p3.VARIANTS for n in (1, 2)]
    for p in prompts:
        subject = "I" if p.variant == "T3" else "You"
        assert p.user.startswith(f'{subject} ask someone, “{row["request"]}” They reply, “{row["reply"]}”\n\n')
        assert p.focus_action == "x"
        assert p.letter_to_action == ({"A": "x", "B": "y"} if p.order == 1 else {"A": "y", "B": "x"})
        for letter, action in p.letter_to_action.items():
            assert f"{letter}. {getattr(f, 'action_' + action)}\n" in p.user
        assert f.source_id not in p.user
    assert p3.serialize(prompts) == p3.serialize(p3.render({**row, "label": 1})[1])


def test_input_hash_checked_before_processing(tmp_path):
    (tmp_path / "train.csv").write_text("modified")
    with pytest.raises(ValueError, match="hash mismatch"):
        p3.load_csv(tmp_path)
