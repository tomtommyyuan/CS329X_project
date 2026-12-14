"""Validate and analyze the entire transfer study or replay historical P2 on CPU."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vcd.analysis import acl_metrics as metrics
from vcd.analysis import acl_p3 as study
from vcd.analysis import acl_p3_readout as reader
from vcd.analysis.acl_design import json_write
from vcd.teacher.acl_p3 import validate_profiles
from vcd.train.data import file_sha256


def analyze(root: Path):
    runs, prompts, idx = reader.verified_inputs(root)
    teachers = root / reader.DATA / "teachers"
    stats = validate_profiles(teachers, prompts)
    t, _, counts = metrics.teachers(teachers, "p3", prompts, idx)
    for row in counts:
        row["sha256"] = stats[row["run_id"]]["sha256"]
    s = np.full((len(idx), 2, 3, 3), np.nan)
    for spec in runs:
        rows, receipt = reader.verified_student(root, spec, prompts)
        p, info = metrics.student(rows, spec["run_id"], prompts, idx)
        s[:, ("K", "C").index(spec["arm"]), metrics.TEACHERS.index(spec["teacher"]), spec["seed"]-1] = p
        counts.append({**info, **receipt})
    result = study.compare(idx, t, s)
    out = root / reader.P3 / "transfer"
    out.mkdir(exist_ok=False)
    for name in ("contrasts", "coverage", "masks", "per_seed"):
        getattr(result, name).to_csv(out / f"{name}.csv", index=False, float_format="%.9f")
    pd.DataFrame(counts).to_csv(out / "readouts.csv", index=False)
    summary = dict(study="p3_ood", design_sha256=file_sha256(root / reader.P3 / "design.json"),
                   outputs={f.name: file_sha256(f) for f in sorted(out.glob("*.csv"))}, **result.decision)
    json_write(out / "decision.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay-p2", action="store_true", help="Use only archived P2 observations. Print JSON.")
    args = parser.parse_args()
    try:
        if args.replay_p2:
            result = study.replay_p2(reader.ROOT)
            report = dict(study="historical_p2_only", coverage=result.coverage.to_dict("records")[0],
                          **result.decision)
        else:
            report = analyze(reader.ROOT)
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
