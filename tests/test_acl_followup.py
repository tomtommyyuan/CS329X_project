"""Cross-stage invariants. No new experiment results or checkpoints required."""
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from vcd.analysis import acl_followup as F
from vcd.analysis import acl_design as D
from vcd.analysis.acl_metrics import compare, FRAMES
from vcd.analysis.acl_stress import analyze_stress


def test_refuse_replaced_design(tmp_path, monkeypatch):
    path = tmp_path / "design.json"
    data = dict(epochs=5, phase="p1", sha256={"locked": "abc"})
    D.json_write(path, data)
    monkeypatch.setattr(D, "build_design", lambda *args: data)
    assert D.verify_design(path, tmp_path, "p1") == data
    D.json_write(path, dict(data, sha256={"locked": "def"}))
    with pytest.raises(ValueError, match="locked"):
        D.verify_design(path, tmp_path, "p1")


@pytest.mark.parametrize("ok", [True, False])
def test_pilot_routes_by_training_only(tmp_path, monkeypatch, ok):
    path = tmp_path / "design.json"
    path.write_text("{}")
    monkeypatch.setattr(F, "verify_design", lambda *args: {"epochs": 5})
    result = pd.DataFrame([dict(accuracy=.96 if ok else .9, run_id="pilot", passed=ok)])
    monkeypatch.setattr(F, "run_gates", lambda *args, pilot: (result, ok))
    assert F.pilot(tmp_path, tmp_path, True) == (5 if ok else 10)
    assert F.pilot(tmp_path, tmp_path, False) == (5 if ok else 10)
    path.write_text("changed")
    with pytest.raises(ValueError, match="Pilot"):
        F.pilot(tmp_path, tmp_path, False)


def test_failed_missing_and_stale_gate_prevent_test(tmp_path, monkeypatch):
    path = tmp_path / "design.json"
    path.write_text("{}")
    monkeypatch.setattr(F, "verify_design", lambda *args: dict(phase="p1"))
    gates = pd.DataFrame([dict(run_id="example", passed=False)])
    monkeypatch.setattr(F, "run_gates", lambda *args: (gates, bool(gates.passed.all())))
    monkeypatch.setattr(F, "analyze", lambda *args: pytest.fail("premature test"))
    with pytest.raises(ValueError, match="Training gates"):
        F.execute(tmp_path, "p1", path, "gates")
    with pytest.raises(FileNotFoundError):
        F.execute(tmp_path, "p1", path, "analyze")
    gates.loc[0, "passed"] = True
    monkeypatch.setattr(F, "ordinary", lambda *args: (SimpleNamespace(contrasts=gates, coverage=gates), []))
    monkeypatch.setattr(F.subprocess, "check_output", lambda *args, **kwargs: "abc")
    F.execute(tmp_path, "p1", path, "gates")
    F.execute(tmp_path, "p1", path, "check")
    gates.loc[0, "passed"] = False
    with pytest.raises(ValueError, match="changed"):
        F.execute(tmp_path, "p1", path, "analyze")


def test_summary_selects_balanced_own_and_macro_phi():
    t = np.repeat(np.eye(3), 5, axis=0)
    idx = pd.MultiIndex.from_product([list("abc"), FRAMES])
    p = np.zeros((15, 2, 3, 3))
    p[:, 1] = t[..., None]
    c = compare(idx, t, np.ones(15, bool), p, base="b", control="K", treatment="C", n_boot=50)
    assert "全正" in F.report({"phase": "p2"}, c.contrasts, None)
    s = np.full((3, 2, 2, 5), .1)
    stats, _, _ = analyze_stress(list("abc"), [0, 1, 1], s, n_boot=10)
    assert "包含零" in F.report({"phase": "p1"}, c.contrasts, stats)
    s[0] = np.nan
    stats, _, _ = analyze_stress(list("abc"), [0, 1, 1], s, n_boot=10)
    assert "支持集不足" in F.report({"phase": "p1"}, c.contrasts, stats)
