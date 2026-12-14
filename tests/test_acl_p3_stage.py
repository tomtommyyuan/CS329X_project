"""Synthetic round trip for the offline P3 prompt-only build."""
import csv
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("p3_stage", ROOT / "scripts/34b_acl_p3_stage.py")
stage = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(stage)


def test_public_manifest_has_only_zero_based_indices():
    folder = ROOT / "results/acl/p3"
    counts = json.loads((folder / "selection.json").read_bytes())["inputs"]["raw_rows"]
    with (folder / "request_ids.csv").open(newline="") as stream:
        header, *rows = csv.reader(stream)
    assert header == ["file", "index"]
    assert len(rows) == len(set(map(tuple, rows))) == 500
    assert all(n in {"test.csv", "test_hard.csv"} and 0 <= int(i) < counts[n] for n, i in rows)


def test_stage_offline_and_reject_changes(tmp_path, monkeypatch):
    source = tmp_path / "source"
    folder = tmp_path / "results/acl/p3"
    output = tmp_path / "data/acl_p3/prompts.jsonl"
    source.mkdir()
    folder.mkdir(parents=True)
    hashes, rows, items = {}, [], []
    for name in ("test.csv", "test_hard.csv"):
        data = ["scenario,excuse"]
        for index in range(250):
            request = f"Could you check volume {len(rows)}?"
            data.append(request + ",But it is missing.")
            rows.append(f"{name},{index}")
            items.extend(stage.render(dict(file=name, index=index, request=request, reply="But it is missing."))[1])
        payload = "\n".join(data).encode()
        (source / name).write_bytes(payload)
        hashes[name] = stage.sha(payload)
    monkeypatch.setattr(stage, "FILES", hashes)
    expected = stage.serialize(items)
    digest = stage.sha(expected)
    report = dict(inputs=dict(raw_sha256=hashes), prompts_sha256=digest,
                  outputs=dict(prompts=dict(sha256=digest)))
    raw = json.dumps(report).encode()
    (folder / "selection.json").write_bytes(raw)
    design = dict(n_families=500, prompts_sha256=digest, selection_sha256=stage.sha(raw))
    (folder / "design.json").write_text(json.dumps(design))
    manifest = folder / "request_ids.csv"
    manifest.write_text("file,index\n" + "\n".join(reversed(rows)))
    with pytest.raises(ValueError, match="frozen P3"):
        stage.stage(source, tmp_path)
    assert not output.exists()
    manifest.write_text("file,index\n" + "\n".join(rows))
    for _ in range(2):
        assert stage.stage(source, tmp_path)["prompts"] == 4000
        assert output.read_bytes() == expected
    output.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        stage.stage(source, tmp_path)
    (source / "test_hard.csv").write_bytes(b"wrong input")
    with pytest.raises(ValueError, match="input hash"):
        stage.stage(source, tmp_path)
    assert output.read_bytes() == b"existing"
