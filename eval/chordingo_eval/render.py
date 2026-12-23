"""Render MIDI files to WAV with FluidSynth."""

from __future__ import annotations

import os
import shutil
import subprocess
import wave
from pathlib import Path

SOUNDFONT_ENV = "CHORDINGO_SOUNDFONT"

# FluidR3_GM comes first so every machine renders with the same SoundFont when it
# is installed (Debian and Ubuntu package: fluid-soundfont-gm).
SOUNDFONT_CANDIDATES = (
    "/usr/share/sounds/sf2/FluidR3_GM.sf2",
    "/usr/share/soundfonts/FluidR3_GM.sf2",
    "/usr/share/sounds/sf2/default-GM.sf2",
    "/usr/share/soundfonts/default.sf2",
)


class RenderError(RuntimeError):
    """FluidSynth or the SoundFont is missing, or a render failed."""


def find_fluidsynth() -> str:
    path = shutil.which("fluidsynth")
    if path is None:
        raise RenderError(
            "FluidSynth was not found on PATH. On Debian/Ubuntu (or WSL) install it with "
            "'sudo apt-get install fluidsynth fluid-soundfont-gm'."
        )
    return path


def find_soundfont(explicit: str | Path | None = None) -> Path:
    """The SoundFont to use: the explicit path, else $CHORDINGO_SOUNDFONT, else a known location."""
    choices = [explicit, os.environ.get(SOUNDFONT_ENV), *SOUNDFONT_CANDIDATES]
    for choice in choices:
        if choice and Path(choice).is_file():
            return Path(choice)
    raise RenderError(
        f"No SoundFont found. Pass --soundfont, or set {SOUNDFONT_ENV}, or install fluid-soundfont-gm."
    )


def render_midi(
    midi_path: str | Path,
    wav_path: str | Path,
    soundfont: str | Path,
    sample_rate: int = 44100,
    gain: float = 0.8,
    fluidsynth: str | None = None,
) -> None:
    """Render one MIDI file to a 16-bit stereo WAV file."""
    wav = Path(wav_path)
    wav.parent.mkdir(parents=True, exist_ok=True)
    command = [
        fluidsynth or find_fluidsynth(),
        "-ni",  # no MIDI input, no interactive shell
        "-q",
        "-g", str(gain),
        "-r", str(sample_rate),
        "-F", str(wav),  # render to a file as fast as possible
        str(soundfont),
        str(midi_path),
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0 or not wav.is_file():
        raise RenderError(
            f"FluidSynth failed on {midi_path} (exit code {result.returncode}):\n"
            f"{result.stderr.strip() or result.stdout.strip()}"
        )


def wav_duration_seconds(path: str | Path) -> float:
    with wave.open(str(path), "rb") as handle:
        return handle.getnframes() / handle.getframerate()


def select_midis(mid_dir: str | Path, ids: list[str] | None) -> list[Path]:
    """All MIDI files in a folder, or only those of the given progression ids.

    '--ids p01' selects both p01.mid and p01_drums.mid.
    """
    files = sorted(Path(mid_dir).glob("*.mid"))
    if not ids:
        return files
    wanted = set(ids)
    selected = [f for f in files if f.stem in wanted or f.stem.split("_")[0] in wanted]
    unknown = wanted - {f.stem for f in selected} - {f.stem.split("_")[0] for f in selected}
    if unknown:
        raise RenderError(f"no MIDI files for: {', '.join(sorted(unknown))}")
    return selected
