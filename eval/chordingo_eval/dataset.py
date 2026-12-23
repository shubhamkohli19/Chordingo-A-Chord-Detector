"""Synthetic test data: a manifest of chord progressions in, MIDI files and .lab labels out.

Everything here is deterministic. Regenerating gives the same labels and the
same MIDI bytes every time, so the committed files can be checked against the
generator (see tests/test_dataset.py).

Each progression in the manifest becomes two clips that share the same notes:

* ``<id>``         the instrument only
* ``<id>_drums``   the same instrument notes plus a drum track

The labels of the two are identical. Comparing them isolates the effect of drum
removal in the evaluation.
"""

from __future__ import annotations

import json
import random
import re
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

import mido

from . import theory

TICKS_PER_BEAT = 480
BEATS_PER_BAR = 4

STYLES = ("block", "strum", "arpeggio", "sustain")
SPLITS = ("dev", "test")
MODES = ("major", "minor")

INSTRUMENT_CHANNEL = 0
DRUM_CHANNEL = 9

# Silence between the end of a note and the start of the next chord or the next
# strike of the same pitch, so a chord change in the labels is clean in the audio.
NOTE_GAP_TICKS = 12
STRUM_STAGGER_SECONDS = 0.012

# General MIDI default pitch-bend range: +/- 2 semitones = +/- 200 cents.
PITCH_BEND_RANGE_CENTS = 200

KICK, SNARE, CLOSED_HAT = 36, 38, 42

# The bass note sits in this range; the upper voicing in the next one.
BASS_LOW = 40
UPPER_LOW, UPPER_HIGH = 52, 76
START_VOICING = (60, 64, 67)

_ID_PATTERN = re.compile(r"^[a-z0-9]+$")
_ALLOWED_KEYS = {
    "id", "tonic", "mode", "numerals", "bpm", "beats_per_chord", "repeats",
    "program", "style", "detune_cents", "lead_in_bars", "tail_bars", "split",
}


class Note(NamedTuple):
    start: int  # ticks
    end: int  # ticks
    pitch: int
    velocity: int


@dataclass(frozen=True)
class Progression:
    id: str
    tonic: str
    mode: str
    numerals: tuple[str, ...]
    bpm: int
    beats_per_chord: int
    repeats: int
    program: int  # General MIDI program number, 0 to 127
    style: str
    detune_cents: int  # how far the whole instrument is tuned away from A440
    lead_in_bars: int  # bars of "no chord" before the first chord
    tail_bars: int  # bars of "no chord" after the last chord
    split: str  # "dev" or "test"

    @staticmethod
    def from_dict(raw: dict) -> "Progression":
        unknown = set(raw) - _ALLOWED_KEYS
        missing = _ALLOWED_KEYS - set(raw)
        if unknown or missing:
            raise ValueError(
                f"progression {raw.get('id')!r}: unknown keys {sorted(unknown)}, "
                f"missing keys {sorted(missing)}"
            )
        p = Progression(
            id=raw["id"],
            tonic=raw["tonic"],
            mode=raw["mode"],
            numerals=tuple(raw["numerals"]),
            bpm=raw["bpm"],
            beats_per_chord=raw["beats_per_chord"],
            repeats=raw["repeats"],
            program=raw["program"],
            style=raw["style"],
            detune_cents=raw["detune_cents"],
            lead_in_bars=raw["lead_in_bars"],
            tail_bars=raw["tail_bars"],
            split=raw["split"],
        )
        p.validate()
        return p

    def validate(self) -> None:
        def fail(message: str) -> None:
            raise ValueError(f"progression {self.id!r}: {message}")

        if not _ID_PATTERN.match(self.id):
            fail("id must be lower-case letters and digits only")
        theory.parse_note(self.tonic)
        if self.mode not in MODES:
            fail(f"mode must be one of {MODES}")
        if not self.numerals:
            fail("numerals must not be empty")
        for numeral in self.numerals:
            theory.parse_roman(numeral)
        # The label times are computed from the BPM, so the MIDI tempo (in whole
        # microseconds per beat) must be exact or the audio would drift from them.
        if self.bpm <= 0 or 60_000_000 % self.bpm != 0:
            fail("bpm must divide 60,000,000 exactly (for example 75, 80, 96, 100, 120, 125, 150)")
        if self.beats_per_chord not in (2, 4, 8):
            fail("beats_per_chord must be 2, 4 or 8")
        if self.repeats < 1:
            fail("repeats must be at least 1")
        if not 0 <= self.program <= 127:
            fail("program must be 0 to 127")
        if self.style not in STYLES:
            fail(f"style must be one of {STYLES}")
        if abs(self.detune_cents) > PITCH_BEND_RANGE_CENTS // 2:
            fail("detune_cents must be between -100 and 100")
        if self.lead_in_bars < 0 or self.tail_bars < 0:
            fail("lead_in_bars and tail_bars must not be negative")
        if self.split not in SPLITS:
            fail(f"split must be one of {SPLITS}")

    @property
    def tonic_pitch_class(self) -> int:
        return theory.parse_note(self.tonic)

    @property
    def key_label(self) -> str:
        return theory.key_label(self.tonic_pitch_class, self.mode)

    @property
    def cycle(self) -> list[tuple[int, str]]:
        """One pass through the progression as (root pitch class, quality) pairs."""
        chords = []
        for numeral in self.numerals:
            semitones, quality = theory.parse_roman(numeral)
            chords.append(((self.tonic_pitch_class + semitones) % 12, quality))
        return chords

    @property
    def total_beats(self) -> int:
        silent = (self.lead_in_bars + self.tail_bars) * BEATS_PER_BAR
        return silent + len(self.numerals) * self.beats_per_chord * self.repeats

    @property
    def duration_seconds(self) -> float:
        return self.total_beats * 60.0 / self.bpm


