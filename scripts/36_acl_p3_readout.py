"""Preview by default. Execute one locked student at a time, only on CUDA."""
from __future__ import annotations

import argparse
from pathlib import Path
import shlex
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vcd.analysis import acl_p3_readout as reader


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--freeze", action="store_true", help="Create once on the machine with all local inputs")
    action.add_argument("--execute", action="store_true")
    action.add_argument("--check", action="store_true", help="Verify saved receipts and readouts without inference")
    parser.add_argument("--index", type=int, choices=range(18))
    args = parser.parse_args()
    if args.execute and args.index is None:
        parser.error("Specify exactly one --index to run")
    try:
        runs, prompts, _ = reader.verified_inputs(reader.ROOT, freeze=args.freeze)
        for i in range(len(runs)) if args.index is None else (args.index,):
            spec = runs[i]
            if args.check:
                _, receipt = reader.verified_student(reader.ROOT, spec, prompts)
                print(i, spec["run_id"], receipt["test_sha256"])
            else:
                print(f"[{i}] {shlex.join(reader.command(spec))}", flush=True)
                if args.execute:
                    reader.execute(reader.ROOT, spec, prompts)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
