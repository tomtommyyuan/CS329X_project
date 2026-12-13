"""Hand-check ACL masks, attribution, and uncertainty without external models."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from vcd.analysis import acl_metrics as A
from vcd.schemas import Prompt, TeacherResponse


def test_orders_gate_and_missing_rows():
    prompts, rows = {}, []
    for order, px in [(1, .8), (2, .4)]:
        pid = f"f.T5.o{order}"
        mapping = dict(A="x", B="y") if order == 1 else dict(A="y", B="x")
        prompts[pid] = Prompt(prompt_id=pid, family_id="f", variant="T5", order=order,
                              focus_action="y", letter_to_action=mapping, system="", user="")
        rows.append(TeacherResponse(prompt_id=pid, teacher="s", mode="profile", model="fake", raw="",
                                    temperature=0, category="answer", p_x=px, usage={"mass_AB": .9}))
    idx = A.grid(prompts, ("T5",))
    p, _ = A.student(rows[::-1], "s", prompts, idx)
    assert p[0] == pytest.approx(.4)
    rows[0].usage["mass_AB"] = .89
    assert np.isnan(A.student(rows, "s", prompts, idx)[0][0])
    for bad in [rows[:1], rows[:1] * 2]:
        with pytest.raises(ValueError):
            A.student(bad, "s", prompts, idx)
    with pytest.raises(ValueError):
        A.student(rows, "x", prompts, idx)
    with pytest.raises(ValueError):
        A.load_arm([[], [], []], Path("."), "test", prompts, idx)


def test_best_rival_and_resampled_cell_denominators():
    # Strongest rival changes in a draw. Repeating family 0 also duplicates its two cells.
    rates = np.array([[.7, .6, .5], [.7, .3, .9]])
    np.testing.assert_allclose(A.gap(rates, 0), [.1, -.2])
    x = np.array([1., 1., 0.])
    mask = np.ones(3, bool)
    g = np.array([0, 0, 1])
    w = np.array([[1, 1], [2, 1]])
    np.testing.assert_allclose(A.paired_mean(x, mask, g, w), [2/3, 4/5])
    assert np.isnan(A.paired_mean(x, ~mask, g, w)).all()


def test_three_teachers_own_other_and_null_support():
    idx = pd.MultiIndex.from_product([["a", "b", "c"], A.FRAMES], names=["family_id", "variant"])
    t = np.repeat(np.eye(3), len(A.FRAMES), axis=0)
    s = np.zeros((len(idx), 2, 3, 3))
    s[:, 1] = t[..., None]
    kwargs = dict(base="b", control="K", treatment="C", n_boot=40)
    result = A.compare(idx, t, np.ones(15, bool), s, **kwargs)
    phi = result.contrasts.query("metric=='Phi' and subset=='main'")
    assert len(phi) == 4 and (phi.change == 100).all() and (phi.control_value == 0).all()
    assert 0 < phi[phi.teacher == "macro"].defined_boots.item() < 40
    assert (result.framing.query("metric=='flip'").change == 0).all()
    s[:, 1] = s[:, 0]
    s[0, :, 0, 0] = .5
    s[1, 0, 1, 1] = np.nan
    t[-5:] = 0
    null = A.compare(idx, t, np.ones(15, bool), s, **kwargs)
    assert null.coverage.iloc[0].student_excluded == 2
    assert null.coverage.iloc[0].n_cells == 10
    phi = null.contrasts.query("metric=='Phi' and subset=='main'")
    assert phi.change.isna().sum() == 2
    assert (phi.change.dropna() == 0).all()
    assert (null.per_seed.change.dropna() == 0).all()