@dataclass(frozen=True)
class Clip:
    progression: Progression
    drums: bool

    @property
    def clip_id(self) -> str:
        return self.progression.id + ("_drums" if self.drums else "")


def load_manifest(path: str | Path) -> list[Progression]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if raw.get("version") != 1:
        raise ValueError("unsupported manifest version")
    progressions = [Progression.from_dict(item) for item in raw["progressions"]]
    ids = [p.id for p in progressions]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate progression ids in the manifest")
    return progressions


def clips(progressions: list[Progression]) -> list[Clip]:
    """Every clip of the dataset: each progression without and with drums."""
    return [Clip(p, drums) for p in progressions for drums in (False, True)]


# --- Labels -----------------------------------------------------------------


def label_segments(p: Progression) -> list[tuple[float, float, str]]:
    """Ground-truth (start seconds, end seconds, label) segments for a progression.

    Neighbouring segments with the same label are merged, as in a hand-made
    annotation.
    """
    spans: list[tuple[int, int, str]] = []
    beat = 0
    lead = p.lead_in_bars * BEATS_PER_BAR
    if lead:
        spans.append((0, lead, theory.NO_CHORD))
        beat = lead
    for _ in range(p.repeats):
        for root, quality in p.cycle:
            spans.append((beat, beat + p.beats_per_chord, theory.chord_label(root, quality)))
            beat += p.beats_per_chord
    tail = p.tail_bars * BEATS_PER_BAR
    if tail:
        spans.append((beat, beat + tail, theory.NO_CHORD))

    merged: list[tuple[int, int, str]] = []
    for start, end, label in spans:
        if merged and merged[-1][2] == label:
            merged[-1] = (merged[-1][0], end, label)
        else:
            merged.append((start, end, label))

    seconds_per_beat = 60.0 / p.bpm
    return [(s * seconds_per_beat, e * seconds_per_beat, label) for s, e, label in merged]


def format_lab(segments: list[tuple[float, float, str]]) -> str:
    """Text of a .lab file: one 'start<TAB>end<TAB>label' line per segment."""
    return "".join(f"{s:.6f}\t{e:.6f}\t{label}\n" for s, e, label in segments)


# --- MIDI -------------------------------------------------------------------


def _seed(p: Progression) -> int:
    # crc32 is stable across runs and platforms; Python's built-in hash() is not.
    return zlib.crc32(p.id.encode("ascii"))


def _velocity(base: int, rng: random.Random) -> int:
    return max(1, min(127, base + rng.randint(-6, 6)))


def _bass_pitch(root: int) -> int:
    return BASS_LOW + ((root - BASS_LOW) % 12)


def _voicing(pitch_classes: tuple[int, int, int], previous: tuple[int, ...]) -> tuple[int, ...]:
    """Pick the closed voicing of a triad closest to the previous one (smooth voice leading)."""
    best: tuple[int, tuple[int, ...]] | None = None
    candidates = [
        [pitch for pitch in range(UPPER_LOW, UPPER_HIGH + 1) if pitch % 12 == pc]
        for pc in pitch_classes
    ]
    for a in candidates[0]:
        for b in candidates[1]:
            for c in candidates[2]:
                notes = tuple(sorted((a, b, c)))
                if notes[-1] - notes[0] > 16:
                    continue
                cost = sum(abs(x - y) for x, y in zip(notes, previous))
                if best is None or (cost, notes) < best:
                    best = (cost, notes)
    assert best is not None
    return best[1]


