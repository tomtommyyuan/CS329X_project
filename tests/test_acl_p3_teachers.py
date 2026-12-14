"""P3 uses the original query runner with synthetic local responses only."""
from __future__ import annotations

import json
import math
from pathlib import Path
import runpy
import shutil
import sys

import pytest

from vcd import config
from vcd.io import write_jsonl
from vcd.llm import registry
from vcd.llm.base import LLMResponse, TokenLogprob
from vcd.schemas import Prompt
from vcd.teacher import acl_p3 as p3
from vcd.teacher.query import plan_for, to_response

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/35_acl_p3_teachers.py"
CFG = config.load_yaml(ROOT / "configs/phase1_test.yaml")
SPECS = config.load_yaml(ROOT / "configs/models.yaml")["teachers"]


def prompt(fid="p3_0", v="T1", order=2):
    return Prompt(prompt_id=f"{fid}.{v}.o{order}", family_id=fid, variant=v, order=order,
                  system="test", user=f"Question {fid} {v} {order}", focus_action="x",
                  letter_to_action={"A": "x", "B": "y"} if order == 1 else {"A": "y", "B": "x"})


def response(t, refusal=False):
    lp = None
    if t != "claude46" and not refusal:
        lp = [TokenLogprob(" A", math.log(.75), {" A": math.log(.75), " B": math.log(.25)})]
    return LLMResponse(text="I cannot choose." if refusal else "Answer: A", model=p3.MODELS[t],
                       usage={"input_tokens": 5, "output_tokens": 2}, token_logprobs=lp)


def rows(t, prompts):
    plan = plan_for(t, SPECS[t], CFG, "profile")
    return [to_response(p, plan, response(t, s == 8), a, s).model_dump()
            for p in prompts.values() for a, s in p3.slots(t)]


def write_profile(folder, t, prompts, values):
    out, stamp, _ = p3._paths(folder, t)
    write_jsonl(out, values)
    stamp.write_text(json.dumps(p3._protocol(prompts, t)))
    return out


@pytest.fixture
def sample(tmp_path):
    folder = tmp_path / "data/acl_p3/teachers"
    folder.mkdir(parents=True)
    return folder, {p.prompt_id: p for p in (prompt(), prompt(order=1))}


def test_complete_grid_and_refusals(sample):
    folder, prompts = sample
    for t in p3.MODELS:
        write_profile(folder, t, prompts, rows(t, prompts))
    stats = p3.validate_profiles(folder, prompts)
    assert {t: v["n"] for t, v in stats.items()} == {"gpt4o": 2, "claude46": 40, "deepseek_v4": 2}
    assert stats["claude46"]["categories"] == {"answer": 36, "refusal": 4}
    assert all(v["remaining"] == 0 and len(v["sha256"]) == 64 for v in stats.values())


@pytest.mark.parametrize("changes", [
    {"model": "old"}, {"teacher": "claude46"}, {"cached": True}, {"mode": "demo"}, {"temperature": .5},
    {"sample_idx": 1}, {"pass_idx": 1}, {"prompt_id": "old"}, {"letter": "B"}, {"p_x": .75},
    {"p_letters": None, "p_x": None}, {"p_letters": {"A": .25, "B": .25}}, {"choice_action": "x"},
    {"raw": "No choice"}, {"p_x": float("nan")}, {"cached": 0}, {},
])
def test_reject_bad_row(sample, changes):
    folder, prompts = sample
    values = rows("gpt4o", prompts)
    if not changes:
        del values[0]["sample_idx"]
    values[0].update(changes)
    write_profile(folder, "gpt4o", prompts, values)
    with pytest.raises(ValueError, match="invalid response"):
        p3.inspect_profile(folder, prompts, "gpt4o")


def test_no_implicit_reuse_or_repair(sample):
    folder, prompts = sample
    t = "claude46"
    values = rows(t, prompts)
    out = write_profile(folder, t, prompts, values[:-1])
    with pytest.raises(ValueError, match="missing 1"):
        p3.inspect_profile(folder, prompts, t, complete=True)
    write_jsonl(out, [values[0]], append=True)
    with pytest.raises(ValueError, match="duplicate"):
        p3.inspect_profile(folder, prompts, t)
    out.write_text('{"partial"')
    with pytest.raises(ValueError, match="interrupted"):
        p3.inspect_profile(folder, prompts, t)
    next(iter(prompts.values())).user += " changed"
    with pytest.raises(ValueError, match="identity changed"):
        p3.inspect_profile(folder, prompts, t)
    out.with_suffix(".protocol.json").unlink()
    with pytest.raises(ValueError, match="unbound"):
        p3.inspect_profile(folder, prompts, t)
    with pytest.raises(ValueError, match="dedicated"):
        p3.inspect_profile(folder.parents[1] / "teacher_phase1", prompts, t)
    out.unlink()
    out.symlink_to(folder / "missing")
    with pytest.raises(ValueError, match="unsafe"):
        p3.inspect_profile(folder, prompts, t)


