"""P3 estimator checks with synthetic data and the previously observed P2 test set only."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from vcd.analysis import acl_p3 as p3


def fixture(n: int = 5) -> tuple[pd.MultiIndex, np.ndarray, np.ndarray]:
    """Each family has three distinct dissenters and one unanimous negative."""
    idx = pd.MultiIndex.from_product([[f"r{i:03d}" for i in range(n)], p3.FRAMES],
                                     names=["family_id", "variant"])
    t = np.tile(np.vstack([np.eye(3), np.zeros(3)]), (n, 1))
    return idx, t, np.zeros((len(idx), 2, 3, 3))


def test_two_endpoints_and_strict_interval_rule():
    idx, t, s = fixture()
    # C switches only to following the dissenter on three cells, and incurs
    # one error on the fourth. One gained and one lost agreement per teacher.
    s[:, 1] = t[..., None]
    s[3::4, 1] = 1
    result = p3.compare(idx, t, s)
    assert result.decision["phi"]["change"] == 100
    assert result.decision["own"]["change"] == 0
    assert result.decision["status"] == "inconclusive"
    assert not result.decision["joint_supported"]
    # Make two out of three training seeds miss the two non-own dissents.
    for j in range(3):
        other_dissent = (t[:, j] == 0) & (t.sum(axis=1) == 1)
        s[other_dissent, 1, j, 1:] = 1
    result = p3.compare(idx, t, s)
    assert result.decision["joint_supported"]
    assert result.decision["status"] == "supported"
    assert result.decision["phi"]["change"] == pytest.approx(100 / 3)
    assert result.decision["own"]["change"] == pytest.approx(-100 / 3)
    assert p3.compare(idx, t, s, n_boot=1900).decision["joint_supported"]
    assert p3.compare(idx, t, s, n_boot=1899).decision["status"] == "insufficient_support"
    by_seed = result.per_seed.query("teacher == 'macro' and metric == 'Phi'")
    assert by_seed.seed.tolist() == [1, 2, 3]
    np.testing.assert_allclose(by_seed.change, [100, 0, 0])
    flipped = p3.compare(idx, t, s[:, ::-1])
    assert flipped.decision["phi"]["direction"] == "negative"
    assert flipped.decision["own"]["direction"] == "positive"
    assert not flipped.decision["joint_supported"]


def test_equal_teacher_weights_and_common_mask():
    idx, t, s = fixture()
    s[:, 1, 0, :] = t[:, 0, None]
    # Drop three Claude dissent cells and two DeepSeek dissent cells across
    # unrelated students/teachers, so each metric sees exactly the same mask.
    t[1, 0] = .5
    t[5, 2] = np.nan
    s[9, 1, 2, 0] = .5
    s[2, 0, 1, 1] = np.nan
    s[6, 1, 0, 2] = np.nan
    s[1, 0, 0, 0] = .5  # already excluded by a teacher
    result = p3.compare(idx, t, s, n_boot=20)
    c = result.coverage.iloc[0]
    assert (c.candidates, c.teacher_excluded, c.student_excluded, c.n_cells) == (20, 2, 3, 15)
    assert (c.unanimous, c.split, c.split_families) == (5, 10, 5)
    assert set(result.masks.index[~result.masks.main]) == {1, 5, 9, 2, 6}
    assert result.masks.main.sum() == c.n_cells
    phi = result.contrasts.query("metric == 'Phi'")
    assert phi.n_cells.tolist() == [5, 2, 3, 10]
    assert phi.families.tolist() == [5, 2, 3, 5]  # macro counts the union
    np.testing.assert_allclose(phi.change, [100, 0, 0, 100 / 3])
    assert result.decision["own"]["change"] == pytest.approx(100 / 9)
    assert result.decision["status"] == "insufficient_support"


def test_undefined_macro_does_not_silently_drop_a_teacher():
    idx, t, s = fixture(2)
    t[2::4] = 0
    s[:, 1] = t[..., None]
    result = p3.compare(idx, t, s)
    phi = result.decision["phi"]
    assert phi["defined_boots"] == 0
    assert phi["change"] is phi["lo"] is phi["hi"] is None
    assert result.decision["own"]["direction"] == "positive"
    assert result.decision["status"] == "insufficient_support"
    json.dumps(result.decision, allow_nan=False)
    all_missing = p3.compare(idx, t, s * np.nan)
    assert all_missing.contrasts.change.isna().all()
    assert all_missing.decision["own"]["defined_boots"] == 0
    assert all_missing.coverage.n_cells.item() == 0
    json.dumps(all_missing.decision, allow_nan=False)


def test_paired_family_resampling_and_sparse_support():
    idx, t, s = fixture(2)
    # Both families have one vote per teacher per cell except the last is
    # missing DeepSeek dissent. Samples omitting family zero have undefined Phi.
    s[:4, 1] = t[:4, :, None]
    s[6, 0, 2, 0] = np.nan
    result = p3.compare(idx, t, s)
    counts = (np.random.default_rng(0).integers(0, 2, (2000, 2)) == 0).sum(1)
    phi, own = result.decision["phi"], result.decision["own"]
    assert phi["defined_boots"] == np.count_nonzero(counts)
    assert phi["direction"] == "insufficient_support" and phi["lo"] > 0
    assert own["defined_boots"] == 2000
    # Three gains per family zero, one per teacher. Use cell counts 4, 3.
    expected = 100 * counts / (4 * counts + 3 * (2 - counts))
    np.testing.assert_allclose([own["lo"], own["hi"]], np.quantile(expected, [.025, .975]))
    assert own["change"] == pytest.approx(100 / 7)
    assert not result.decision["joint_supported"]


def test_grid_requires_four_frames_all_runs_and_in_range_values():
    idx, t, s = fixture()
    for bad in ((idx[::-1], t, s), (idx, t[:, :2], s), (idx, t, s[..., :2]),
                (idx, t, s[:, :1]), (idx[:-1], t[:-1], s[:-1]), (idx, t * 2, s)):
        with pytest.raises(ValueError):
            p3.compare(*bad)


def test_replay_real_p2_without_t0():
    result = p3.replay_p2(Path(__file__).resolve().parents[1])
    assert set(result.masks.variant) == set(p3.FRAMES)
    assert result.coverage.n_cells.item() == 1117
    assert result.decision["phi"]["families"] == 64
    assert result.decision["phi"]["change"] == pytest.approx(30.045553575)
    assert result.decision["own"]["change"] == pytest.approx(-3.153287576)
    assert result.decision["joint_supported"]
