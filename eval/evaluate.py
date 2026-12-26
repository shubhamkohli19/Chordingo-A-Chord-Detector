#!/usr/bin/env python3
"""Score chord estimates against the reference labels (weighted chord symbol recall, WCSR).

Compare two .lab files:

    python eval/evaluate.py --ref data/synthetic/lab/p01.lab --est out/p01.lab

Score a folder of estimates (one <clip>.lab per clip, named like the reference):

    python eval/evaluate.py --est-dir out/lab                 # dev clips
    python eval/evaluate.py --est-dir out/lab --json results/row1.json --crosscheck

The test clips are for one final run only (Day 12). Asking for them needs
--final, so you cannot score them by accident while tuning.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from chordingo_eval import evaluation, index, labio, metrics

REPO_ROOT = Path(__file__).resolve().parents[1]


def _score_pair(ref_path: Path, est_path: Path) -> int:
    score = metrics.score(labio.read_lab(ref_path), labio.read_lab(est_path))
    print(f"WCSR {score.wcsr:.4f}  ({score.matched_seconds:.2f} s correct of {score.total_seconds:.2f} s)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ref", type=Path, help="reference .lab file (pair mode)")
    parser.add_argument("--est", type=Path, help="estimated .lab file (pair mode)")
    parser.add_argument("--est-dir", type=Path, help="folder with one estimated <clip>.lab per clip")
    parser.add_argument("--data-dir", type=Path, default=REPO_ROOT / "data", help="folder with synthetic/ and recordings/")
    parser.add_argument("--split", choices=("dev", "test", "all"), default="dev", help="which clips to score (default: dev)")
    parser.add_argument("--final", action="store_true", help="confirm that this is the one final run on the test clips")
    parser.add_argument("--json", type=Path, help="also write the results to this file")
    parser.add_argument("--crosscheck", action="store_true", help="recompute every clip with mir_eval and fail on a difference")
    parser.add_argument("--quiet", action="store_true", help="print only the group table")
    args = parser.parse_args(argv)

    try:
        if args.ref or args.est:
            if not (args.ref and args.est) or args.est_dir:
                parser.error("pair mode needs both --ref and --est, and cannot be combined with --est-dir")
            return _score_pair(args.ref, args.est)

        if not args.est_dir:
            parser.error("give --ref and --est, or --est-dir")
        if args.split != "dev" and not args.final:
            parser.error(
                f"--split {args.split} scores the test clips. They are meant for one final run: add --final if this is it."
            )

        entries = index.select(index.load_entries(args.data_dir), args.split)
        if not entries:
            parser.error(f"no {args.split} clips found under {args.data_dir}")
        results = evaluation.evaluate_clips(entries, args.est_dir)

        if args.split != "dev":
            print(f"FINAL RUN on the {args.split} clips\n")
        if not args.quiet:
            print(evaluation.format_clip_table(results))
            print()
        print(evaluation.format_group_table(results))
        if args.crosscheck:
            worst = evaluation.crosscheck_with_mir_eval(results, args.est_dir)
            print(f"\nChecked against mir_eval: all {len(results)} clips agree (largest difference {worst:.1e}).")
        if args.json:
            args.json.parent.mkdir(parents=True, exist_ok=True)
            args.json.write_text(evaluation.to_json(results, args.split), encoding="utf-8", newline="\n")
            print(f"\nWrote {args.json}")
        return 0
    except (labio.LabError, evaluation.EvaluationError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
