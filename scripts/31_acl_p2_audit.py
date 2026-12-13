"""Prepare two private blind forms, or summarize completed forms without publishing item data."""
from __future__ import annotations

import argparse
from pathlib import Path

from vcd.analysis.acl_audit import CONTEXT, ROOT, export, score


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("export", help="Create private blank forms and freeze the public design")
    evaluate = commands.add_parser("score", help="Validate both completed forms and aggregate ratings")
    public = ROOT / "results/acl/p2"
    for command in (make, evaluate):
        command.add_argument("--families", type=Path, default=ROOT / "results/acl/p0/inputs/stress_families.csv")
    make.add_argument("--out", type=Path, required=True, help="Private directory, outside version control")
    make.add_argument("--public-dir", type=Path, default=public, help="Design output directory")
    make.add_argument("--reuse-key", type=Path, help="Regenerate blank forms from an existing private key")
    evaluate.add_argument("--out", type=Path, default=public)
    evaluate.add_argument("--key", type=Path, required=True)
    evaluate.add_argument("--ratings", type=Path, nargs=2, required=True, metavar=("A", "B"))
    evaluate.add_argument("--adjudication", type=Path, help="Completed private disputes.csv, after independent scoring")
    evaluate.add_argument("--context", type=Path, help="Public-safe anonymous JSON, one string for each of "
                          + ", ".join(CONTEXT))
    args = parser.parse_args()
    try:
        if args.command == "export":
            export(args.families, args.out, args.public_dir, args.reuse_key)
            print("60 cases per reviewer. Give each reviewer only their individual CSV and audit_instructions.md.")
        else:
            score(args.families, args.key, *args.ratings, args.out, args.adjudication, args.context)
            print("Scored 480 ratings. See audit_summary.csv and audit_summary.md. Disputes stay beside the key.")
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
