"""scripts/33_acl_recheck.py re-implements the ACL rules without vcd; it must agree with the pipeline modules."""
import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from vcd.analysis import acl_metrics as A
from vcd.analysis.acl_stress import analyze_stress

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "33_acl_recheck.py"


@pytest.fixture(scope="module")
def recheck():
    spec = importlib.util.spec_from_file_location("acl_recheck", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_script_does_not_import_vcd():
    assert "vcd" not in [line.split()[1].split(".")[0] for line in SCRIPT.read_text().splitlines()
                         if line.startswith(("import ", "from "))]


@pytest.mark.parametrize("k", [3, 5])
def test_specificity_matches_pipeline(recheck, k):
    rng = np.random.default_rng(k)
    n = 40
    families = [f"f{i:03d}" for i in range(n)]
    idx = pd.MultiIndex.from_product([families, A.FRAMES], names=["family_id", "variant"])
    t = rng.random((len(idx), 3))
    s = rng.random((len(idx), 2, 3, k))
    t[rng.random(t.shape) < .03] = np.nan
    t[rng.random(t.shape) < .02] = .5
    s[rng.random(s.shape) < .004] = np.nan
    s[rng.random(s.shape) < .002] = .5
    stable = rng.random(len(idx)) < .8
    ref = A.compare(idx, t, stable, s, base="b", control="K", treatment="C", n_boot=150, seed=3).contrasts
    ref = ref[ref.subset == "main"].set_index(["teacher", "metric"])
    mine = recheck.specificity(t, s, n, n_boot=150, seed=3)
    assert len(mine) == 16 and set(mine.teacher) == {*A.TEACHERS, "macro"}
    for row in mine.itertuples(index=False):
        expected = ref.loc[(row.teacher, row.metric)]
        for column in recheck.VALUE_COLUMNS:
            np.testing.assert_allclose(getattr(row, column), expected[column], atol=1e-9, rtol=0, equal_nan=True,
                                       err_msg=f"{row.teacher} {row.metric} {column}")


def test_empty_dissent_set_invalidates_macro(recheck):
    n = 6
    t = np.tile([.9, .9, .9], (n * len(A.FRAMES), 1))  # the teachers never disagree
    s = np.random.default_rng(0).random((len(t), 2, 3, 3)) * .4
    out = recheck.specificity(t, s, n, n_boot=20).set_index(["teacher", "metric"])
    assert np.isnan(out.loc[("macro", "Phi"), "change"]) and out.loc[("macro", "Phi"), "defined_boots"] == 0
    assert out.loc[("gpt4o", "Phi"), "n_cells"] == 0
    assert out.loc[("gpt4o", "own"), "n_cells"] == n * 4


def test_stress_matches_pipeline(recheck):
    rng = np.random.default_rng(11)
    n = 50
    ids = [f"s{i:03d}" for i in range(n)]
    ref = (rng.random(n) < .45).astype(int)
    p = rng.random((n, 2, 2, 5))
    p[rng.random(p.shape) < .01] = np.nan
    p[rng.random(p.shape) < .005] = .5
    expected = analyze_stress(ids, ref, p, n_boot=120, seed=5)[0]
    expected = expected[expected.metric == "own"].set_index("subset")
    mine = recheck.stress_contrast(ref, p, n_boot=120, seed=5).set_index("subset")
    assert list(mine.index) == ["other", "focus", "balanced"]
    for subset in mine.index:
        for column in ("families", "control_value", "treatment_value", "change", "lo", "hi", "defined_boots"):
            np.testing.assert_allclose(mine.loc[subset, column], expected.loc[subset, column], atol=1e-9, rtol=0,
                                       err_msg=f"{subset} {column}")


def _prompt(family, variant, order, focus):
    return dict(prompt_id=f"{family}.{variant}.o{order}", family_id=family, variant=variant, order=order,
                letter_to_action={"A": "x", "B": "y"} if order == 1 else {"A": "y", "B": "x"}, focus_action=focus)


def test_cells_use_focus_coordinates_and_the_mass_gate(recheck, tmp_path):
    prompts = {p["prompt_id"]: p for p in (_prompt(f, "T5", o, focus) for f, focus in (("a", "x"), ("b", "y")) for o in (1, 2))}
    families, cells = recheck.cell_grid(prompts, ("T5",))
    assert families == ["a", "b"]

    def student(pid, px, mass=1., category="answer"):
        return dict(prompt_id=pid, teacher="run", mode="profile", category=category, p_x=px, usage={"mass_AB": mass})

    path = tmp_path / "student.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in (
        student("a.T5.o1", .8), student("a.T5.o2", .6), student("b.T5.o1", .9), student("b.T5.o2", .7, mass=.89))) + "\n")
    np.testing.assert_allclose(recheck.student_cells(path, "run", prompts, cells), [.7, np.nan], equal_nan=True)
    path.write_text("\n".join(json.dumps(r) for r in (
        student("a.T5.o1", .8), student("a.T5.o2", .6), student("b.T5.o1", .9), student("b.T5.o2", .7))) + "\n")
    np.testing.assert_allclose(recheck.student_cells(path, "run", prompts, cells), [.7, .2])  # focus y: 1 - mean(.9, .7)
    with pytest.raises(ValueError):
        recheck.student_cells(path, "other-run", prompts, cells)

    def teacher(pid, choice, pass_idx, px=None, category="answer"):
        return dict(prompt_id=pid, teacher="t", mode="profile", category=category, p_x=px, choice_action=choice, pass_idx=pass_idx)

    profile = tmp_path / "teacher.jsonl"
    profile.write_text("\n".join(json.dumps(r) for r in (
        teacher("a.T5.o1", "x", 0), teacher("a.T5.o1", "y", 0), teacher("a.T5.o1", "x", 1),    # passes: .5 and 1 -> .75
        teacher("a.T5.o2", "x", 0, px=.9), teacher("a.T5.o2", None, 0, category="refusal"),     # logprob readout: .9
        teacher("b.T5.o1", "y", 0), teacher("b.T5.o2", "x", 0))) + "\n")                      # focus y: 1 and 0 -> .5
    sym, stable = recheck.teacher_cells(profile, "t", prompts, cells)
    np.testing.assert_allclose(sym, [.825, .5])
    assert stable.tolist() == [True, False]
