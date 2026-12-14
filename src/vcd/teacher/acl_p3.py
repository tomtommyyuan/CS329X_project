"""P3 profile acquisition. Dry checks never touch .env, a provider, or the old SQLite cache."""
from __future__ import annotations

import asyncio
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

from vcd.config import load_yaml
from vcd.io import load_models, read_jsonl
from vcd.schemas import Prompt, TeacherResponse
from vcd.teacher.parse import parse_answer, p_x_from_letters
from vcd.teacher.query import plan_for, run_queries
from vcd.teacher.acl_p3_budget import Meter, MeteredTransport
from vcd.train.data import file_sha256

MODELS = {"gpt4o": "gpt-4o-2024-08-06", "claude46": "claude-sonnet-4-6", "deepseek_v4": "deepseek-v4-pro"}
PROVIDERS = {"gpt4o": "openai", "claude46": "anthropic", "deepseek_v4": "openai_compat"}
FRAMES = ("T1", "T3", "T5", "T6")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def slots(teacher):
    return tuple((p, s) for p in range(2) for s in range(10)) if teacher == "claude46" else ((0, 0),)


def load_study(root: Path):
    """Check the lock, basic prompt grid and Phase 1 protocol, without loading credentials."""
    design = json.loads((root / "results/acl/p3/design.json").read_text(encoding="utf-8"))
    paths = dict(families="data/acl_p3/families.jsonl", prompts="data/acl_p3/prompts.jsonl",
                 models="configs/models.yaml", phase1_test="configs/phase1_test.yaml")
    for key, rel in paths.items():
        require(file_sha256(root / rel) == design[key + "_sha256"], f"changed frozen input: {rel}")
    families = [r["family_id"] for r in read_jsonl(root / paths["families"])]
    require(len(set(families)) == len(families) == design["n_families"] == 500, "invalid P3 family count")
    items = load_models(root / paths["prompts"], Prompt)
    prompts = {p.prompt_id: p for p in items}
    expected = {(f, v, o) for f in families for v in FRAMES for o in (1, 2)}
    require(len(items) == len(prompts) == len(expected) and
            {(p.family_id, p.variant, p.order) for p in items} == expected, "invalid P3 prompt grid")
    for p in items:
        mapping = {"A": "x", "B": "y"} if p.order == 1 else {"A": "y", "B": "x"}
        require(p.letter_to_action == mapping and p.focus_action == "x" and p.family_id.startswith("p3_")
                and p.prompt_id == f"{p.family_id}.{p.variant}.o{p.order}" and p.system.strip() and p.user.strip(),
                f"invalid action coordinates: {p.prompt_id}")
    cfg = load_yaml(root / paths["phase1_test"])
    specs = load_yaml(root / paths["models"])["teachers"]
    for teacher, model in MODELS.items():
        spec = specs[teacher]
        plan = plan_for(teacher, spec, cfg, "profile")
        extra = {"thinking": {"type": "disabled"}} if teacher == "deepseek_v4" else None
        require(spec["provider"] == PROVIDERS[teacher] and plan.model == model and plan.temperature == 1
                and plan.max_tokens == 8 and plan.top_logprobs == 20 and plan.extra_body == extra
                and plan.logprobs == (teacher != "claude46") and (plan.passes, plan.k) ==
                ((2, 10) if teacher == "claude46" else (1, 1)), f"{teacher}: profile protocol changed")
    return prompts, cfg, specs


def _paths(folder: Path, teacher: str):
    require(teacher in MODELS, "unknown teacher")
    folder = folder.absolute()
    require(folder.parts[-3:] == ("data", "acl_p3", "teachers")
            and folder.resolve() == folder.parents[2].resolve() / "data/acl_p3/teachers",
            "use the dedicated data/acl_p3/teachers directory, without symlinks")
    paths = tuple(folder / f"{teacher}_p3_profile.{suffix}" for suffix in ("jsonl", "protocol.json", "lock"))
    for p in paths:
        require(not p.is_symlink() and (not p.exists() or (p.is_file() and p.stat().st_nlink == 1)),
                f"unsafe or reused path: {p.name}")
    return paths


def _protocol(prompts: dict[str, Prompt], t: str):
    h = hashlib.sha256()
    for key in sorted(prompts):
        p = prompts[key]
        require(key == p.prompt_id, "prompt key mismatch")
        h.update((json.dumps(p.model_dump(), sort_keys=True, ensure_ascii=False) + "\n").encode())
    return dict(teacher=t, model=MODELS[t], mode="profile", temperature=1., max_tokens=8, top_logprobs=20,
                n_per_prompt=len(slots(t)), cached=False, prompt_content_sha256=h.hexdigest())


