#!/usr/bin/env python3
"""Render the synthetic MIDI files to WAV audio with FluidSynth.

    python eval/render_audio.py                 # every clip
    python eval/render_audio.py --ids p01 p04   # only these progressions (with and without drums)

The WAV files go to data/synthetic/wav/ and are git-ignored; they can always be
regenerated. Needs FluidSynth and a General MIDI SoundFont (on Debian, Ubuntu or
WSL: sudo apt-get install fluidsynth fluid-soundfont-gm).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from chordingo_eval import render

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIR = REPO_ROOT / "data" / "synthetic"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mid-dir", type=Path, default=DEFAULT_DIR / "mid")
    parser.add_argument("--wav-dir", type=Path, default=DEFAULT_DIR / "wav")
    parser.add_argument("--soundfont", type=Path, help=f"SoundFont file (default: ${render.SOUNDFONT_ENV} or a standard location)")
    parser.add_argument("--sample-rate", type=int, default=44100)
    parser.add_argument("--gain", type=float, default=0.8)
    parser.add_argument("--ids", nargs="*", help="progression ids to render, for example p01 p04")
    parser.add_argument("--force", action="store_true", help="re-render files that already exist and are up to date")
    args = parser.parse_args(argv)

    try:
        fluidsynth = render.find_fluidsynth()
        soundfont = render.find_soundfont(args.soundfont)
        midis = render.select_midis(args.mid_dir, args.ids)
        if not midis:
            raise render.RenderError(f"no .mid files in {args.mid_dir}; run eval/make_dataset.py first")

        print(f"SoundFont: {soundfont}")
        for midi in midis:
            wav = args.wav_dir / f"{midi.stem}.wav"
            if wav.is_file() and wav.stat().st_mtime >= midi.stat().st_mtime and not args.force:
                print(f"{midi.stem:<10} up to date")
                continue
            render.render_midi(midi, wav, soundfont, args.sample_rate, args.gain, fluidsynth)
            print(f"{midi.stem:<10} {render.wav_duration_seconds(wav):6.1f} s  ->  {wav}")
    except render.RenderError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
