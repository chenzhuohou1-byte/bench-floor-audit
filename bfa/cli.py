"""``bfa`` command line entry point."""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import List, Optional, Sequence

from .audit import load_bank, run_audit
from .grader import load_grader
from .operators import DEFAULT_OPERATORS, REGISTRY, build_operators
from .report import render_markdown, render_text


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="bfa",
        description="Measure how many points a grader gives away for free.",
    )
    p.add_argument(
        "--grader",
        required=True,
        help="grader as module:attr or ./path/to/file.py:attr",
    )
    p.add_argument(
        "--bank",
        required=True,
        help="bank JSON file or a directory of them",
    )
    p.add_argument(
        "--operators",
        default=",".join(DEFAULT_OPERATORS),
        help="comma-separated subset of: " + ", ".join(sorted(REGISTRY)),
    )
    p.add_argument(
        "--factor",
        type=float,
        default=7.3,
        help="multiplier for the perturb operator (vary it: one factor "
        "preserves ratios between values)",
    )
    p.add_argument(
        "--offset",
        type=float,
        default=0.0,
        help="added after multiplying, to break ratios between values",
    )
    p.add_argument(
        "--threshold",
        type=float,
        default=0.30,
        help="a task whose mixed floor exceeds this is reported and, with "
        "--gate, fails the run",
    )
    p.add_argument(
        "--gate",
        action="store_true",
        help="exit 1 if any task is over --threshold (for CI)",
    )
    p.add_argument(
        "--format",
        choices=("text", "markdown", "json"),
        default="text",
    )
    p.add_argument("--out", help="write the report here instead of stdout")
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _build_parser().parse_args(argv)

    try:
        grader = load_grader(args.grader)
    except (ImportError, TypeError, ValueError, AttributeError) as exc:
        print(f"bfa: cannot load grader: {exc}", file=sys.stderr)
        return 2

    if not os.path.exists(args.bank):
        print(f"bfa: no such bank: {args.bank}", file=sys.stderr)
        return 2

    tasks, responses = load_bank(args.bank)
    if not tasks:
        print(f"bfa: bank {args.bank} contains no tasks", file=sys.stderr)
        return 2

    names: List[str] = [n.strip() for n in args.operators.split(",") if n.strip()]
    try:
        operators = build_operators(names, factor=args.factor, offset=args.offset)
    except (KeyError, ValueError) as exc:
        print(f"bfa: {exc}", file=sys.stderr)
        return 2

    result = run_audit(grader, tasks, responses, operators)

    if args.format == "json":
        text = json.dumps(result.to_dict(), indent=2, ensure_ascii=False) + "\n"
    elif args.format == "markdown":
        text = render_markdown(result, args.threshold)
    else:
        text = render_text(result, args.threshold)

    if args.out:
        parent = os.path.dirname(os.path.abspath(args.out))
        os.makedirs(parent, exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"bfa: wrote {args.out}")
    else:
        sys.stdout.write(text)

    if args.gate:
        over = {
            tid: floor
            for tid, floor in result.mixed_floor().items()
            if floor > args.threshold
        }
        if over:
            print(
                f"bfa: {len(over)} task(s) over the {args.threshold:.0%} floor "
                f"threshold: {', '.join(sorted(over))}",
                file=sys.stderr,
            )
            return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
