"""Small music-theory helpers shared by the dataset generator and, later, the evaluation scripts."""

from __future__ import annotations

import re

# Chord labels use sharps only, matching the C++ engine (Chord::to_string).
SHARP_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

NO_CHORD = "N"

# A label is either "N" or a root plus ":maj" or ":min", for example "F#:min".
LABEL_PATTERN = re.compile(r"^(N|[A-G]#?:(maj|min))\Z")  # \Z: a trailing newline is not allowed

_NATURALS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

# Scale degree -> semitones above the tonic, measured against the major scale.
# Flats and sharps in front of a numeral move it down or up one semitone, so
# "bVII" in A minor is G and "bVI" is F.
_DEGREES = {"i": 0, "ii": 2, "iii": 4, "iv": 5, "v": 7, "vi": 9, "vii": 11}

_ROMAN = re.compile(r"^(?P<accidental>[b#]?)(?P<numeral>[ivIV]+)$")
_ACCIDENTAL_OFFSET = {"": 0, "b": -1, "#": 1}

QUALITIES = ("maj", "min")


def parse_note(name: str) -> int:
    """Pitch class (C = 0) of a note name such as 'C', 'F#' or 'Bb'."""
    if not name or name[0] not in _NATURALS:
        raise ValueError(f"not a note name: {name!r}")
    pitch_class = _NATURALS[name[0]]
    accidental = name[1:]
    if accidental == "#":
        pitch_class += 1
    elif accidental == "b":
        pitch_class -= 1
    elif accidental:
        raise ValueError(f"not a note name: {name!r}")
    return pitch_class % 12


def parse_roman(numeral: str) -> tuple[int, str]:
    """Split a Roman numeral into (semitones above the tonic, 'maj' or 'min').

    Upper case means major and lower case means minor: 'IV' is a major chord on
    the fourth degree, 'vi' a minor chord on the sixth, 'bVII' a major chord a
    whole tone below the tonic. Only triads are supported.
    """
    match = _ROMAN.match(numeral)
    if match is None:
        raise ValueError(f"not a Roman numeral: {numeral!r}")
    letters = match.group("numeral")
    if not (letters.isupper() or letters.islower()):
        raise ValueError(f"mixed-case Roman numeral: {numeral!r}")
    degree = _DEGREES.get(letters.lower())
    if degree is None:
        raise ValueError(f"not a Roman numeral: {numeral!r}")
    offset = _ACCIDENTAL_OFFSET[match.group("accidental")]
    quality = "maj" if letters.isupper() else "min"
    return (degree + offset) % 12, quality


def chord_label(root_pitch_class: int, quality: str) -> str:
    """Label such as 'C#:maj' for a root pitch class and a quality ('maj' or 'min')."""
    if quality not in QUALITIES:
        raise ValueError(f"unknown quality: {quality!r}")
    return f"{SHARP_NAMES[root_pitch_class % 12]}:{quality}"


def triad_pitch_classes(root_pitch_class: int, quality: str) -> tuple[int, int, int]:
    """Root, third and fifth of a major or minor triad, as pitch classes."""
    if quality not in QUALITIES:
        raise ValueError(f"unknown quality: {quality!r}")
    third = 4 if quality == "maj" else 3
    return (
        root_pitch_class % 12,
        (root_pitch_class + third) % 12,
        (root_pitch_class + 7) % 12,
    )


def key_label(tonic_pitch_class: int, mode: str) -> str:
    """Label of a key, in the same style as a chord: 'C:maj' or 'A:min'."""
    if mode not in ("major", "minor"):
        raise ValueError(f"unknown mode: {mode!r}")
    return chord_label(tonic_pitch_class, "maj" if mode == "major" else "min")
