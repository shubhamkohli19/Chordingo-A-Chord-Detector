#!/usr/bin/env python3
"""Turn the chord sheets of your recordings into .lab label files.

    python eval/make_recording_labels.py            # every sheet in data/recordings/sheets/
    python eval/make_recording_labels.py r01 r02    # only these
    python eval/make_recording_labels.py --check    # change nothing; fail if a .lab file is out of date

Reads data/recordings/sheets/<id>.txt and writes data/recordings/lab/<id>.lab.
Sheets whose names start with an underscore are examples and are skipped.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from chordingo_eval import labio, sheets

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIR = REPO_ROOT / "data" / "recordings"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("ids", nargs="*", help="clip ids to process (default: all sheets)")
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR, help="the recordings folder (default: data/recordings)")
    parser.add_argument("--check", action="store_true", help="do not write; exit 1 if any .lab file differs from its sheet")
    args = parser.parse_args(argv)

    sheet_paths = sheets.find_sheets(args.dir / "sheets")
    if args.ids:
        wanted = set(args.ids)
        unknown = wanted - {p.stem for p in sheet_paths}
        if unknown:
            print(f"error: no sheet for: {', '.join(sorted(unknown))}", file=sys.stderr)
            return 2
        sheet_paths = [p for p in sheet_paths if p.stem in wanted]
    if not sheet_paths:
        print(f"No sheets found in {args.dir / 'sheets'}. Copy data/recordings/sheets/_example.txt to r01.txt there and edit it.")
        return 0

    out_dir = args.dir / "lab"
    stale = []
    print(f"{'id':<6} {'group':<12} {'split':<5} {'bpm':>5} {'bars':>4} {'chords':>6} {'lead_in':>8} {'capo':>4} {'seconds':>8}")
    for path in sheet_paths:
        try:
            sheet = sheets.load_sheet(path)
        except sheets.SheetError as error:
            print(f"error: {error}", file=sys.stderr)
            return 2
        text = labio.format_lab(sheets.label_segments(sheet))
        target = out_dir / f"{sheet.id}.lab"
        if args.check:
            if not target.is_file() or target.read_text(encoding="utf-8") != text:
                stale.append(target.name)
        else:
            out_dir.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8", newline="\n")
        print(
            f"{sheet.id:<6} {sheet.group:<12} {sheet.split:<5} {sheet.bpm:>5g} {len(sheet.bars):>4} "
            f"{sheet.chord_count:>6} {sheet.lead_in:>8.2f} {sheet.capo:>4} {sheet.duration_seconds:>8.1f}"
        )

    if args.check:
        if stale:
            print(f"\nOut of date: {', '.join(stale)}. Run: python eval/make_recording_labels.py", file=sys.stderr)
            return 1
        print(f"\nAll {len(sheet_paths)} label files match their sheets.")
    else:
        print(f"\nWrote {len(sheet_paths)} label file(s) to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