def _chord_notes(
    style: str,
    bass: int,
    upper: tuple[int, ...],
    t0: int,
    t1: int,
    stagger: int,
    rng: random.Random,
) -> list[Note]:
    """Notes for one chord that lasts from tick t0 to tick t1."""
    limit = t1 - NOTE_GAP_TICKS
    tones = [bass, *upper]
    beats = (t1 - t0) // TICKS_PER_BEAT
    notes: list[Note] = []

    if style == "sustain":
        for pitch in tones:
            notes.append(Note(t0, limit, pitch, _velocity(64, rng)))
    elif style == "block":
        for beat in range(beats):
            start = t0 + beat * TICKS_PER_BEAT
            end = min(start + 430, limit)
            for pitch in tones if beat % 2 == 0 else upper:
                notes.append(Note(start, end, pitch, _velocity(76, rng)))
    elif style == "strum":
        for beat in range(beats):
            start = t0 + beat * TICKS_PER_BEAT
            has_upstroke = beat % 2 == 1
            down_length = 220 if has_upstroke else 400
            for k, pitch in enumerate(tones):  # low string to high string
                note_start = start + k * stagger
                notes.append(
                    Note(note_start, min(start + down_length, limit), pitch, _velocity(82, rng))
                )
            if has_upstroke:
                up_start = start + TICKS_PER_BEAT // 2
                for k, pitch in enumerate(reversed(upper)):  # high string to low string
                    note_start = up_start + k * stagger
                    notes.append(
                        Note(note_start, min(up_start + 190, limit), pitch, _velocity(66, rng))
                    )
    elif style == "arpeggio":
        order = (0, 1, 2, 3, 2, 1, 3, 2)
        for i in range(beats * 2):  # eighth notes
            start = t0 + i * (TICKS_PER_BEAT // 2)
            notes.append(
                Note(start, min(start + 720, limit), tones[order[i % len(order)]], _velocity(74, rng))
            )
    else:  # pragma: no cover - validate() rejects unknown styles
        raise ValueError(style)
    return notes


def _trim_same_pitch_overlaps(notes: list[Note]) -> list[Note]:
    """Shorten notes so a pitch is never struck again while it is still sounding.

    Some synthesizers cut every voice of a pitch when any note-off for it arrives,
    which would silence the second strike early.
    """
    by_pitch: dict[int, list[int]] = {}
    for index, note in enumerate(notes):
        by_pitch.setdefault(note.pitch, []).append(index)
    result = list(notes)
    for indices in by_pitch.values():
        indices.sort(key=lambda i: result[i].start)
        for current, following in zip(indices, indices[1:]):
            a, b = result[current], result[following]
            latest_end = b.start - NOTE_GAP_TICKS
            if a.end > latest_end:
                if latest_end <= a.start:
                    raise ValueError(f"notes too close together at pitch {a.pitch}, tick {b.start}")
                result[current] = a._replace(end=latest_end)
    return sorted(result, key=lambda n: (n.start, n.pitch))


def _instrument_notes(p: Progression) -> list[Note]:
    ticks_per_second = TICKS_PER_BEAT * p.bpm / 60.0
    stagger = max(1, round(STRUM_STAGGER_SECONDS * ticks_per_second))
    rng = random.Random(_seed(p))

    notes: list[Note] = []
    previous: tuple[int, ...] = START_VOICING
    beat = p.lead_in_bars * BEATS_PER_BAR
    for _ in range(p.repeats):
        for root, quality in p.cycle:
            t0 = beat * TICKS_PER_BEAT
            t1 = (beat + p.beats_per_chord) * TICKS_PER_BEAT
            upper = _voicing(theory.triad_pitch_classes(root, quality), previous)
            previous = upper
            notes += _chord_notes(p.style, _bass_pitch(root), upper, t0, t1, stagger, rng)
            beat += p.beats_per_chord
    return _trim_same_pitch_overlaps(notes)


def _drum_notes(p: Progression) -> list[Note]:
    """Kick on beats 1 and 3, snare on 2 and 4, closed hi-hat on every eighth note."""
    rng = random.Random(_seed(p) + 1)
    notes: list[Note] = []
    for beat in range(p.total_beats):
        t = beat * TICKS_PER_BEAT
        if beat % 4 in (0, 2):
            notes.append(Note(t, t + 120, KICK, _velocity(100, rng)))
        else:
            notes.append(Note(t, t + 120, SNARE, _velocity(92, rng)))
        notes.append(Note(t, t + 100, CLOSED_HAT, _velocity(70, rng)))
        notes.append(Note(t + TICKS_PER_BEAT // 2, t + TICKS_PER_BEAT // 2 + 100, CLOSED_HAT, _velocity(50, rng)))
    return notes


class _Track:
    """Collects absolute-time events and turns them into a delta-time MIDI track."""

    def __init__(self) -> None:
        self._events: list[tuple[int, int, int, mido.Message | mido.MetaMessage]] = []

    def add(self, tick: int, priority: int, message: mido.Message | mido.MetaMessage) -> None:
        # priority: 0 setup, 1 note off, 2 note on, so a note that ends exactly
        # where another begins is switched off first.
        self._events.append((tick, priority, len(self._events), message))

    def add_notes(self, notes: list[Note], channel: int) -> None:
        for note in notes:
            self.add(note.start, 2, mido.Message("note_on", channel=channel, note=note.pitch, velocity=note.velocity))
            self.add(note.end, 1, mido.Message("note_off", channel=channel, note=note.pitch, velocity=0))

    def build(self, end_tick: int) -> mido.MidiTrack:
        track = mido.MidiTrack()
        now = 0
        for tick, _priority, _order, message in sorted(self._events, key=lambda e: e[:3]):
            track.append(message.copy(time=tick - now))
            now = tick
        track.append(mido.MetaMessage("end_of_track", time=max(0, end_tick - now)))
        return track


def build_midi(p: Progression, drums: bool) -> mido.MidiFile:
    """The MIDI file for a progression, with or without the drum track."""
    end_tick = p.total_beats * TICKS_PER_BEAT

    tempo = _Track()
    tempo.add(0, 0, mido.MetaMessage("track_name", name=f"chordingo {p.id}"))
    tempo.add(0, 0, mido.MetaMessage("time_signature", numerator=4, denominator=4))
    tempo.add(0, 0, mido.MetaMessage("set_tempo", tempo=60_000_000 // p.bpm))

    instrument = _Track()
    instrument.add(0, 0, mido.MetaMessage("track_name", name="instrument"))
    instrument.add(0, 0, mido.Message("program_change", channel=INSTRUMENT_CHANNEL, program=p.program))
    if p.detune_cents:
        # Set the pitch-bend range explicitly (RPN 0 = 2 semitones), then bend the
        # whole instrument by a constant amount. The drum channel is left alone.
        for control, value in ((101, 0), (100, 0), (6, 2), (38, 0), (101, 127), (100, 127)):
            instrument.add(0, 0, mido.Message("control_change", channel=INSTRUMENT_CHANNEL, control=control, value=value))
        bend = round(p.detune_cents / PITCH_BEND_RANGE_CENTS * 8192)
        bend = max(-8192, min(8191, bend))
        instrument.add(0, 0, mido.Message("pitchwheel", channel=INSTRUMENT_CHANNEL, pitch=bend))
    instrument.add_notes(_instrument_notes(p), INSTRUMENT_CHANNEL)

    midi = mido.MidiFile(type=1, ticks_per_beat=TICKS_PER_BEAT)
    midi.tracks.append(tempo.build(end_tick))
    midi.tracks.append(instrument.build(end_tick))
    if drums:
        drum_track = _Track()
        drum_track.add(0, 0, mido.MetaMessage("track_name", name="drums"))
        drum_track.add_notes(_drum_notes(p), DRUM_CHANNEL)
        midi.tracks.append(drum_track.build(end_tick))
    return midi


# --- Writing the dataset ----------------------------------------------------


def write_dataset(progressions: list[Progression], out_dir: str | Path) -> list[Clip]:
    """Write mid/<clip>.mid and lab/<clip>.lab for every clip. Returns the clips."""
    out = Path(out_dir)
    (out / "mid").mkdir(parents=True, exist_ok=True)
    (out / "lab").mkdir(parents=True, exist_ok=True)
    written = clips(progressions)
    for clip in written:
        build_midi(clip.progression, clip.drums).save(out / "mid" / f"{clip.clip_id}.mid")
        text = format_lab(label_segments(clip.progression))
        with open(out / "lab" / f"{clip.clip_id}.lab", "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    return written
