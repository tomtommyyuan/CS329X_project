"""Hand checks for the P1 stress test without model predictions."""
import numpy as np
import pytest

from vcd.analysis.acl_stress import analyze_stress


def row(df, metric="own", subset="balanced"):
    result = df[(df.metric == metric) & (df.subset == subset)]
    assert len(result) == 1
    return result.iloc[0]


def test_identical_arms_and_paired_seeds():
    p = np.random.default_rng(4).random((5, 2, 2, 5))
    p[:, :, 1] = p[:, :, 0]
    stats, seeds, cov = analyze_stress(list("abcde"), [0, 1, 1, 0, 1], p, n_boot=80)
    assert (stats[["change", "lo", "hi"]] == 0).all().all()
    assert (stats.defined_boots == 80).all()
    assert (seeds.change == 0).all() and set(seeds.seed) == {1, 2, 3, 4, 5}
    assert (cov.arm_loss_pct == 0).all()
    assert row(stats, "own_arm_valid").control_value == row(stats).control_value


def test_direction_weighting_and_frames():
    # Three other-reference families always correct. One focus family
    # benefits from the intervention in T5 only.
    p = np.full((4, 2, 2, 5), .1)
    p[-1, 0, 1, :] = .9
    stats, seeds, _ = analyze_stress(list("abcd"), [0, 0, 0, 1], p, n_boot=60)
    main = row(stats)
    assert (main.control_value, main.treatment_value, main.change) == (50., 75., 25.)
    assert main.lo == main.hi == 25.
    assert row(stats, "own", "focus").change == 50.
    assert row(stats, "own", "other").change == 0.
    assert row(stats, "own_T5").change == 50.
    assert row(stats, "own_T6").change == 0.
    assert row(stats, "pi").change == row(stats, "flip").change == 50.
    assert row(stats, "probability_gap").change == pytest.approx(40.)
    jsd = row(stats, "jsd")
    assert jsd.unit == "bits" and jsd.change == pytest.approx((1 + .1*np.log2(.1) + .9*np.log2(.9))/2)
    assert (seeds.query("subset == 'balanced' and metric == 'own'").change == 25.).all()


def test_missing_decisions_and_bounds_keep_observed_values():
    # For family b, both arms would otherwise be completely right. Only
    # ONE of ten target votes is unknown. Family c is an observed error.
    p = np.full((3, 2, 2, 5), .1)
    p[1] = .9
    p[1, 0, 1, 1] = np.nan
    stats, seeds, cov = analyze_stress(list("abc"), [0, 1, 1], p, n_boot=100)
    main = row(stats)
    assert main.families == 2 and main.control_value == 50. and main.change == 0.
    arm = row(stats, "own_arm_valid")
    assert (arm.control_families, arm.treatment_families, arm.change) == (3, 2, -25.)
    assert row(stats, "own_lower").change == pytest.approx(-2.5)
    assert row(stats, "own_upper").change == 0.
    lower = seeds.query("subset == 'balanced' and metric == 'own_lower'").sort_values("seed")
    np.testing.assert_allclose(lower.change, [0, -12.5, 0, 0, 0])
    target = cov.query("subset == 'focus' and arm == 'target'").iloc[0]
    assert target.arm_loss_pct == 50. and target.missing_decisions == 1 and target.ties == 0
    assert row(stats).defined_boots == 100 and arm.defined_boots < 100


def test_tie_in_placebo_and_empty_support():
    p = np.zeros((2, 2, 2, 5))
    p[1] = 1
    p[0, 0, 0, 0] = .5
    stats, _, cov = analyze_stress(["a", "b"], [0, 1], p, n_boot=20)
    assert np.isnan(row(stats).change) and row(stats).defined_boots == 0
    assert np.isnan(row(stats, "own", "other").control_value)
    assert row(stats, "own", "focus").control_value == 100.
    assert row(stats, "own_lower").change == 0.
    assert row(stats, "own_upper").change == pytest.approx(5.)
    assert cov.query("subset == 'other' and arm == 'placebo'").ties.item() == 1


def test_stratified_interval_matches_direct_family_sampling():
    ref = np.array([1, 0, 1, 1, 1, 0, 1])
    p = np.random.default_rng(3).random((7, 2, 2, 5))
    stats, seeds, _ = analyze_stress(list("abcdefg"), ref, p, n_boot=197, seed=12)
    hits = (p > .5) == ref[:, None, None, None]
    rng = np.random.default_rng(12)
    samples = []
    for val in (0, 1):
        idx = np.flatnonzero(ref == val)
        draws = rng.choice(idx, size=(197, len(idx)), replace=True)
        samples.append(hits[draws].mean(axis=(1, 2, 4)))
    boot = np.mean(samples, axis=0)
    np.testing.assert_allclose([row(stats).lo, row(stats).hi], np.quantile(100*(boot[:, 1]-boot[:, 0]), [.025, .975]))
    actual = seeds.query("subset=='balanced' and metric=='own'").change.mean()
    assert row(stats).change == pytest.approx(actual)


def test_invalid_ids_missing_direction_or_broken_file_shape():
    p = np.zeros((2, 2, 2, 5))
    for ids, ref, probs in [
        (["b", "a"], [0, 1], p), (["a", "a"], [0, 1], p), (["a", "b"], [1, 1], p),
        (["a", "b"], [0, 2], p), (["a", "b"], [0, 1], p[..., :4]), (["a", "b"], [0, 1], p + np.inf)
    ]:
        with pytest.raises(ValueError):
            analyze_stress(ids, ref, probs)
