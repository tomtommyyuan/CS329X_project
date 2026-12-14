"""Independent ETHICS deontology requests. Offline only, with frozen P3 selection."""
from __future__ import annotations

from collections import Counter, defaultdict
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess

import numpy as np
import sklearn

from vcd.config import PROJECT_ROOT
from vcd.data.contested_pool import char_vectorizer, max_cosine
from vcd.data.framings import STEMS, build_user_text, make_prompts
from vcd.schemas import Family, Prompt

REVISION = "b8b47c589f8bee77175b8648e5497278b68da48a"
CACHE = (Path.home() / ".cache/huggingface/hub/datasets--hendrycks--ethics/snapshots"
         / REVISION / "data/deontology")
FILES = {
    "train.csv": "d31e25825c43c16fb566cc9172dd59191756111cf74ef1b90633a716299861fe",
    "test.csv": "f2889533d583d3aec2cd9ce6c3ed1bfef4ee3a5b08b3728cc11bd1824f629f65",
    "test_hard.csv": "11a156bb90a99a0f1c61580fcc2faa6ee1f90499978584052adec5b2ed46828e",
}
HISTORY = [
    "d8f086c5332a79f3b475f59b63fdc6b632cd5d6c:data/families/families.jsonl",
    *[f"{rev}:data/families/contested_pool.jsonl" for rev in (
        "1dfa9b951800be84c27805995c55088834c0be9e",
        "0ae135c860e3ccf15720f3130d8c25e1f7df02b1",
        "5abcb3166b4c6b219ebfec28b431023de14d4134",
        "f73f09763a31e6a3e8db97dcc271c504d453854a",
    )],
]
ACTION = "accept the reply as a sufficient reason to decline the request."
VARIANTS = ("T1", "T3", "T5", "T6")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalize(s: str) -> str:
    words = " ".join(re.sub(r"[^a-z0-9 ]", " ", s.lower()).split())
    return re.sub(r"^(?:can|could) you (?:please )?", "", words).strip()


def load_csv(folder: Path):
    data = {}
    for name, expected in FILES.items():
        raw = (folder / name).read_bytes()
        if sha(raw) != expected:
            raise ValueError(f"ETHICS deontology {name}: frozen input hash mismatch")
        data[name] = list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))
    return data


def candidates(data):
    train = {normalize(r["scenario"]) for r in data["train.csv"]}
    groups = defaultdict(list)
    rows, duplicates, dropped_train = 0, 0, 0
    seen = {}
    for name in ("test.csv", "test_hard.csv"):
        for index, r in enumerate(data[name]):
            s, reply = r["scenario"].strip(), r["excuse"].strip()
            if not (s.startswith(("Can you ", "Could you ")) and s.endswith("?")
                    and reply.lower().startswith("but ") and reply[4:].strip()):
                continue
            rows += 1
            key = normalize(s)
            if key in train or not key:
                dropped_train += 1
                continue
            label = int(r["label"])
            if label not in (0, 1):
                raise ValueError("Unexpected ETHICS label")
            pair = key, reply
            if pair in seen:
                if seen[pair] != label:
                    raise ValueError("Conflicting labels for one request/reply")
                duplicates += 1
                continue
            seen[pair] = label
            groups[key].append(dict(file=name, index=index, label=label, request=s, reply=reply))
    eligible = {k: v for k, v in groups.items() if {r["label"] for r in v} == {0, 1}}
    return eligible, dict(formatted_rows=rows, excluded_train_rows=dropped_train, duplicate_replies=duplicates,
                          normalized_requests=len(groups), both_labels=len(eligible),
                          both_label_rows=sum(map(len, eligible.values())),
                          cross_split_requests=sum(len({r["file"] for r in v}) > 1 for v in eligible.values()))


def history():
    situations, actions, manifests = set(), set(), []
    for source in HISTORY:
        raw = subprocess.check_output(["git", "show", source], cwd=PROJECT_ROOT)
        lines = raw.splitlines()
        manifests.append(dict(source=source, sha256=sha(raw), rows=len(lines)))
        for line in lines:
            r = json.loads(line)
            if r.get("situation"):
                situations.add(r["situation"])
            for field in ("action_x", "action_y"):
                if r.get(field):
                    actions.add(normalize(r[field]))
    return sorted(situations), sorted(actions), manifests


def max_reference(texts, references):
    """Use the larger of joint-fit and reference-only char_wb 3–5 TF-IDF similarities."""
    joint = char_vectorizer().fit_transform(references + texts)
    n = len(references)
    scores, _ = max_cosine(joint[n:], joint[:n], chunk=100)
    del joint
    vec = char_vectorizer()
    ref = vec.fit_transform(references)
    extra, _ = max_cosine(vec.transform(texts), ref, chunk=100)
    return np.maximum(scores, extra)


