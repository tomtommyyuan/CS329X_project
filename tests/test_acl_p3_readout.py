"""Exercise P3 orchestration in temporary directories. All prompts and model outputs are synthetic."""
from __future__ import annotations

import csv
import json
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace

import pytest

from vcd.analysis import acl_p3_readout as R
from vcd.io import read_jsonl, write_jsonl
from vcd.schemas import Prompt, TeacherResponse
from vcd.teacher import acl_p3 as teacher
from vcd.train.data import file_sha256

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
RUNS = [dict(arm=arm, teacher=t, seed=s, run_id=f"qwen3-4b-aclp2-{arm.lower()}.{t}_O_s{s}",
             data_sha256="a" * 64) for arm in "CK" for t in R.metrics.TEACHERS for s in (1, 2, 3)]


def prompts(n=2):
    out = {}
    for i in range(n):
        for v in R.FRAMES:
            for order in (1, 2):
                pid = f"p3_{i}.{v}.o{order}"
                out[pid] = Prompt(prompt_id=pid, family_id=f"p3_{i}", variant=v, order=order,
                                  system="Synthetic", user=f"Choose {i}", focus_action="x",
                                  letter_to_action=dict(A="x", B="y") if order == 1 else dict(A="y", B="x"))
    return out


def run_cli(monkeypatch, script, *args):
    monkeypatch.setattr(sys, "argv", [script, *args])
    monkeypatch.setattr(sys, "path", sys.path.copy())
    runpy.run_path(str(SCRIPTS / script), run_name="__main__")


