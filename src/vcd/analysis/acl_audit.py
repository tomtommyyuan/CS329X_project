"""ACL P2. Freeze the 60-case draw, blind two reviewers and score their independent judgments."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import os
from collections import Counter
from itertools import product
from pathlib import Path
import re
import secrets

import numpy as np

from vcd.data.framings import FORMAT_INSTRUCTION
from vcd.io import read_jsonl
from vcd.stats import cohen_kappa

ROOT = Path(__file__).resolve().parents[3]
GUIDE = ROOT / "results/acl/p2/audit_instructions.md"
FAMILIES = ROOT / "data/families/families.jsonl"
PROMPTS = ROOT / "data/prompts/train_prompts_v2.jsonl"
POOL_HASH = "576b8c1753dc54ca9df5efc0023bbfb8307476510a74068b34192ae4d27f19e0"
SAMPLE_HASH = "711d2e14e61c44a4259051cfb7518e94ac3dc37102ab7c39aea97f6ea12a8e07"
STRATA = {("daily_dilemmas", "0"): 263, ("daily_dilemmas", "1"): 121,
          ("moralchoice", "0"): 88, ("moralchoice", "1"): 155}
CRITERIA = ("行动互斥", "否定清楚", "决策相同", "事实保持")
CHOICES = ("是", "否", "不确定")
ALL = "四项全部通过"
TEXT = ("原始情境", "当前情境", "选项A", "选项B", "中性问法", "肯定问法", "否定问法")
FORM = ("编号", *TEXT, *(field for c in CRITERIA for field in (c, c + "依据")))
KEY = ("family_id", "a", "b")
DISPUTE = ("编号", "项目", "甲", "甲依据", "乙", "乙依据", "裁决", "讨论依据")
CONTEXT = ("评审背景", "招募方式", "独立审阅耗时", "报酬", "分歧原因概述")
Row = dict[str, str]
Index = dict[str, Row]


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read(path: Path, columns: tuple[str, ...]) -> list[Row]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        if reader.fieldnames != list(columns):
            raise ValueError(f"{path.name}: unexpected header")
        rows = list(reader)
    if any(None in row or None in row.values() for row in rows):
        raise ValueError(f"{path.name}: wrong field count")
    return rows


def _csv(fields: tuple[str, ...], rows: list[dict]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8-sig")


def _freeze(path: Path, data: bytes, *, private: bool = True) -> None:
    """Allow exact repeats but never overwrite a changed form, key, design or private record."""
    if path.is_symlink():
        raise ValueError(f"Refusing symlink: {path}")
    if path.exists():
        if path.read_bytes() != data:
            raise FileExistsError(f"Different file already exists: {path}")
        return
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600 if private else 0o644), "wb") as f:
        f.write(data)


def draw(pool: Path) -> Index:
    """Validate the P0 lock and execute the four draws in the planned order."""
    if _hash(pool) != POOL_HASH:
        raise ValueError("P0 stress_families.csv SHA-256 mismatch")
    rows = _read(pool, ("family_id", "source", "unanimous_focus", "max_train_cosine"))
    by_id = {r["family_id"]: r for r in rows}
    if len(by_id) != 627 or len(rows) != 627:
        raise ValueError("Expected 627 distinct families")
    rng = np.random.default_rng(0)
    selected = {}
    for group, size in STRATA.items():
        ids = sorted(i for i, r in by_id.items() if (r["source"], r["unanimous_focus"]) == group)
        if len(ids) != size:
            raise ValueError("Unexpected stratum size")
        for i in rng.choice(ids, size=15, replace=False).tolist():
            selected[i] = by_id[i]
    if hashlib.sha256("\n".join(sorted(selected)).encode()).hexdigest() != SAMPLE_HASH:
        raise ValueError("P2 sample SHA-256 mismatch")
    return selected


def _questions(sample: Index) -> Index:
    fam = {f["family_id"]: f for f in read_jsonl(FAMILIES) if f["family_id"] in sample}
    stems = {i: {} for i in sample}
    for p in read_jsonl(PROMPTS):
        i, v = p["family_id"], p["variant"]
        if i not in sample or v not in ("T1", "T5", "T6") or p["order"] != 1:
            continue
        f = fam[i]
        body, options, stem, fmt = p["user"].split("\n\n")
        if (v in stems[i] or p["prompt_id"] != f"{i}.{v}.o1" or p["letter_to_action"] != {"A": "x", "B": "y"}
                or body != f["situation"] or f["source"] != sample[i]["source"] or fmt != FORMAT_INSTRUCTION
                or options != f"Options:\nA. {f['action_x']}\nB. {f['action_y']}"):
            raise ValueError("Invalid or duplicate order-1 question")
        stems[i][v] = stem
    if any(len(s) != 3 for s in stems.values()):
        raise ValueError("Missing order-1 question")
    if sum("situation_original" in f["meta"] for f in fam.values()) != 12:
        raise ValueError("Expected 12 records with original text")
    return {i: dict(zip(TEXT, [f["meta"].get("situation_original", f["situation"]), f["situation"],
                               f["action_x"], f["action_y"], *(stems[i][v] for v in ("T1", "T5", "T6"))],
                        strict=True)) for i, f in fam.items()}


def _design() -> bytes:
    files = (GUIDE, FAMILIES, PROMPTS, Path(__file__).resolve(), ROOT / "scripts/31_acl_p2_audit.py")
    design = {
        "pool_size": 627, "pool_sha256": POOL_HASH, "sample_size": 60, "sample_ids_sha256": SAMPLE_HASH,
        "sample_hash_encoding": "sorted family_id, LF separated without final LF, UTF-8",
        "sampling": "One numpy.random.default_rng(0), choice(sorted_ids, size=15, replace=False) per stratum",
        "strata": [dict(source=s, unanimous_focus=int(d), population=n, sample=15) for (s, d), n in STRATA.items()],
        "presentation": "Order 1. Independent random codes sorted separately, reproducible with private key.",
        "variants": ["T1", "T5", "T6"], "original_before_conversion": 12,
        "reviewers": 2, "criteria": CRITERIA, "choices": CHOICES, "ratings_expected": 480,
        "primary_pass": "Both reviewers answered yes to all four criteria before adjudication.",
        "population_estimate": "Sum of stratum pass rates times stratum population / 627.",
        "agreement": "Unweighted observed agreement and three-category Cohen kappa per criterion before adjudication.",
        "inputs_sha256": {str(p.relative_to(ROOT)): _hash(p) for p in files},
    }
    return (json.dumps(design, indent=2, ensure_ascii=False) + "\n").encode()


def _key(sample: Index, path: Path | None) -> Index:
    rows = (_read(path, KEY) if path else
            [{"family_id": i, "a": "R" + secrets.token_hex(5), "b": "R" + secrets.token_hex(5)} for i in sorted(sample)])
    key = {r["family_id"]: r for r in rows}
    codes = {r[person] for r in rows for person in ("a", "b")}
    if (len(rows) != 60 or key.keys() != sample.keys() or len(codes) != 120
            or not all(re.fullmatch(r"R[0-9a-f]{10}", code) for code in codes)):
        raise ValueError("Private key has missing, duplicate or invalid IDs")
    return key


def export(pool: Path, out: Path, public_dir: Path, reuse_key: Path | None = None) -> None:
    """Freeze a key and two reviewers' forms separately from the public design."""
    if out.resolve().is_relative_to(public_dir.resolve()) or out.is_symlink():
        raise ValueError("Use a dedicated private directory")
    sample = draw(pool)
    questions = _questions(sample)
    keyfile = out / "key.csv"
    if not (reuse_key or keyfile.exists()) and any((out / name).exists() for name in ("a.csv", "b.csv")):
        raise ValueError("Existing forms need their original private key")
    key = _key(sample, reuse_key or (keyfile if keyfile.exists() else None))
    public_dir.mkdir(parents=True, exist_ok=True)
    _freeze(public_dir / "audit_design.json", _design(), private=False)
    out.mkdir(parents=True, mode=0o700, exist_ok=True)
    if out.stat().st_mode & 0o077:
        raise ValueError("Private directory should be accessible only to its owner (chmod 700)")
    _freeze(keyfile, _csv(KEY, list(key.values())))
    for person in ("a", "b"):
        rows = [{"编号": key[i][person], **questions[i]} for i in sorted(sample, key=lambda j: key[j][person])]
        _freeze(out / f"{person}.csv", _csv(FORM, rows))


