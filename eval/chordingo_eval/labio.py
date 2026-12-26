"""Reading and writing .lab files.

A .lab file has one line per chord segment: start seconds, end seconds and a
label, separated by whitespace. Labels are "N" (no chord) or a root plus
":maj" or ":min", for example "F#:min". Blank lines and lines that start with
"#" are ignored.

The reader is strict on purpose. A scorer that quietly repairs a broken file
hides bugs in whatever wrote it, so these things are errors: an unknown label,
a segment that does not end after it starts, segments that overlap, and a gap
between two segments. (Reference tools disagree about how to fill a gap, so
there is no single right answer.) Only the two ends are forgiving: see
metrics.py.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from . import dataset, theory

# Segments that leave a gap of at most this many seconds are treated as touching.
# It only exists so that rounding in a writer's output does not count as a gap.
GAP_TOLERANCE_SECONDS = 1e-6

_LABEL = re.compile(r"^(?P<root>[A-G][#b]?):(?P<quality>maj|min)$")


class LabError(ValueError):
    """A .lab file or label that cannot be used."""


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    label: str

    @property
    def duration(self) -> float:
        return self.end - self.start


def normalize_label(text: str) -> str:
    """Return the sharps-only form of a label, for example 'Bb:min' -> 'A#:min'.

    Raises ValueError for anything outside the version 1 vocabulary, which is
    "N" and major and minor triads.
    """
    if text == theory.NO_CHORD:
        return text
    match = _LABEL.match(text)
    if match is None:
        raise ValueError(
            f"unknown chord label {text!r}; version 1 understands only 'N' and labels like 'C:maj' or 'F#:min'"
        )
    try:
        root = theory.parse_note(match.group("root"))
    except ValueError as error:  # for example "Cb", which parse_note does not accept
        raise ValueError(f"unknown chord label {text!r}: {error}") from None
    return theory.chord_label(root, match.group("quality"))


def parse_lab(text: str, source: str = "<string>") -> list[Segment]:
    """Parse the text of a .lab file into segments sorted by start time."""
    rows: list[tuple[int, Segment]] = []
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split()
        if len(fields) != 3:
            raise LabError(f"{source}:{number}: expected 'start end label', got {len(fields)} field(s)")
        try:
            start, end = float(fields[0]), float(fields[1])
        except ValueError:
            raise LabError(f"{source}:{number}: start and end must be numbers, got {fields[0]!r} and {fields[1]!r}") from None
        if not (math.isfinite(start) and math.isfinite(end)):
            raise LabError(f"{source}:{number}: start and end must be finite numbers")
        if start < 0:
            raise LabError(f"{source}:{number}: negative start time {start}")
        if end <= start:
            raise LabError(f"{source}:{number}: segment must end after it starts ({start} to {end})")
        try:
            label = normalize_label(fields[2])
        except ValueError as error:
            raise LabError(f"{source}:{number}: {error}") from None
        rows.append((number, Segment(start, end, label)))

    if not rows:
        raise LabError(f"{source}: no segments")

    rows.sort(key=lambda item: (item[1].start, item[1].end))
    for (first_line, first), (second_line, second) in zip(rows, rows[1:]):
        if second.start < first.end:
            raise LabError(
                f"{source}: segments overlap: line {first_line} ends at {first.end:g} "
                f"but line {second_line} starts at {second.start:g}"
            )
        if second.start - first.end > GAP_TOLERANCE_SECONDS:
            raise LabError(
                f"{source}: gap between line {first_line} (ends {first.end:g}) and line {second_line} "
                f"(starts {second.start:g}); add an 'N' segment if nothing is playing"
            )
    return [segment for _, segment in rows]


def read_lab(path: str | Path) -> list[Segment]:
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise LabError(f"cannot read {path}: {error}") from None
    return parse_lab(text, source=str(path))


def format_lab(segments: Iterable[Segment]) -> str:
    """Text of a .lab file, in the same format as the synthetic dataset's labels."""
    return dataset.format_lab([(s.start, s.end, s.label) for s in segments])


def write_lab(path: str | Path, segments: Iterable[Segment]) -> None:
    Path(path).write_text(format_lab(segments), encoding="utf-8", newline="\n")
