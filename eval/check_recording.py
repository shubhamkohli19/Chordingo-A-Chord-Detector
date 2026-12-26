#!/usr/bin/env python3
"""Check a recording against its chord sheet before you trust the labels.

    python eval/check_recording.py r01

Looks for data/recordings/audio/r01.flac (or .wav, .ogg, .mp3) and the sheet
data/recordings/sheets/r01.txt, then reports:

* the level of the recording, and whether it clips;
* where the first strum falls, to help you set lead_in in the sheet;
* whether the notes land on the bar lines the sheet predicts (so bpm and lead_in are right);
* which labelled chords do not match the notes you actually played (a typo in the sheet).

The checks are rough. They never change a label; anything flagged is for you to listen to.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

from chordingo_eval import audio_check, sheets

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIR = REPO_ROOT / "data" / "recordings"
AUDIO_EXTENSIONS = (".flac", ".wav", ".ogg", ".mp3")

LEAD_IN_TOLERANCE_SECONDS = 0.05
BAR_TOLERANCE_MS = 100.0


def find_audio(directory: Path, clip_id: str) -> Path | None:
    for extension in AUDIO_EXTENSIONS:
        candidate = directory / f"{clip_id}{extension}"
        if candidate.is_file():
            return candidate
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("id", help="clip id, for example r01")
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR, help="the recordings folder (default: data/recordings)")
    parser.add_argument("--audio", type=Path, help="audio file to use instead of looking in <dir>/audio/")
    args = parser.parse_args(argv)

    try:
        sheet = sheets.load_sheet(args.dir / "sheets" / f"{args.id}.txt")
        audio_path = args.audio or find_audio(args.dir / "audio", args.id)
        if audio_path is None or not audio_path.is_file():
            print(f"error: no audio for {args.id}: put it at {args.dir / 'audio' / (args.id + '.flac')}", file=sys.stderr)
            return 2
        samples, rate = audio_check.load_audio_mono(audio_path)
        stats = audio_check.audio_stats(samples, rate)
    except (sheets.SheetError, audio_check.AudioError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    warnings = 0
    print(f"{sheet.id}: {sheet.group}, {sheet.split}, {sheet.bpm:g} bpm, {len(sheet.bars)} bars of {sheet.beats_per_bar}, "
          f"capo {sheet.capo}, lead_in {sheet.lead_in:g} s")
    print(f"Audio: {audio_path.name}, {stats.seconds:.1f} s, peak {stats.peak_dbfs:.1f} dBFS, "
          f"average level {stats.rms_dbfs:.1f} dBFS, {100 * stats.clipped_fraction:.2f}% of samples near full scale")
    if stats.clipped_fraction > 0.001:
        warnings += 1
        print("  WARNING: the recording clips. Record again with the phone further away or the guitar quieter.")
    if stats.peak_dbfs < -30:
        warnings += 1
        print("  WARNING: the recording is very quiet. Move the phone closer.")
    if sheet.duration_seconds > stats.seconds + 0.5:
        warnings += 1
        print(f"  WARNING: the sheet runs {sheet.duration_seconds:.1f} s but the audio is {stats.seconds:.1f} s. "
              "Too many bars, or bpm or lead_in is wrong.")

    strength, times = audio_check.onset_strength(samples, rate)
    onset = audio_check.first_onset(strength, times)
    print()
    if onset is None:
        warnings += 1
        print("Lead-in: no clear strum found.")
    else:
        difference = onset - sheet.lead_in
        verdict = "ok" if abs(difference) <= LEAD_IN_TOLERANCE_SECONDS else f"try lead_in: {onset:.2f}"
        print(f"Lead-in: first strum at {onset:.2f} s, sheet says {sheet.lead_in:g} s ({1000 * difference:+.0f} ms): {verdict}")
        warnings += verdict != "ok"

    offsets = audio_check.bar_alignment(strength, times, sheet.lead_in, sheet.seconds_per_bar, len(sheet.bars))
    found = [(bar + 1, ms) for bar, ms in enumerate(offsets) if ms is not None]
    if found:
        median = float(np.median([ms for _, ms in found]))
        late = [(bar, ms) for bar, ms in found if abs(ms - median) > BAR_TOLERANCE_MS]
        print(f"Bar lines: onsets found near {len(found)} of {len(offsets)}; typical offset {median:+.0f} ms "
              f"(a constant offset of 10 to 40 ms is normal)")
        for bar, ms in late:
            warnings += 1
            print(f"  WARNING: bar {bar} is {ms - median:+.0f} ms away from the others. Did the tempo drift, or is bpm slightly off?")
        if len(found) < len(offsets) / 2:
            print("  Note: few onsets near bar lines. That is fine for fingerpicking or held chords; check by ear.")
    else:
        warnings += 1
        print("Bar lines: no onsets near any bar line. bpm or lead_in is probably wrong.")

    fits = audio_check.check_chords(samples, rate, sheets.label_segments(sheet))
    disagree = [f for f in fits if not f.agrees]
    print(f"\nChords: the sheet's chord fits the audio best in {len(fits) - len(disagree)} of {len(fits)} segments")
    for fit in disagree:
        warnings += 1
        print(f"  REVIEW {fit.start:6.1f}-{fit.end:5.1f} s: sheet says {fit.label}, the audio fits {fit.best_label} best "
              f"({fit.label} is number {fit.rank}; similarity {fit.label_similarity:.2f} against {fit.best_similarity:.2f})")
    if disagree:
        print("  Listen to those bars. If the sheet is right, nothing to do: guitar with voice and open strings often fools this check.")

    print(f"\n{'Nothing to fix.' if not warnings else f'{warnings} thing(s) to look at.'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
