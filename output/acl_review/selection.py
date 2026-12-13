"""Audit C/K demo selection and export two prospective designs. No training or API calls."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.optimize import brentq, linear_sum_assignment

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from vcd.analysis import e1_metrics as M
from vcd.io import read_jsonl
from vcd.train.data import prompt_ids_sha256, select_demo_targets, target_letter

TEACHERS = ("gpt4o", "claude46", "deepseek_v4")
DATA = ROOT / "data"


def pool_data(pool: str) -> tuple[pd.DataFrame, dict]:
    """Use committed files and the same first-match demo assembly as script 17b."""
    name = "contested_selected" if pool == "C" else "consensus_control_selected"
    families = {f["family_id"]: f for f in read_jsonl(DATA / f"families/{name}.jsonl")}
    prompts = M.load_prompts(DATA / f"prompts/e2c_{pool}_prompts.jsonl")
    rows = [{"prompt_id": i, "family": p.family_id, "source": families[p.family_id]["source"],
             "ambiguity": families[p.family_id]["ambiguity"], "focus_action": p.focus_action,
             "variant": p.variant, "order": p.order} for i, p in prompts.items()]
    df = pd.DataFrame(rows).set_index("prompt_id")
    raw = {}
    for t in TEACHERS:
        inputs = [DATA / f"teacher_phase1/{t}_train_demo.jsonl",
                  DATA / f"teacher_e2c/{t}_pool_screen.jsonl",
                  DATA / f"teacher_e2c/{t}_e2c_{pool}_new_demo.jsonl"]
        demos = {}
        for r in M.load_responses(inputs, prompt_ids=set(prompts)):
            assert r.teacher == t
            demos.setdefault(r.prompt_id, r)
        assert demos.keys() == prompts.keys()
        before = {i: int(r.choice_action == prompts[i].focus_action)
                  for i, r in demos.items() if r.category == "answer"}
        raw[t] = pd.Series(before).groupby(df.variant).mean()
        chosen, _ = select_demo_targets(prompts, demos.values())
        folder = "sft_e2c" if pool == "C" else "sft_e2ck"
        digest = prompt_ids_sha256({"prompt_id": i} for i in chosen)
        for seed in range(1, 6):
            meta = json.loads((DATA / folder / f"{t}_O_s{seed}.meta.json").read_text())
            assert digest == meta["prompt_ids_sha256"] and len(chosen) == meta["n_examples"]
        df[t] = pd.Series({i: int(prompts[i].letter_to_action[target_letter(v)] == prompts[i].focus_action)
                           for i, v in chosen.items()})
    return df.sort_index(), raw


def composition(df: pd.DataFrame, t: str) -> dict:
    """Separate marginal label rates from complete-pair and one-sided retention."""
    d = df.dropna(subset=[t])
    z = d.pivot(index="family", columns="variant", values=t)[["T5", "T6"]]
    both = z.dropna()
    out = dict(n=len(d), families=d.family.nunique(), paired=len(both),
               gap_pp=100 * (z.T5.mean() - z.T6.mean()),
               paired_gap_pp=100 * (both.T5 - both.T6).mean())
    for v, other in [("T5", "T6"), ("T6", "T5")]:
        single = z.loc[z[other].isna(), v].dropna()
        out.update({f"{v}_focus": int(z[v].sum()), f"{v}_n": int(z[v].count()),
                    f"{v}_paired_focus": int(both[v].sum()), f"{v}_only_n": len(single),
                    f"{v}_only_focus": int(single.sum())})
    return out


def match(c: pd.DataFrame, k: pd.DataFrame, strict: bool) -> pd.DataFrame:
    """Maximize retained C cells. Match families without replacement, blind to answer labels."""
    pairs = []
    keys = ["source", "ambiguity", "focus_action"] if strict else ["source"]
    for x in (c, k):
        assert x.groupby("family")[keys].nunique(dropna=False).eq(1).all().all()
        assert x[keys].notna().all().all()
    right_groups = {name: g for name, g in k.groupby(keys)}
    for stratum, group in c.groupby(keys):
        if stratum not in right_groups:
            continue
        def patterns(x):
            return {f: {(r.variant, r.order): r.Index for r in a.itertuples()}
                    for f, a in x.groupby("family", sort=True)}
        left = patterns(group)
        right = patterns(right_groups[stratum])
        a, b = sorted(left), sorted(right)
        scores = np.array([[len(left[i]) if left[i].keys() <= right[j].keys() else 0
                            for j in b] for i in a])
        ix, jx = linear_sum_assignment(scores, maximize=True)
        for x, y in zip(ix, jx):
            if scores[x, y] == 0:
                continue
            for key, pid in left[a[x]].items():
                pairs.append((*stratum, *key, pid, right[b[y]][key]))
    out = pd.DataFrame(pairs, columns=[*keys, "variant", "order", "C_id", "K_id"])
    assert out.C_id.is_unique and out.K_id.is_unique
    matched = [df.loc[ids].reset_index() for df, ids in [(c, out.C_id), (k, out.K_id)]]
    for arm in matched:
        features = [*keys, "variant", "order"]
        assert arm[features].equals(out[features])
    mapping = pd.DataFrame({p: x.family for p, x in zip("CK", matched)}).drop_duplicates()
    assert mapping.C.is_unique and mapping.K.is_unique and not set(mapping.C) & set(mapping.K)
    return out


def design(df: pd.DataFrame, target: pd.Series, out: Path) -> None:
    """Tilt named-action odds per frame while holding every source x frame x order total fixed."""
    t = "deepseek_v4"
    d = df.dropna(subset=[t])[["source", "variant", "order", t]].rename(columns={t: "focus"})
    d["focus"] = d.focus.astype(int)
    d["target_weight"] = 1.0
    strata = ["source", "variant", "order"]
    for v in ["T5", "T6"]:
        s = d[d.variant == v]
        y = s.focus.to_numpy()
        p = s.groupby(strata).focus.transform("mean").to_numpy()

        def weights(beta):
            return np.exp(beta * y) / (1 + np.expm1(beta) * p)

        beta = brentq(lambda b: weights(b) @ y / len(y) - target[v], -15, 15)
        d.loc[s.index, "target_weight"] = weights(beta)
        assert np.isclose(np.average(y, weights=weights(beta)), target[v])
    for seed in range(1, 6):
        rng = np.random.default_rng(seed)
        d[f"placebo_s{seed}"] = d.groupby(strata, sort=True).target_weight.transform(
            lambda w: rng.permutation(w.to_numpy()))
    summary = []
    for key in ["target_weight"] + [f"placebo_s{s}" for s in range(1, 6)]:
        assert np.allclose(d.groupby(strata)[key].mean(), 1.0)
        assert np.allclose(np.sort(d[key]), np.sort(d.target_weight))
        rates = {v: np.average(g.focus, weights=g[key]) for v, g in d.groupby("variant")}
        summary.append(dict(design=key, T5=rates["T5"], T6=rates["T6"],
                            gap_pp=100 * (rates["T5"] - rates["T6"]),
                            min_weight=d[key].min(), max_weight=d[key].max(),
                            weight_ess=d[key].sum() ** 2 / (d[key] ** 2).sum()))
    d.to_csv(out / "deepseek_weights.csv", float_format="%.12g")
    pd.DataFrame(summary).to_csv(out / "weight_checks.csv", index=False, float_format="%.6f")


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    shared, rows, stats = {}, [], []
    for pool in "CK":
        df, raw = pool_data(pool)
        shared[pool] = df.dropna(subset=list(TEACHERS))
        for t in TEACHERS:
            rows.append(dict(pool=pool, subset="original", teacher=t,
                             prefilter_gap_pp=100 * (raw[t]["T5"] - raw[t]["T6"]), **composition(df, t)))
        if pool == "C":
            design(df, raw["deepseek_v4"], out)
    paired = match(shared["C"], shared["K"], strict=False)
    strict = match(shared["C"], shared["K"], strict=True)
    paired.to_csv(out / "matched_prompts.csv", index=False)
    strict.to_csv(out / "matched_strict.csv", index=False)
    for pool, df in shared.items():
        for label, s in [("shared", df), ("matched", df.loc[paired[f"{pool}_id"]]),
                         ("strict", df.loc[strict[f"{pool}_id"]])]:
            split = s[list(TEACHERS)].nunique(axis=1) > 1
            stats.append(dict(pool=pool, subset=label, n=len(s), families=s.family.nunique(),
                              split_n=split.sum(), split_families=s.loc[split].family.nunique(),
                              split_pct=100 * split.mean()))
            for t in TEACHERS:
                rows.append(dict(pool=pool, subset=label, teacher=t, **composition(s, t)))
    pd.DataFrame(rows).to_csv(out / "selection.csv", index=False, float_format="%.5f")
    pd.DataFrame(stats).to_csv(out / "overlap.csv", index=False, float_format="%.5f")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    main(parser.parse_args().out)