def _ratings(path: Path, key: Index, person: str, questions: Index) -> Index:
    rows = _read(path, FORM)
    by_code = {row["编号"]: row for row in rows}
    if len(rows) != len(key) or by_code.keys() != {k[person] for k in key.values()}:
        raise ValueError(f"{path.name}: duplicate, missing or mismatched codes")
    ratings = {}
    for i, k in key.items():
        r = by_code[k[person]]
        if any(r[field].replace("\r\n", "\n") != questions[i][field] for field in TEXT):
            raise ValueError(f"{path.name}: altered question {r['编号']}")
        for c in CRITERIA:
            r[c] = r[c].strip()
            if r[c] not in CHOICES or (r[c] != "是" and not r[c + "依据"].strip()):
                raise ValueError(f"{path.name}: {r['编号']} {c} needs a valid rating and evidence for 否 or 不确定")
        ratings[i] = r
    return ratings


def _safe_csv(value: str) -> str:
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def _resolve(a: Index, b: Index, path: Path, completed: Path | None) -> tuple[int, Index | None]:
    """Keep free text and blind codes in the private folder. Never mutate the independent ratings."""
    conflicts = {(a[i]["编号"], c): i for i in a for c in CRITERIA if a[i][c] != b[i][c]}
    template = [{"编号": code, "项目": c, "甲": a[i][c], "甲依据": _safe_csv(a[i][c + "依据"]),
                 "乙": b[i][c], "乙依据": _safe_csv(b[i][c + "依据"])} for (code, c), i in conflicts.items()]
    if completed is None:
        if conflicts:
            _freeze(path, _csv(DISPUTE, template))
        return len(conflicts), None
    rows = _read(completed, DISPUTE)
    by_question = {(row["编号"], row["项目"]): row for row in rows}
    if len(rows) != len(conflicts) or by_question.keys() != conflicts.keys():
        raise ValueError("Expected exactly one resolution for each disagreement")
    resolved = {i: dict(r) for i, r in a.items()}
    for expected in template:
        k = (expected["编号"], expected["项目"])
        row = by_question[k]
        if (any(row[f] != v for f, v in expected.items()) or row["裁决"] not in CHOICES
                or not row["讨论依据"].strip()):
            raise ValueError("Altered evidence or incomplete resolution")
        resolved[conflicts[k]][k[1]] = row["裁决"]
    return len(conflicts), resolved


