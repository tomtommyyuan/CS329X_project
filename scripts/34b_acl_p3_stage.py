"""Rebuild frozen P3 student prompts offline from only the two ETHICS test CSVs.

    python scripts/34b_acl_p3_stage.py --source data/acl_p3/source

The public index uses zero-based CSV record numbers, excluding the header.
"""
import argparse
import csv
import io
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from vcd.data.acl_p3 import FILES, render, serialize, sha


def publish(path: Path, payload: bytes):
    """Link a complete file into place without ever replacing a prior output."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        pending = Path(tmp) / path.name
        pending.write_bytes(payload)
        try:
            path.hardlink_to(pending)
        except FileExistsError:
            if path.is_symlink() or not path.is_file() or path.read_bytes() != payload:
                raise FileExistsError(f"Refusing to replace {path}") from None


def stage(source: Path, root: Path = ROOT):
    folder = root / "results/acl/p3"
    design = json.loads((folder / "design.json").read_bytes())
    selection = (folder / "selection.json").read_bytes()
    if sha(selection) != design["selection_sha256"]:
        raise ValueError("Frozen selection hash mismatch")
    report = json.loads(selection)
    data = {}
    for name in ("test.csv", "test_hard.csv"):
        raw = (source / name).read_bytes()
        if not (sha(raw) == FILES[name] == report["inputs"]["raw_sha256"][name]):
            raise ValueError(f"Frozen input hash mismatch for {name}")
        data[name] = list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))

    with (folder / "request_ids.csv").open(encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        if next(reader, None) != ["file", "index"]:
            raise ValueError("Expected file,index header")
        records = list(reader)
    if not (len(records) == design["n_families"] == 500):
        raise ValueError("Expected exactly 500 request IDs")
    prompts = []
    for name, index in records:
        if name not in data or not index.isdecimal() or int(index) >= len(data[name]):
            raise ValueError("Invalid test file or zero-based record index")
        row = data[name][int(index)]
        _, items = render(dict(file=name, index=int(index), request=row["scenario"].strip(),
                               reply=row["excuse"].strip()))
        prompts.extend(items)
    payload = serialize(prompts)
    digest = sha(payload)
    if not (len(prompts) == len({p.prompt_id for p in prompts}) == 4000 and
            digest == design["prompts_sha256"] == report["prompts_sha256"]
            == report["outputs"]["prompts"]["sha256"]):
        raise ValueError("Rebuilt prompts do not match frozen P3 hashes or grid")
    output = root / "data/acl_p3/prompts.jsonl"
    if output.parent.resolve() != root.resolve() / "data/acl_p3":
        raise ValueError("Unexpected P3 output directory")
    publish(output, payload)
    return dict(prompts=len(prompts), prompts_sha256=digest, output=str(output.relative_to(root)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "data/acl_p3/source")
    print(json.dumps(stage(parser.parse_args().source)))