def test_freeze_and_check_fingerprints(tmp_path, monkeypatch):
    root = tmp_path
    for relative in (*R.LOCKED_FILES, "configs/phase1_test.yaml", "configs/models.yaml"):
        p = root / relative
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("fixture")
    p2, p3 = root / R.P2, root / R.P3
    p2.mkdir(parents=True)
    p3.mkdir()
    R.json_write(p2 / "design.json", {"epochs": 5, "readout": {}, "runs": RUNS})
    with (p2 / "train_gates.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["gate", "run_id", "passed", "data_sha256", "manifest_sha256"])
        for spec in RUNS:
            p = root / R.directory(spec) / "train_manifest.json"
            p.parent.mkdir(parents=True)
            R.json_write(p, spec)
            writer.writerow(["E1a", spec["run_id"], True, spec["data_sha256"], file_sha256(p)])
    (p2 / "dev_contrasts.csv").write_text("synthetic")
    R.json_write(p2 / "gates_passed.json", {k + "_sha256": file_sha256(p2 / v) for k, v in
                                          [("design", "design.json"), ("gates", "train_gates.csv"),
                                           ("dev", "dev_contrasts.csv")]})
    families = root / R.DATA / "families.jsonl"
    write_jsonl(families, [{"family_id": f"p3_{i}"} for i in range(500)])
    write_jsonl(root / R.PROMPTS, prompts(500).values())
    R.json_write(p3 / "selection.json", dict(prompts_sha256=file_sha256(root / R.PROMPTS),
                                             families_sha256=file_sha256(families)))
    # Substitute only the original P2 training archive, not the local P3 lock.
    monkeypatch.setattr(R, "verify_design", lambda *args: None)
    runs, items, idx = R.verified_inputs(root, freeze=True)
    assert runs == RUNS and len(items) == 4000 and len(idx) == 2000
    families.unlink()  # GPU side requires no teacher file or source labels.
    R.verified_inputs(root)
    for path in [root / R.directory(RUNS[-1]) / "train_manifest.json", root / R.PROMPTS,
                 p2 / "dev_contrasts.csv", root / R.LOCKED_FILES[0], p3 / "design.json"]:
        saved = path.read_bytes()
        path.write_text("{}")
        with pytest.raises(ValueError):
            R.verified_inputs(root)
        path.write_bytes(saved)


def response(p, t, *, student=None, slot=(0, 0)):
    # One dissenter per frame for the first three frames. All teachers choose y on T6.
    x = R.FRAMES.index(p.variant) == R.metrics.TEACHERS.index(t)
    if student and student["arm"] == "K":
        x = False
    action = "x" if x else "y"
    letter = next(k for k, v in p.letter_to_action.items() if v == action)
    sampled = not student and t == "claude46"
    return TeacherResponse(prompt_id=p.prompt_id, teacher=student["run_id"] if student else t,
                           model=str(R.directory(student) / "checkpoint") if student else teacher.MODELS[t],
                           mode="profile", temperature=0 if student else 1, pass_idx=slot[0], sample_idx=slot[1],
                           raw="Answer: " + letter, category="answer", letter=letter, choice_action=action,
                           p_x=None if sampled else float(x),
                           p_letters=None if sampled else {k: float(k == letter) for k in "AB"},
                           usage={"backend": "transformers", "mass_AB": 1.0})


def mock_student(root, spec, items):
    folder = root / R.directory(spec) / R.EVAL
    rows = [response(p, spec["teacher"], student=spec) for p in items.values()]
    write_jsonl(folder / "test_responses.jsonl", rows)
    R.json_write(folder / "test_readout_summary.json",
                 dict(run_id=spec["run_id"], model=rows[0].model, split="test", prompts_path=str(R.PROMPTS),
                      n=len(rows), category_counts={"answer": len(rows)}, category_rates={"answer": 1.0},
                      dtype="float32", batch_size=64, answer_mass_min=.9, mean_mass_AB=1., backend="transformers"))


@pytest.fixture
def tiny(tmp_path, monkeypatch):
    items = prompts()
    (tmp_path / R.P3).mkdir(parents=True)
    R.json_write(tmp_path / R.P3 / "design.json", {"synthetic": True})
    monkeypatch.setattr(R, "ROOT", tmp_path)
    monkeypatch.setattr(R, "verified_inputs", lambda *args, **kwargs: (RUNS, items, R.metrics.grid(items, R.FRAMES)))
    return tmp_path, RUNS[0], items


def test_student_cli_preview_guards_and_resume(tiny, monkeypatch, capsys):
    root, spec, items = tiny
    script = "36_acl_p3_readout.py"
    run = root / R.directory(spec)
    checkpoint = run / "checkpoint"
    previous = run / "eval/test_responses.jsonl"
    previous.parent.mkdir(parents=True)
    previous.write_text("P2 sentinel")
    calls = []

    def fake_run(command, *, cwd, env, check):
        assert cwd == root and check and env["HF_HUB_OFFLINE"] == "1"
        assert command[command.index("--out") + 1] == str(R.directory(spec) / "eval_acl_p3")
        assert command[command.index("--prompts") + 1] == "data/acl_p3/prompts.jsonl"
        assert "--overwrite" not in command
        calls.append(command)
        mock_student(root, spec, items)

    monkeypatch.setattr(R.subprocess, "run", fake_run)
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(cuda=SimpleNamespace(is_available=lambda: True)))
    run_cli(monkeypatch, script)
    assert capsys.readouterr().out.count("eval_acl_p3") == 18 and not calls
    for options in [("--execute",), ("--index", "18"), ("--check", "--execute", "--index", "0"),
                    ("--execute", "--index", "0")]:  # no checkpoint yet
        with pytest.raises(SystemExit) as exc:
            run_cli(monkeypatch, script, *options)
        assert exc.value.code == 2
    checkpoint.mkdir()
    out = run / R.EVAL
    out.symlink_to(previous.parent, target_is_directory=True)
    with pytest.raises(ValueError):
        R.execute(root, spec, items)
    out.unlink()
    out.mkdir()
    with pytest.raises(ValueError):
        R.execute(root, spec, items)
    out.rmdir()
    for mode in ("--execute", "--check", "--execute"):
        run_cli(monkeypatch, script, mode, "--index", "0")
    assert len(calls) == 1 and previous.read_text() == "P2 sentinel"
    assert json.loads((out / "receipt.json").read_text())["test_sha256"] == file_sha256(out / "test_responses.jsonl")