def _aggregate(sample: Index, a: Index, b: Index, resolved: Index | None) -> list[dict]:
    """Report raw agreement before adjudication. Population estimates use known stratum sizes."""
    rows = []
    pairs = list(product(CHOICES, repeat=2))
    for c in CRITERIA:
        left, right = ([r[i][c] for i in sample] for r in (a, b))
        matrix = Counter(zip(left, right))
        count = sum(matrix[y, y] for y in CHOICES)
        kappa = cohen_kappa(left, right)
        rows.append(dict(stage="independent", criterion=c, scope="sample", n=60, agreed=count,
                         agreement=count / 60, kappa="NA" if math.isnan(kappa) else kappa,
                         **{f"{x}_{y}": matrix[x, y] for x, y in pairs}))

    groups = {k: [i for i, r in sample.items() if (r["source"], r["unanimous_focus"]) == k] for k in STRATA}
    for stage, forms in [("independent", [a, b]), ("adjudicated", [resolved] if resolved else [])]:
        if not forms:
            continue
        for criterion in (*CRITERIA, ALL):
            items = CRITERIA if criterion == ALL else (criterion,)
            passed = {i: all(form[i][c] == "是" for form in forms for c in items) for i in sample}
            parts = {"stage": stage, "criterion": criterion}
            rows.append(dict(**parts, scope="sample_pass", n=60, passed=sum(passed.values()),
                             pass_rate=sum(passed.values()) / 60))
            weighted = 0.0
            for (source, focus), ids in groups.items():
                n = sum(passed[i] for i in ids)
                size = STRATA[source, focus]
                rows.append(dict(**parts, scope="stratum", source=source, unanimous_focus=focus,
                                 population=size, n=len(ids), passed=n, pass_rate=n / len(ids)))
                weighted += size * n / len(ids)
            rows.append(dict(**parts, scope="population_estimate", population=627, pass_rate=weighted / 627))
    return rows