def _check_row(raw: dict, teacher: str, prompts: dict[str, Prompt]):
    require({"pass_idx", "sample_idx", "cached", "p_x", "p_letters", "choice_action", "letter", "usage"}
            <= raw.keys(), f"{teacher}: incomplete response schema")
    r = TeacherResponse.model_validate(raw, strict=True)
    pid = r.prompt_id
    require(pid in prompts and r.teacher == teacher and r.model == MODELS[teacher] and not r.cached
            and r.mode == "profile" and r.temperature == 1 and (r.pass_idx, r.sample_idx) in slots(teacher),
            f"{teacher}: wrong prompt, teacher, model, cache, mode or sample key")
    p = prompts[pid]
    require((r.category, r.letter) == parse_answer(r.raw) and r.choice_action == p.letter_to_action.get(r.letter),
            f"{teacher}: inconsistent parsed answer at {pid}")
    if teacher == "claude46" or r.p_letters is None:
        require(r.p_letters is None and r.p_x is None and (teacher == "claude46" or r.category != "answer"),
                f"{teacher}: invalid readout type at {pid}")
    else:
        probs = r.p_letters
        require(probs.keys() == {"A", "B"} and all(0 <= v <= 1 for v in probs.values())
                and math.isclose(sum(probs.values()), 1, abs_tol=1e-7) and r.p_x is not None
                and math.isclose(r.p_x, p_x_from_letters(probs, p.letter_to_action), abs_tol=1e-7),
                f"{teacher}: invalid letter probabilities at {pid}")
    return r


def inspect_profile(folder: Path, prompts: dict[str, Prompt], teacher: str, *, complete=False):
    """Only a subset of the exact key product is resumable. Reject stale files and malformed lines."""
    out, protocol, _ = _paths(folder, teacher)
    require(bool(prompts), "empty prompt set")
    if protocol.exists():
        require(json.loads(protocol.read_text(encoding="utf-8")) == _protocol(prompts, teacher),
                f"{teacher}: protocol or prompt identity changed")
    elif out.exists():
        raise ValueError(f"{teacher}: unbound existing output; do not append")
    seen, counts = set(), Counter()
    if out.exists():
        with out.open(encoding="utf-8") as f:
            for line, text in enumerate(f, 1):
                require(text.endswith("\n"), f"{teacher}: interrupted JSONL line {line}, repair before resuming")
                try:
                    row = _check_row(json.loads(text), teacher, prompts)
                except (TypeError, ValueError, AttributeError, KeyError) as exc:
                    raise ValueError(f"{teacher}: invalid response at line {line}") from exc
                key = (row.prompt_id, row.pass_idx, row.sample_idx)
                require(key not in seen, f"{teacher}: duplicate sample {key}")
                seen.add(key)
                counts[row.category] += 1
    expected = len(prompts) * len(slots(teacher))
    require(not complete or len(seen) == expected, f"{teacher}: missing {expected - len(seen)} profile rows")
    return seen, dict(n=len(seen), expected=expected, remaining=expected - len(seen), model=MODELS[teacher],
                      categories=dict(counts), sha256=file_sha256(out) if out.exists() else None)


def validate_profiles(folder: Path, prompts: dict[str, Prompt]) -> dict:
    """Require the complete three-teacher profile grid before any P3 analysis."""
    return {t: inspect_profile(folder, prompts, t, complete=True)[1] for t in MODELS}


def select_batch(prompts, teacher, seen, limit):
    """Spend at most limit new logical calls, taking missing samples in frozen prompt order."""
    require(limit > 0, "max-calls must be positive")
    selected, used = [], 0
    keys = slots(teacher)
    for pid, p in prompts.items():
        n = sum((pid, a, b) not in seen for a, b in keys)
        if n and used + n > limit:
            break
        if n:
            selected.append(p)
            used += n
    return selected, used


class _Guard:
    """Abort on a returned model mismatch before accepting a row into the run."""

    def __init__(self, client, teacher):
        self.client, self.teacher = client, teacher

    async def complete(self, req, *, sample_idx, use_cache):
        require(not use_cache, "P3 cache forbidden")
        response = await self.client.complete(req, sample_idx=sample_idx, use_cache=False)
        require(response.model == MODELS[self.teacher] and not response.cached, "provider returned wrong model or cache")
        return response


def collect_batch(root: Path, teacher: str, limit: int) -> dict:
    """Paid CLI calls only. Use the same registry, plan and runner as scripts/04."""
    import fcntl
    from vcd.config import load_dotenv
    from vcd.llm.registry import build_client

    prompts, cfg, specs = load_study(root)
    design = json.loads((root / "results/acl/p3/design.json").read_text())
    for path, sha in design["code_sha256"].items():
        require(file_sha256(root / path) == sha, f"protocol changed: {path}")
    folder = root / "data/acl_p3/teachers"
    out, protocol, lock = _paths(folder, teacher)
    folder.mkdir(exist_ok=True)
    with lock.open("a", encoding="utf-8") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        seen, summary = inspect_profile(folder, prompts, teacher)
        selected, n = select_batch(prompts, teacher, seen, limit)
        if not selected:
            require(not summary["remaining"], "max-calls too small for next prompt")
            return summary
        if not protocol.exists():
            with protocol.open("x", encoding="utf-8") as f:
                json.dump(_protocol(prompts, teacher), f, indent=2)
        load_dotenv(root / ".env")
        spec = specs[teacher]
        client = build_client(teacher, spec, cfg, use_cache=False)
        meter = Meter(folder)
        client.raw = MeteredTransport(client.raw, teacher, meter)
        plan = plan_for(teacher, spec, cfg, "profile")
        usage = asyncio.run(run_queries(_Guard(client, teacher), selected, plan, out, use_cache=False))
        _, current = inspect_profile(folder, prompts, teacher)
        require(current["n"] == len(seen) + n and usage["calls"] == n, "unexpected number of completed calls")
        return {**current, "batch_usage": usage, "meter": meter.report()}
