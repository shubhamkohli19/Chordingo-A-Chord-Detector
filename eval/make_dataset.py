#!/usr/bin/env python3
"""Generate the synthetic dataset (MIDI files and .lab labels) from the manifest.

    python eval/make_dataset.py

Writes data/synthetic/mid/<clip>.mid and data/synthetic/lab/<clip>.lab. The
output is deterministic, so rerunning it leaves the committed files unchanged.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from chordingo_eval import dataset

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIR = REPO_ROOT / "data" / "synthetic"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_DIR / "manifest.json")
    parser.add_argument("--out", type=Path, default=DEFAULT_DIR, help="folder that receives mid/ and lab/")
    args = parser.parse_args(argv)

    progressions = dataset.load_manifest(args.manifest)
    written = dataset.write_dataset(progressions, args.out)

    print(f"{'id':<5} {'key':<9} {'split':<5} {'bpm':>4} {'style':<9} {'prog':>4} {'detune':>6} {'seconds':>8}")
    for p in progressions:
        print(
            f"{p.id:<5} {p.key_label:<9} {p.split:<5} {p.bpm:>4} {p.style:<9} {p.program:>4} "
            f"{p.detune_cents:>6} {p.duration_seconds:>8.1f}"
        )
    print(f"\nWrote {len(written)} clips ({len(progressions)} progressions, with and without drums) to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
