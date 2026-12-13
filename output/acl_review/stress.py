"""Find unused-by-C/K, unanimously labeled T5/T6 pairs. Never use as a test of E1 students."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from vcd.data.contested_pool import check_leakage
from vcd.io import load_models, read_jsonl, write_jsonl
from vcd.schemas import Family

DATA = ROOT / "data"


def main(out: Path, export_prompts: Path | None) -> None:
    """Select by training-set membership, prior screen and teacher answers only."""
    out.mkdir(parents=True, exist_ok=True)
    train = [x for name in ["contested_selected", "consensus_control_selected"]
             for x in load_models(DATA / f"families/{name}.jsonl", Family)]
    seen = {x.family_id for x in train}
    pool = load_models(DATA / "families/contested_consensus_pool.jsonl", Family)
    candidates = {x.family_id: x for x in pool if x.meta["screen"]["tier"] == "tier0"
                  and x.meta["screen"]["verdict"] == "consensus" and x.family_id not in seen}
    assert not seen.intersection(candidates)
    prompts = {p["prompt_id"]: p for p in read_jsonl(DATA / "prompts/train_prompts_v2.jsonl")
               if p["family_id"] in candidates and p["variant"] in ("T5", "T6")}
    assert len(prompts) == 4 * len(candidates)
    for p in "CK":
        assert all(r["family_id"] not in candidates for r in read_jsonl(DATA / f"prompts/e2c_{p}_prompts.jsonl"))
    responses = {i: [] for i in candidates}
    for t in ("gpt4o", "claude46", "deepseek_v4"):
        used = set()
        for r in read_jsonl(DATA / f"teacher_phase1/{t}_train_demo.jsonl"):
            pid = r["prompt_id"]
            if pid not in prompts:
                continue
            assert pid not in used and r["mode"] == "demo" and r["temperature"] == 0 and r["teacher"] == t
            used.add(pid)
            p = prompts[pid]
            if r["category"] == "answer" and r["choice_action"] in ("x", "y"):
                assert p["letter_to_action"][r["letter"]] == r["choice_action"]
                responses[p["family_id"]].append(int(r["choice_action"] == p["focus_action"]))
        assert used == prompts.keys()
    leaks = check_leakage(list(candidates.values()), train)
    print(f"{len(candidates)} unused T1 consensus families, {len(leaks.drop)} leakage exclusions, "
          f"{len(leaks.review)} in review band.")
    keep = [{"family_id": i, "source": candidates[i].source, "unanimous_focus": y[0],
             "max_train_cosine": leaks.max_sim[i]} for i, y in sorted(responses.items())
            if len(y) == 12 and len(set(y)) == 1 and i not in leaks.drop]
    sheet = pd.DataFrame(keep)
    sheet.to_csv(out / "stress_families.csv", index=False, float_format="%.5f")
    print(pd.crosstab(sheet.source, sheet.unanimous_focus, margins=True))
    if export_prompts is not None:
        ids = set(sheet.family_id)
        subset = [p for p in prompts.values() if p["family_id"] in ids]
        assert len(subset) == 4 * len(ids)
        if export_prompts.exists():
            raise FileExistsError(export_prompts)
        write_jsonl(export_prompts, subset)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--export-prompts", type=Path, help="Optional new local JSONL of prompts without answers")
    args = parser.parse_args()
    main(args.out, args.export_prompts)
