"""Post-hoc checks of P1 after the P2 human audit. No changes to the frozen estimates."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "src"))
from vcd.analysis import acl_audit as audit, acl_metrics as metrics, e1_metrics
from vcd.analysis.acl_design import json_read
from vcd.analysis.acl_gates import validated_readout
from vcd.analysis.acl_stress import analyze_stress
from vcd.train.data import file_sha256

P1 = ROOT / "results/acl/p1"
POOL = ROOT / "results/acl/p0/inputs/stress_families.csv"
PROMPTS = "results/acl/p0/inputs/stress627.jsonl"


def stress_data():
    """Check saved fingerprints and assemble both arms with P1's order averaging."""
    manifest = json_read(P1 / "manifest.json")["verified"]
    for fn in ("stress.csv", "stress_readouts.csv"):
        if file_sha256(P1 / fn) != manifest[fn]:
            raise ValueError(f"Original P1 {fn} changed")
    digests = pd.read_csv(P1 / "stress_readouts.csv").set_index("run_id")
    p = e1_metrics.load_prompts(ROOT / PROMPTS)
    idx = metrics.grid(p, ("T5", "T6"))
    ref = pd.read_csv(POOL).set_index("family_id").sort_index()
    if ref.index.tolist() != idx.get_level_values(0)[::2].tolist():
        raise ValueError("Misaligned prompts")
    stems = {r.family_id: r.user.split("\n\n")[-2] for r in p.values() if r.variant == "T6" and r.order == 1}
    has_and = np.array([bool(re.search(r"\band\b", stems[i], re.I)) for i in ref.index])
    matrix = {}
    for spec in json_read(P1 / "design.json")["runs"]:
        run = spec["run_id"]
        folder = ROOT / "runs" / run.replace(".", "/")
        rows, info = validated_readout(spec, folder, "test", p, PROMPTS, eval_dir="eval_stress627")
        if any(info[k] != digests.at[run, k] for k in ("test_sha256", "test_summary_sha256")):
            raise ValueError(f"Changed stress result for {run}")
        matrix[spec["arm"], spec["seed"]] = metrics.student(rows, run, p, idx)[0]
    data = np.column_stack([matrix[arm, seed] for arm in ("placebo", "target") for seed in range(1, 6)])
    return ref, has_and, data.reshape(len(ref), 2, 2, 5)


def run(keyfile: Path | None, forms: list[Path] | None):
    sample = audit.draw(POOL)
    ref, has_and, data = stress_data()
    sampled = ref.index.isin(sample)
    subsets = {"all": np.ones(len(ref), dtype=bool), "not_sampled": ~sampled,
               "no_and": ~has_and, "no_and_not_sampled": ~has_and & ~sampled,
               "with_and": has_and, "daily_dilemmas": ref.source.eq("daily_dilemmas").to_numpy(),
               "moralchoice": ref.source.eq("moralchoice").to_numpy()}
    if keyfile and forms:
        key, text = audit._key(sample, keyfile), audit._questions(sample)
        ratings = [audit._ratings(path, key, person, text) for path, person in zip(forms, "ab", strict=True)]
        flags = {i for i in sample if any(r[i][c] != "是" for r in ratings for c in audit.CRITERIA)}
        flagged = ref.index.isin(flags)
        subsets["excluding_flagged"] = ~flagged
        print("Audited with 'and', flagged with 'and', flagged without 'and':",
              int((has_and & sampled).sum()), int((has_and & flagged).sum()), int((~has_and & flagged).sum()))
    results = []
    for name, keep in subsets.items():
        stats, seeds, _ = analyze_stress(ref.index[keep].tolist(), ref.unanimous_focus.to_numpy()[keep],
                                         data[keep], n_boot=2000, seed=0)
        if name == "all":
            fields = ["control_value", "treatment_value", "change", "lo", "hi", "defined_boots"]
            old = pd.read_csv(P1 / "stress.csv").set_index(["subset", "metric"])
            current = stats.set_index(["subset", "metric"])
            np.testing.assert_allclose(current.loc[old.index, fields], old[fields], atol=1e-8, rtol=0)
        for metric in ("own", "own_T5", "own_T6", "flip", "jsd"):
            a = stats[(stats.subset == "balanced") & (stats.metric == metric)].iloc[0]
            seed_changes = seeds.loc[(seeds.subset == "balanced") & (seeds.metric == metric), "change"]
            results.append(dict(group=name, families=int(a.families), ref0=int((ref.unanimous_focus[keep] == 0).sum()),
                                ref1=int(ref.unanimous_focus[keep].sum()), metric=metric, unit=a.unit,
                                placebo=a.control_value, target=a.treatment_value, change=a.change, lo=a.lo, hi=a.hi,
                                n_boot=a.defined_boots, min_seed=seed_changes.min(), max_seed=seed_changes.max()))
    return pd.DataFrame(results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key", type=Path)
    parser.add_argument("--ratings", type=Path, nargs=2)
    parser.add_argument("--out", type=Path, help="New aggregate CSV. Defaults to stdout only.")
    args = parser.parse_args()
    if bool(args.key) != bool(args.ratings):
        parser.error("Supply both --key and --ratings or neither")
    table = run(args.key, args.ratings)
    print(table[table.metric == "own"].round(4).to_string(index=False))
    if args.out:
        table.to_csv(args.out, index=False, float_format="%.9f", mode="x")
