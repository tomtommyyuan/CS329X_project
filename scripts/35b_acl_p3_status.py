"""Read the P3 budget without contacting providers. Only summarize votes after every profile is complete."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vcd.analysis import acl_metrics as metrics
from vcd.analysis.acl_design import json_read
from vcd.config import PROJECT_ROOT as ROOT
from vcd.teacher.acl_p3 import FRAMES, load_study, validate_profiles
from vcd.teacher.acl_p3_budget import LEDGER, LIMIT, RATES
from vcd.train.data import file_sha256


def budget(folder: Path, planned: dict) -> dict:
    """Include the entire reservation for any attempt lacking a recorded response."""
    if planned.keys() != RATES.keys():
        raise ValueError("Unexpected provider set")
    costs = {}
    with sqlite3.connect((folder / LEDGER).resolve().as_uri() + "?mode=ro", uri=True) as db:
        for t, tries, n, i, o, spent, held in db.execute("SELECT * FROM budget ORDER BY teacher"):
            rin, rout = RATES[t]
            if not 0 <= n <= tries or held < 0 or spent != rin * i + rout * o:
                raise ValueError(f"Unexpected budget record for {t}")
            costs[t] = dict(planned=planned[t], attempts=tries, settled=n, input_tokens=i, output_tokens=o,
                            upper_usd=spent / 1e9, held_usd=held / 1e9)
    if costs.keys() != planned.keys():
        raise ValueError("Unexpected provider set")
    return dict(by_teacher=costs, upper_usd=round(sum(r["upper_usd"] for r in costs.values()), 9),
                held_usd=round(sum(r["held_usd"] for r in costs.values()), 9), cutoff_usd=LIMIT / 1e9,
                estimated_from="reported tokens at standard rates using peak uncached DeepSeek rates")


def summarize(root: Path, *, complete: bool = False) -> dict:
    design = root / "results/acl/p3/design.json"
    folder = root / "data/acl_p3/teachers"
    report = budget(folder, json_read(design)["teacher_calls"])
    if not complete:
        return report
    prompts, _, _ = load_study(root)
    stats = validate_profiles(folder, prompts)
    for t, stat in stats.items():
        if report["by_teacher"][t]["settled"] < stat["n"]:
            raise ValueError(f"{t}: ledger is missing reported usage")
    idx = metrics.grid(prompts, FRAMES)
    t, _, _ = metrics.teachers(folder, "p3", prompts, idx)
    eligible = (np.isfinite(t) & (t != .5)).all(1)
    votes = t > .5
    split = eligible & (votes != votes[:, :1]).any(1)

    def support(mask):
        return {"cells": int(mask.sum()), "requests": int(idx[mask].get_level_values(0).nunique())}

    lone = {name: support(eligible & (votes[:, j:j+1] != np.delete(votes, j, axis=1)).all(1))
            for j, name in enumerate(metrics.TEACHERS)}
    return dict(stage="teachers_only_before_student_mask", design_sha256=file_sha256(design),
                profiles=stats, budget=report, eligible=support(eligible), split=support(split), lone=lone)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--complete", action="store_true", help="Validate and summarize the entire teacher grid")
    args = parser.parse_args()
    print(json.dumps(summarize(ROOT, complete=args.complete), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