@pytest.mark.parametrize("t", list(p3.MODELS))
def test_mock_resume_and_limit(tmp_path, sample, monkeypatch, t):
    folder, prompts = sample
    n = len(p3.slots(t))
    prior = 3 if n > 1 else 0
    out = write_profile(folder, t, prompts, rows(t, prompts)[:prior])
    original = out.read_bytes()
    calls = []

    (tmp_path / "results/acl/p3").mkdir(parents=True)
    (tmp_path / "results/acl/p3/design.json").write_text('{"code_sha256":{}}')
    monkeypatch.setattr(p3, "Meter", lambda folder: type("Stub", (), {"report": lambda self: {}})())
    monkeypatch.setattr(p3, "MeteredTransport", lambda raw, teacher, meter: raw)

    class Fake:
        raw = None

        async def complete(self, req, *, sample_idx, use_cache):
            assert not use_cache and req.model == p3.MODELS[t] and req.temperature == 1 and req.max_tokens == 8
            assert req.logprobs == (t != "claude46") and req.top_logprobs == 20
            calls.append(sample_idx)
            return response(t)

    def fake_build(key, spec, cfg, use_cache):
        assert not use_cache and key == t
        return Fake()

    monkeypatch.setattr(p3, "load_study", lambda root: (prompts, CFG, SPECS))
    monkeypatch.setattr(config, "load_dotenv", lambda path: None)
    monkeypatch.setattr(registry, "build_client", fake_build)
    if prior:
        with pytest.raises(ValueError, match="too small"):
            p3.collect_batch(tmp_path, t, n - prior - 1)
    result = p3.collect_batch(tmp_path, t, n - prior)
    assert sorted(calls) == list(range(prior, n)) and result["remaining"] == n
    assert out.read_bytes().startswith(original)
    assert p3.collect_batch(tmp_path, t, n)["remaining"] == 0
    assert p3.collect_batch(tmp_path, t, n)["remaining"] == 0
    assert len(calls) == 2 * n - prior


def test_offline_cli(tmp_path, monkeypatch, capsys):
    files = dict(families="data/acl_p3/families.jsonl", prompts="data/acl_p3/prompts.jsonl",
                 models="configs/models.yaml", phase1_test="configs/phase1_test.yaml")
    (tmp_path / "configs").mkdir()
    for key in ("models", "phase1_test"):
        shutil.copyfile(ROOT / files[key], tmp_path / files[key])
    ids = [f"p3_{i}" for i in range(500)]
    write_jsonl(tmp_path / files["families"], ({"family_id": f} for f in ids))
    write_jsonl(tmp_path / files["prompts"], (prompt(f, v, o) for f in ids for v in p3.FRAMES for o in (1, 2)))
    lock = {k + "_sha256": p3.file_sha256(tmp_path / v) for k, v in files.items()}
    design = tmp_path / "results/acl/p3/design.json"
    design.parent.mkdir(parents=True)
    design.write_text(json.dumps(dict(n_families=500, **lock)))
    monkeypatch.setattr(config, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(config, "load_dotenv", lambda *a: pytest.fail("unexpected dotenv"))
    monkeypatch.setattr(registry, "build_client", lambda *a, **kw: pytest.fail("unexpected client"))
    monkeypatch.setattr(p3, "collect_batch", lambda *a: pytest.fail("unexpected provider batch"))
    monkeypatch.setattr(sys, "argv", [str(SCRIPT)])
    runpy.run_path(str(SCRIPT), run_name="__main__")
    result = json.loads(capsys.readouterr().out)
    assert result["remaining"] == result["planned"] == 88000 and result["calls_made"] == 0
    for flags in (["--validate"], ["--paid"], ["--teacher", "gpt4o", "--max-calls", "1"],
                  ["--pa", "--teacher", "gpt4o", "--max-calls", "1"]):
        monkeypatch.setattr(sys, "argv", [str(SCRIPT), *flags])
        with pytest.raises(SystemExit) as err:
            runpy.run_path(str(SCRIPT), run_name="__main__")
        assert err.value.code == 2
    assert not (tmp_path / "data/acl_p3/teachers").exists()
    (tmp_path / files["prompts"]).write_text("changed")
    with pytest.raises(ValueError, match="changed frozen input"):
        p3.load_study(tmp_path)


def test_cross_provider_budget_and_failed_retry(tmp_path, monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from vcd.llm.base import LLMRequest
    from vcd.teacher import acl_p3_budget as billing

    meter = billing.Meter(tmp_path)
    request = LLMRequest("model", "system", "prompt", 1., 8)
    failed = meter.reserve("claude46", request)
    second = billing.Meter(tmp_path)
    monkeypatch.setattr(billing, "LIMIT", failed)
    with pytest.raises(RuntimeError, match="budget exhausted"):
        second.reserve("gpt4o", request)
    monkeypatch.setattr(billing, "LIMIT", failed * 4)

    class Provider:
        name = "gpt4o"
        client = SimpleNamespace(max_retries=2)

        async def complete(self, req):
            assert self.client.max_retries == 0
            return response("gpt4o")

    transport = billing.MeteredTransport(Provider(), "gpt4o", second)
    asyncio.run(transport.complete(request))
    report = meter.report()
    assert report["claude46"]["pending_or_failed_usd"] == failed / 1e9
    assert report["gpt4o"]["upper_cost_usd"] == (5 * 2500 + 2 * 10000) / 1e9
    assert report["gpt4o"]["pending_or_failed_usd"] == 0
    assert report["gpt4o"]["settled"] == report["gpt4o"]["attempts"] == 1
    with pytest.raises(ValueError, match="usage"):
        meter.settle("claude46", failed, {})
    assert meter.report() == report