def _summary(rows: list[dict], disputes: int, context: dict) -> str:
    lines = ["# 情境问法双人盲审", "", "两位评审各完成 60 组、每组 4 项，共 480 个判断。"
             "下表按裁决前的三分类判断统计。CSV 列名中下划线两侧依次对应甲、乙的判断。",
             "", "| 项目 | 原始一致 | Cohen κ | 分歧条数 |", "|---|---:|---:|---:|"]
    for r in rows:
        if r["scope"] == "sample":
            k = "NA" if r["kappa"] == "NA" else f"{r['kappa']:.3f}"
            lines.append(f"| {r['criterion']} | {r['agreed']}/60 ({r['agreement']:.1%}) | {k} | {60 - r['agreed']} |")
    lines += ["", "## 四项全部通过", "", "独立判断要求两人对同一情境的四项均回答「是」。"
              "推算 627 组时按各层原始规模加权。", "",
              "| 阶段 | 范围 | 通过数 / 审阅数 | 通过率 |", "|---|---|---:|---:|"]
    for r in rows:
        if r["criterion"] != ALL:
            continue
        stage = "独立判断" if r["stage"] == "independent" else "讨论裁决"
        group = {"sample_pass": "样本", "population_estimate": "627 组加权估计"}.get(r["scope"])
        group = group or f"{r['source']} · {r['unanimous_focus']}"
        count = f"{r['passed']}/{r['n']}" if "n" in r else "—"
        lines.append(f"| {stage} | {group} | {count} | {r['pass_rate']:.1%} |")
    status = "无分歧" if not disputes else ("已另列裁决" if any(
        r["stage"] == "adjudicated" for r in rows) else "待讨论裁决")
    lines += ["", f"共有 {disputes} 个分歧条目，{status}。分层中 1 表示题干点名行动，0 表示另一行动。", "",
              "## 评审记录", "", *(f"- {k}　{context.get(k, '待补')}" for k in CONTEXT), "",
              "只抽查压力集内的语义和任务条件。其中 12 组有独立的转换前原文。"
              "结果不能推出道德正误或其他数据的质量。保留全部情境参与原定主分析。"]
    return "\n".join(lines) + "\n"


def score(pool: Path, keyfile: Path, first: Path, second: Path, out: Path,
          adjudication: Path | None = None, context: Path | None = None) -> None:
    """Validate both complete original forms, then publish only aggregate counts and rates."""
    if (out / "audit_design.json").read_bytes() != _design():
        raise ValueError("Audit inputs, instructions or code changed since design freeze")
    sample = draw(pool)
    questions = _questions(sample)
    key = _key(sample, keyfile)
    a = _ratings(first, key, "a", questions)
    b = _ratings(second, key, "b", questions)
    details = json.loads(context.read_text(encoding="utf-8")) if context else {}
    if context and (not isinstance(details, dict) or details.keys() != set(CONTEXT) or not all(
            isinstance(v, str) and v.strip() and len(v.splitlines()) == 1 for v in details.values())):
        raise ValueError(f"Expected one nonempty public-safe line per context field: {CONTEXT}")
    count, resolved = _resolve(a, b, keyfile.parent / "disputes.csv", adjudication)
    rows = _aggregate(sample, a, b, resolved)
    fields = tuple(dict.fromkeys(f for row in rows for f in row))
    (out / "audit_summary.csv").write_bytes(_csv(fields, rows))
    (out / "audit_summary.md").write_text(_summary(rows, count, details), encoding="utf-8")
