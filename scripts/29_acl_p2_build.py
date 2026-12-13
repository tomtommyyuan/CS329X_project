"""Build all 18 strict P2 files and verify lengths with the cached Qwen tokenizer."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vcd.train.acl_matched import build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=Path, default=Path("results/acl/p0/inputs/matched_strict.csv"))
    parser.add_argument("--seeds", choices=["1,2,3"], default="1,2,3", help="frozen seed set")
    parser.add_argument("--data-root", type=Path, default=Path("data"))
    parser.add_argument("--out-root", type=Path, default=Path("data"))
    parser.add_argument("--results", type=Path, default=Path("results/acl/p2"))
    args = parser.parse_args()
    os.environ["HF_HUB_OFFLINE"] = "1"
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen3-4B-Base", local_files_only=True)
    table = build(args.data_root, args.pairs, args.out_root, args.results, tokenizer)
    for row in table:
        print(row["pool"], row["teacher"], "rows", row["n"], "targets incl. EOS", row["n_target_tokens"],
              "max sequence", row["max_total_tokens"], "lone", row["lone_cells"])


if __name__ == "__main__":
    main()