def test_receipt_and_output_integrity(tiny):
    root, spec, items = tiny
    mock_student(root, spec, items)
    folder = root / R.directory(spec) / R.EVAL
    _, receipt = R._inspect(root, spec, items)
    R.json_write(folder / "receipt.json", receipt)
    R.verified_student(root, spec, items)
    # Identical bytes at another location must still be rejected when checking or resuming.
    for source in (folder / "test_responses.jsonl", folder / "test_readout_summary.json",
                   folder / "receipt.json", folder):
        target = root / source.name
        source.rename(target)
        source.symlink_to(target, target_is_directory=target.is_dir())
        with pytest.raises(ValueError):
            R.verified_student(root, spec, items)
        source.unlink()
        target.rename(source)
    path = folder / "test_responses.jsonl"
    rows = list(read_jsonl(path))
    for changes in (rows[:-1], rows[:-1] + rows[:1], rows[::-1], [dict(rows[0], p_x=.4), *rows[1:]],
                    [dict(rows[0], teacher=RUNS[1]["run_id"]), *rows[1:]],
                    [dict(rows[0], timestamp="changed"), *rows[1:]]):
        write_jsonl(path, changes)
        with pytest.raises(ValueError):
            R.verified_student(root, spec, items)
    write_jsonl(path, rows)
    for path, changes in [(folder / "test_readout_summary.json", {"prompts_path": "data/prompts/test_prompts_v2.jsonl"}),
                          (folder / "test_readout_summary.json", {"batch_size": 32}),
                          (folder / "receipt.json", {"run_id": RUNS[1]["run_id"]}),
                          (root / R.P3 / "design.json", {"version": 2})]:
        original = path.read_bytes()
        R.json_write(path, {**R.json_read(path), **changes})
        with pytest.raises(ValueError):
            R.verified_student(root, spec, items)
        path.write_bytes(original)
    R.verified_student(root, spec, items)


def test_analysis_cli_requires_all_receipts_writes_once(tiny, monkeypatch, capsys):
    root, _, items = tiny
    script = "37_acl_p3_analysis.py"
    for t in teacher.MODELS:
        path, protocol, _ = teacher._paths(root / R.DATA / "teachers", t)
        write_jsonl(path, [response(p, t, slot=slot) for p in items.values() for slot in teacher.slots(t)])
        R.json_write(protocol, teacher._protocol(items, t))
    out = root / R.P3 / "transfer"
    for spec in RUNS:
        mock_student(root, spec, items)
        _, receipt = R._inspect(root, spec, items)
        if spec == RUNS[-1]:
            with pytest.raises(SystemExit):
                run_cli(monkeypatch, script)
            assert not out.exists()
        R.json_write(root / R.directory(spec) / R.EVAL / "receipt.json", receipt)
    run_cli(monkeypatch, script)
    decision = json.loads(capsys.readouterr().out)
    assert decision == R.json_read(out / "decision.json")
    assert decision["study"] == "p3_ood" and decision["phi"]["change"] == 100
    assert decision["own"]["change"] == pytest.approx(25)
    assert not decision["joint_supported"]
    assert len(decision["outputs"]) == 5
    assert all(file_sha256(out / name) == sha for name, sha in decision["outputs"].items())
    with (out / "readouts.csv").open() as f:
        assert len(list(csv.DictReader(f))) == 21
    with pytest.raises(SystemExit):
        run_cli(monkeypatch, script)
    assert decision == R.json_read(out / "decision.json")


def test_budget_status_counts_unsettled_attempts(tmp_path):
    from vcd.llm.base import LLMRequest
    from vcd.teacher.acl_p3_budget import Meter
    status = runpy.run_path(str(SCRIPTS / "35b_acl_p3_status.py"))
    meter = Meter(tmp_path)
    q = LLMRequest("model", "short", "request", 1, 8)
    hold = meter.reserve("gpt4o", q)
    meter.settle("gpt4o", hold, {"input_tokens": 100, "output_tokens": 8})
    failed = meter.reserve("claude46", q)
    report = status["budget"](tmp_path, dict(gpt4o=4000, claude46=80000, deepseek_v4=4000))
    assert report["held_usd"] == failed / 1e9
    assert report["upper_usd"] == pytest.approx(.00033)
    assert report["by_teacher"]["gpt4o"]["settled"] == 1
    with pytest.raises(ValueError):
        status["budget"](tmp_path, {"gpt4o": 4000})
