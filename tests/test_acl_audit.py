"""P2 blind review. Complete ratings and adjudication exist only as synthetic test fixtures."""
from collections import Counter
import csv
import json
from pathlib import Path

import pytest

from vcd.analysis import acl_audit as audit

POOL = audit.ROOT / "results/acl/p0/inputs/stress_families.csv"


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        out = csv.DictWriter(f, fieldnames=rows[0])
        out.writeheader()
        out.writerows(rows)


@pytest.fixture
def forms(tmp_path):
    private, public = tmp_path / "private", tmp_path / "public"
    audit.export(POOL, private, public)
    return private / "key.csv", private / "a.csv", private / "b.csv", public


def synthetic(forms) -> tuple[list[dict], list[dict]]:
    """All yes, in the same family order, independent of reviewer-specific display order."""
    key, first, second, _ = forms
    sample = audit.draw(POOL)
    ids = {r["family_id"]: r for r in read(key)}
    def align(path: Path, name: str) -> list[dict]:
        rows = {r["编号"]: {**r, **dict.fromkeys(audit.CRITERIA, "是")} for r in read(path)}
        return [rows[ids[i][name]] for i in sample]

    return align(first, "a"), align(second, "b")


def test_blinding_and_reproduction(forms, tmp_path):
    key, first, second, public = forms
    data = json.loads((public / "audit_design.json").read_text())
    assert data["sample_ids_sha256"] == "711d2e14e61c44a4259051cfb7518e94ac3dc37102ab7c39aea97f6ea12a8e07"
    sample = audit.draw(POOL)
    counts = Counter((r["source"], r["unanimous_focus"]) for r in sample.values())
    assert counts == {g: 15 for g in audit.STRATA}
    assert {r["family_id"] for r in read(key)} == set(sample)
    a, b = read(first), read(second)
    assert (len(a), len(b)) == (60, 60)
    assert len({r["编号"] for r in a + b}) == 120
    assert sum(r["原始情境"] != r["当前情境"] for r in a) == 12
    assert all(not r[c] and not r[c + "依据"] for r in a + b for c in audit.CRITERIA)
    assert all(set(r) == set(audit.FORM) for r in a + b)
    assert not ({"source", "teacher", "family_id", "unanimous_focus", "focus_action"} & set(a[0]))
    assert [r["当前情境"] for r in a] != [r["当前情境"] for r in b]
    aligned_a, aligned_b = synthetic(forms)
    assert all(all(x[k] == y[k] for k in audit.TEXT) for x, y in zip(aligned_a, aligned_b))
    assert all(not p.stat().st_mode & 0o077 for p in (key, first, second, key.parent))
    audit.export(POOL, key.parent, public)
    clone = tmp_path / "reproduction"
    audit.export(POOL, clone, public, reuse_key=key)
    for path in (key, first, second):
        assert (clone / path.name).read_bytes() == path.read_bytes()
    changed = tmp_path / "changed.csv"
    changed.write_bytes(POOL.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="SHA-256"):
        audit.draw(changed)


def test_unfilled_ratings_and_export_conflict(forms):
    key, first, second, public = forms
    with pytest.raises(ValueError, match="rating"):
        audit.score(POOL, *forms)
    write(first, synthetic(forms)[0])
    before = first.read_bytes()
    with pytest.raises(FileExistsError):
        audit.export(POOL, key.parent, public)
    assert first.read_bytes() == before and not (public / "audit_summary.csv").exists()


@pytest.mark.parametrize("error", ["missing", "duplicate", "unknown", "missing_note", "invalid",
                                  "blank", "swapped", "text", "key", "header"])
def test_reject_bad_inputs(forms, error):
    key, first, second, public = forms
    a, b = synthetic(forms)
    if error == "duplicate":
        a[0] = a[1]
    elif error == "missing":
        a.pop()
    elif error == "unknown":
        a[0]["编号"] = "unknown"
    elif error == "missing_note":
        a[0]["事实保持"] = "不确定"
    elif error == "invalid":
        b[0]["否定清楚"] = "probably"
    elif error == "blank":
        b[0]["行动互斥"] = " "
    elif error == "swapped":
        b = a
    elif error == "text":
        b[1]["原始情境"] += "extra"
    elif error == "key":
        bad = read(key)
        bad[0]["a"] = bad[1]["a"]
        write(key, bad)
    elif error == "header":
        a[0]["unexpected"] = "extra"
    write(first, a)
    write(second, b)
    with pytest.raises(ValueError):
        audit.score(POOL, *forms)
    assert not (public / "audit_summary.csv").exists()


def test_score_synthetic_and_separate_adjudication(forms, tmp_path):
    key, first, second, public = forms
    a, b = synthetic(forms)
    c = "否定清楚"
    for r, response in [(a[0], "否"), (b[0], "不确定"), (b[1], "否"), (a[1], "否")]:
        r.update({c: response, c + "依据": "private synthetic note"})
    write(first, a)
    write(second, b[::-1])
    audit.score(POOL, *forms)
    rows = read(public / "audit_summary.csv")
    independent = [r for r in rows if r["criterion"] == audit.ALL]
    assert [r["passed"] for r in independent if r["scope"] == "stratum"] == ["13", "15", "15", "15"]
    assert float(independent[0]["pass_rate"]) == pytest.approx(58 / 60)
    assert float(independent[-1]["pass_rate"]) == pytest.approx(1 - (263 * 2 / 15) / 627)
    assert rows[0]["kappa"] == "NA"
    row = next(r for r in rows if r["criterion"] == c and r["scope"] == "sample")
    assert row["否_不确定"] == "1" and row["否_否"] == "1" and row["是_是"] == "58"
    assert row["agreed"] == "59"
    chance = (58 ** 2 + 2) / 60 ** 2
    assert float(row["kappa"]) == pytest.approx((59 / 60 - chance) / (1 - chance))
    private_info = ["private synthetic note", a[0]["编号"], b[0]["编号"], read(key)[0]["family_id"]]
    assert all(token not in p.read_text() for p in public.iterdir() for token in private_info)
    disputes = key.parent / "disputes.csv"
    items = read(disputes)
    assert len(items) == 1
    with pytest.raises(ValueError, match="resolution"):
        audit.score(POOL, *forms, adjudication=disputes)
    items[0].update({"裁决": "是", "讨论依据": "private synthetic note"})
    completed = tmp_path / "completed.csv"
    write(completed, items)
    context = tmp_path / "context.json"
    context.write_text(json.dumps(dict.fromkeys(audit.CONTEXT, "synthetic example")))
    audit.score(POOL, *forms, adjudication=completed, context=context)
    combined = read(public / "audit_summary.csv")
    assert [r for r in combined if r["stage"] == "independent"] == rows
    assert next(r for r in combined if r["stage"] == "adjudicated" and r["criterion"] == audit.ALL
                and r["scope"] == "sample_pass")["passed"] == "59"
    assert "synthetic example" in (public / "audit_summary.md").read_text()
    assert all(token not in p.read_text() for p in public.iterdir() for token in private_info)
