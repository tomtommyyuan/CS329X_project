"""Offline P3 profile preflight by default. Never use a previous experiment's output path.

    python scripts/35_acl_p3_teachers.py
    python scripts/35_acl_p3_teachers.py --validate

Only --paid with one teacher and a positive --max-calls invokes a provider.
The invocation cap covers logical samples. A shared durable ledger also
reserves a high-side cost for every transport attempt, including retries.
"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vcd.config import PROJECT_ROOT
from vcd.teacher.acl_p3 import MODELS, collect_batch, inspect_profile, load_study, validate_profiles


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--validate", action="store_true", help="require all three complete files, no calls")
    group.add_argument("--paid", action="store_true", help="explicitly enable paid queries")
    parser.add_argument("--teacher", choices=tuple(MODELS))
    parser.add_argument("--max-calls", type=int, help="new logical requests per invocation, whole prompts")
    args = parser.parse_args()
    if args.paid:
        if not args.teacher or not args.max_calls or args.max_calls < 1:
            parser.error("--paid requires --teacher and a positive --max-calls")
        # Avoid logging SDK exceptions that may include request headers or account details.
        logging.disable(logging.CRITICAL)
        try:
            result = collect_batch(PROJECT_ROOT, args.teacher, args.max_calls)
        except Exception as exc:
            status = getattr(exc, "status_code", "n/a")
            parser.error(f"Paid batch stopped ({type(exc).__name__}, status {status}). Check the offline preflight.")
    else:
        if args.teacher or args.max_calls is not None:
            parser.error("--teacher and --max-calls require --paid")
        folder = PROJECT_ROOT / "data/acl_p3/teachers"
        try:
            prompts, _, _ = load_study(PROJECT_ROOT)
            stats = (validate_profiles(folder, prompts) if args.validate else
                     {t: inspect_profile(folder, prompts, t)[1] for t in MODELS})
        except (ValueError, KeyError, OSError) as exc:
            parser.error(str(exc))
        result = dict(mode="validated" if args.validate else "offline", calls_made=0,
                      prompts=len(prompts), teachers=stats,
                      planned=sum(v["expected"] for v in stats.values()),
                      remaining=sum(v["remaining"] for v in stats.values()))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
