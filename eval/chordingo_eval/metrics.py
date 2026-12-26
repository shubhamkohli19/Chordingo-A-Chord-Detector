"""Weighted chord symbol recall (WCSR).

    WCSR = (seconds where the estimate has the same label as the reference)
           / (seconds in the reference)

The vocabulary is major and minor triads plus "N" (no chord), and "N" counts
as a label like any other. The rules for time match mir_eval, the reference
implementation, so the two can be compared directly:

* Only the time span of the reference counts. Estimate segments outside it
  are ignored.
* Where the estimate does not cover the start or the end of the reference,
  it is treated as "N" there. (A system that stays silent for the first
  second is wrong exactly when the reference has a chord in that second.)

Gaps and overlaps inside a file are rejected when the file is read, so they
never reach this module.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from . import theory
from .labio import Segment


@dataclass(frozen=True)
class Score:
    matched_seconds: float
    total_seconds: float

    @property
    def wcsr(self) -> float:
        return self.matched_seconds / self.total_seconds

    def __add__(self, other: "Score") -> "Score":
        return Score(self.matched_seconds + other.matched_seconds, self.total_seconds + other.total_seconds)


ZERO = Score(0.0, 0.0)


def _cover(segments: Sequence[Segment], low: float, high: float) -> list[Segment]:
    """Segments clipped to [low, high], with "N" filling whatever they do not cover."""
    covered: list[Segment] = []
    cursor = low
    for segment in segments:
        if segment.end <= low:
            continue
        if segment.start >= high:
            break
        start = max(segment.start, low)
        end = min(segment.end, high)
        if start > cursor:
            covered.append(Segment(cursor, start, theory.NO_CHORD))
        covered.append(Segment(start, end, segment.label))
        cursor = end
    if cursor < high:
        covered.append(Segment(cursor, high, theory.NO_CHORD))
    return covered


def score(reference: Sequence[Segment], estimate: Sequence[Segment]) -> Score:
    """Matched and total seconds for one clip. Both lists must be sorted, as labio.parse_lab returns them."""
    if not reference:
        raise ValueError("the reference has no segments")
    low, high = reference[0].start, reference[-1].end
    ref = _cover(reference, low, high)
    est = _cover(estimate, low, high)

    matched = 0.0
    i = j = 0
    while i < len(ref) and j < len(est):
        overlap = min(ref[i].end, est[j].end) - max(ref[i].start, est[j].start)
        if overlap > 0 and ref[i].label == est[j].label:
            matched += overlap
        if ref[i].end < est[j].end:
            i += 1
        elif est[j].end < ref[i].end:
            j += 1
        else:
            i += 1
            j += 1
    return Score(matched, high - low)


def wcsr(reference: Sequence[Segment], estimate: Sequence[Segment]) -> float:
    return score(reference, estimate).wcsr
