"""Chord sheets: the notes you write down when you record a clip, turned into a .lab file.

A sheet is a plain text file named after the clip (r01.txt for r01.flac). It
starts with a few "key: value" lines, then lists the chords bar by bar:

    group: guitar          # guitar or guitar_voice
    split: dev             # dev or test, decided before you look at any results
    bpm: 90
    beats_per_bar: 4       # optional, default 4
    lead_in: 2.67          # seconds from the start of the audio to the first bar line
    capo: 0                # optional; with a capo, write the shapes you play

    | G | D | Em | C |
    | G | D | Em C |

Several chords in one bar share it equally, so their number has to divide
beats_per_bar. Version 1 labels only major and minor triads: "G7" and "Cmaj7"
are written down as G major and C major, and anything that is not a triad
(sus, dim, aug, slash chords) is an error. "N" means nothing is played.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

from . import theory
from .labio import Segment

GROUPS = ("guitar", "guitar_voice")
SPLITS = ("dev", "test")

_ID_PATTERN = re.compile(r"^[a-z][a-z0-9]*$")
_KEY_VALUE = re.compile(r"^(?P<key>[a-z_]+)\s*:\s*(?P<value>.*)$")
_CHORD = re.compile(r"^(?P<root>[A-G][#b]?)(?P<suffix>.*)$")
_COMMENT = re.compile(r"(^|\s)#.*$")  # a "#" that starts a word; the one in F#m does not

_MAJOR_SUFFIXES = {"", "maj", "M", "6", "7", "9", "11", "13", "maj7", "M7", "maj9", "add9", "69"}
_MINOR_SUFFIXES = {"m", "min", "-", "m6", "m7", "m9", "m11", "m13", "min7", "min9", "madd9", "mmaj7"}

_OPTIONAL_KEYS = {"title", "beats_per_bar", "capo"}
_REQUIRED_KEYS = {"group", "split", "bpm", "lead_in"}


class SheetError(ValueError):
    """A chord sheet that cannot be used."""


@dataclass(frozen=True)
class Sheet:
    id: str
    title: str
    group: str
    split: str
    bpm: float
    beats_per_bar: int
    lead_in: float
    capo: int
    bars: tuple[tuple[str, ...], ...]  # sounding labels, one tuple per bar

    @property
    def seconds_per_bar(self) -> float:
        return self.beats_per_bar * 60.0 / self.bpm

    @property
    def duration_seconds(self) -> float:
        return self.lead_in + len(self.bars) * self.seconds_per_bar

    @property
    def chord_count(self) -> int:
        return sum(len(bar) for bar in self.bars)


def parse_chord(token: str, capo: int = 0) -> str:
    """Label of the chord that sounds when you play the shape `token` with a capo on fret `capo`."""
    if token == theory.NO_CHORD:
        return token
    if "/" in token:
        raise SheetError(f"{token!r}: slash chords are outside version 1. Write the plain chord instead.")
    match = _CHORD.match(token)
    if match is None:
        raise SheetError(f"{token!r} is not a chord. Use names like G, Am, F#m, Bb or N.")
    suffix = match.group("suffix")
    if suffix in _MAJOR_SUFFIXES:
        quality = "maj"
    elif suffix in _MINOR_SUFFIXES:
        quality = "min"
    else:
        raise SheetError(
            f"{token!r}: version 1 labels only major and minor chords (7ths are written as their triad). "
            "Write the nearest major or minor chord."
        )
    try:
        root = theory.parse_note(match.group("root"))
    except ValueError:
        raise SheetError(f"{token!r} is not a chord. Use names like G, Am, F#m, Bb or N.") from None
    return theory.chord_label(root + capo, quality)


def _parse_header_value(key: str, value: str, line_number: int):
    def fail(message: str):
        raise SheetError(f"line {line_number}: {key}: {message}")

    if key == "title":
        return value
    if key in ("group", "split"):
        allowed = GROUPS if key == "group" else SPLITS
        if value not in allowed:
            fail(f"must be one of {', '.join(allowed)}, not {value!r}")
        return value
    if key in ("bpm", "lead_in"):
        try:
            number = float(value)
        except ValueError:
            fail(f"must be a number, not {value!r}")
        if not math.isfinite(number):
            fail("must be a finite number")
        if key == "bpm" and not 30 <= number <= 300:
            fail(f"{number:g} is outside 30 to 300")
        if key == "lead_in" and number < 0:
            fail("cannot be negative")
        return number
    # beats_per_bar and capo are whole numbers
    try:
        number = int(value)
    except ValueError:
        fail(f"must be a whole number, not {value!r}")
    if key == "beats_per_bar" and not 2 <= number <= 12:
        fail(f"{number} is outside 2 to 12")
    if key == "capo" and not 0 <= number <= 11:
        fail(f"{number} is outside 0 to 11")
    return number


def parse_sheet(text: str, sheet_id: str) -> Sheet:
    if not _ID_PATTERN.match(sheet_id):
        raise SheetError(f"sheet name {sheet_id!r} must be lower case letters and digits, starting with a letter (r01, for example)")

    header: dict[str, object] = {}
    bar_lines: list[tuple[int, str]] = []
    for number, raw in enumerate(text.splitlines(), start=1):
        line = _COMMENT.sub("", raw).strip()
        if not line:
            continue
        if line.startswith("|"):
            bar_lines.append((number, line))
            continue
        match = _KEY_VALUE.match(line)
        if match is None:
            raise SheetError(f"line {number}: expected 'key: value' or a bar line starting with '|', got {line!r}")
        key = match.group("key")
        if key not in _REQUIRED_KEYS | _OPTIONAL_KEYS:
            raise SheetError(f"line {number}: unknown setting {key!r}")
        if key in header:
            raise SheetError(f"line {number}: {key} is set twice")
        if bar_lines:
            raise SheetError(f"line {number}: settings must come before the first bar line")
        header[key] = _parse_header_value(key, match.group("value").strip(), number)

    missing = sorted(_REQUIRED_KEYS - header.keys())
    if missing:
        raise SheetError(f"missing setting(s): {', '.join(missing)}")
    beats_per_bar = int(header.get("beats_per_bar", 4))
    capo = int(header.get("capo", 0))

    bars: list[tuple[str, ...]] = []
    for number, line in bar_lines:
        for cell in line.strip("|").split("|"):
            tokens = cell.split()
            if not tokens:
                raise SheetError(f"line {number}: empty bar")
            if beats_per_bar % len(tokens):
                raise SheetError(
                    f"line {number}: {len(tokens)} chords do not divide a bar of {beats_per_bar} beats evenly"
                )
            try:
                bars.append(tuple(parse_chord(token, capo) for token in tokens))
            except SheetError as error:
                raise SheetError(f"line {number}: {error}") from None
    if not bars:
        raise SheetError("no bars: write the chords as '| G | D | Em | C |'")

    return Sheet(
        id=sheet_id,
        title=str(header.get("title", "")),
        group=str(header["group"]),
        split=str(header["split"]),
        bpm=float(header["bpm"]),
        beats_per_bar=beats_per_bar,
        lead_in=float(header["lead_in"]),
        capo=capo,
        bars=tuple(bars),
    )


def load_sheet(path: str | Path) -> Sheet:
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise SheetError(f"cannot read {path}: {error}") from None
    try:
        return parse_sheet(text, path.stem)
    except SheetError as error:
        raise SheetError(f"{path.name}: {error}") from None


def find_sheets(sheets_dir: str | Path) -> list[Path]:
    """Sheet files in a folder, sorted by name. Names that start with an underscore are examples and are skipped."""
    folder = Path(sheets_dir)
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.glob("*.txt") if not p.name.startswith("_"))


def label_segments(sheet: Sheet) -> list[Segment]:
    """Ground-truth segments for a sheet: "N" before the first bar line, then the chords.

    Neighbouring segments with the same label are merged. The labels end where
    the last bar ends; anything the audio holds after that is not scored.
    """
    spans: list[tuple[float, float, str]] = []
    if sheet.lead_in > 0:
        spans.append((0.0, sheet.lead_in, theory.NO_CHORD))
    for index, bar in enumerate(sheet.bars):
        bar_start = sheet.lead_in + index * sheet.seconds_per_bar
        for k, label in enumerate(bar):
            start = bar_start + k * sheet.seconds_per_bar / len(bar)
            end = bar_start + (k + 1) * sheet.seconds_per_bar / len(bar)
            spans.append((start, end, label))

    merged: list[Segment] = []
    for start, end, label in spans:
        if merged and merged[-1].label == label:
            merged[-1] = Segment(merged[-1].start, end, label)
        else:
            merged.append(Segment(start, end, label))
    return merged
