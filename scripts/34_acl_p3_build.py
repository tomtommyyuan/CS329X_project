"""Construct the independent 500-request P3 set from a pinned local HF snapshot and Git history."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vcd.data.acl_p3 import CACHE, build


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", type=Path, default=CACHE, help="directory containing train/test/test_hard CSVs")
    ap.add_argument("--out", type=Path, default=Path("data/acl_p3"))
    ap.add_argument("--report", type=Path, default=Path("results/acl/p3/selection.json"))
    args = ap.parse_args()
    report = build(args.source, args.out, args.report)
    print(report["counts"])
    print(report["outputs"])


if __name__ == "__main__":
    main()