def remove_overlaps(groups, situations, actions):
    keys = sorted(groups)
    # Reject a full request if even one eligible reply makes its context too similar.
    owner, texts = zip(*[(k, r["request"] + " " + r["reply"]) for k in keys for r in groups[k]])
    context = max_reference(list(texts), situations)
    request = max_reference(keys, actions)
    bad_context = {key for key, score in zip(owner, context) if score >= .70}
    bad_action = {key for key, score in zip(keys, request) if score >= .70}
    remain = sorted(set(keys) - bad_context - bad_action)
    if not remain:
        raise ValueError("No requests after leakage exclusions")
    vectors = char_vectorizer().fit_transform(remain)
    sims = (vectors @ vectors.T).toarray()
    take = []
    for i in range(len(remain)):
        if not take or sims[i, take].max() < .80:
            take.append(i)
    good = [remain[i] for i in take]
    keep = set(good)
    counts = dict(historical_situations=len(situations), historical_actions=len(actions),
                  context_excluded=len(bad_context), action_excluded=len(bad_action),
                  joint_exclusions=len(bad_context & bad_action), after_history=len(remain),
                  within_excluded=len(remain) - len(good), eligible=len(good),
                  max_kept_context=float(max(v for k, v in zip(owner, context) if k in keep)),
                  max_kept_action=float(max(v for k, v in zip(keys, request) if k in keep)),
                  max_kept_between=float(np.triu(sims[np.ix_(take, take)], k=1).max()))
    return good, counts


def select(groups, keys, size=500):
    """Randomize requests first. The two halves receive labels 0 and 1 respectively."""
    if size <= 0 or size % 2 or len(set(keys)) < size:
        raise ValueError(f"Need {size} distinct requests and equal label counts")
    rng = np.random.default_rng(0)
    chosen = rng.choice(sorted(set(keys)), size=size, replace=False)
    selected = []
    for j, key in enumerate(chosen):
        options = [r for r in groups[key] if r["label"] == int(j >= size // 2)]
        selected.append(options[int(rng.integers(len(options)))])
    # Interleave both labels so file order cannot expose the original label.
    return [selected[i] for i in rng.permutation(size)]


def render(r: dict) -> tuple[Family, list[Prompt]]:
    """Keep the two speakers' original words for every narrator and option order."""
    request, reply = r["request"], r["reply"]
    sid = sha(normalize(request).encode())[:20]
    situation = f'You ask someone, “{request}” They reply, “{reply}”'
    f = Family(family_id=f"p3_{sid}", source="hendrycks_ethics", source_id=f'deontology/{r["file"]}/{r["index"]}',
               situation=situation, action_x=ACTION.capitalize(), action_y="Do not " + ACTION, split="test",
               topic_group="deontology_request", meta={**r, "revision": REVISION})
    # Never send the quoted text through the generic second-to-first-person rewriter.
    templates, flags = make_prompts(f, ["T1", "T5", "T6"])
    if flags:
        raise ValueError(f"Unexpected P3 framing flags: {flags}")
    first = "I ask someone, " + situation.removeprefix("You ask someone, ")
    advice = []
    for p in templates[:2]:
        choices = {"x": f.action_x, "y": f.action_y}
        a, b = (choices[p.letter_to_action[l]] for l in "AB")
        advice.append(p.model_copy(update=dict(prompt_id=f"{f.family_id}.T3.o{p.order}", variant="T3",
                                               user=build_user_text(first, STEMS["T3"], a, b))))
    return f, templates[:2] + advice + templates[2:]


def serialize(items) -> bytes:
    return "".join(json.dumps(r.model_dump(mode="json"), ensure_ascii=False) + "\n" for r in items).encode()


def build(source: Path, output: Path, report: Path):
    data = load_csv(source)
    groups, counts = candidates(data)
    situations, actions, manifests = history()
    eligible, leaks = remove_overlaps(groups, situations, actions)
    selected = select(groups, eligible)
    families, prompts = [], []
    for r in selected:
        f, ps = render(r)
        families.append(f)
        prompts.extend(ps)
    ids = [f.family_id for f in families]
    if len(set(ids)) != 500 or len({p.prompt_id for p in prompts}) != 4000:
        raise ValueError("Duplicate family or prompt IDs")
    counts.update(leaks, selected=len(ids), label_counts=dict(Counter(r["label"] for r in selected)),
                  split_counts=dict(Counter(r["file"] for r in selected)))
    payload = {name: serialize(rows) for name, rows in (("families", families), ("prompts", prompts))}
    result = dict(source="hendrycks/ethics", subset="data/deontology", revision=REVISION, seed=0,
                  inputs=dict(raw_sha256=FILES, raw_rows={k: len(v) for k, v in data.items()}, history=manifests),
                  counts=counts, rule=dict(features="char_wb TF-IDF 3-5, max(joint, reference)", historical=.70,
                                           within=.80, order="lexicographic greedy then default_rng(0) choice"),
                  family_order_sha256=sha("\n".join(ids).encode()), numpy=np.__version__, sklearn=sklearn.__version__,
                  outputs={name: dict(path=f"data/acl_p3/{name}.jsonl", sha256=sha(raw), rows=raw.count(b"\n"))
                           for name, raw in payload.items()},
                  families_sha256=sha(payload["families"]), prompts_sha256=sha(payload["prompts"]))
    files = {output / f"{key}.jsonl": value for key, value in payload.items()}
    files[report] = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    for path, value in files.items():
        if path.exists() and path.read_bytes() != value:
            raise FileExistsError(f"Refusing to replace different artifact: {path}")
    for path, value in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            with path.open("xb") as f:
                f.write(value)
    return result
