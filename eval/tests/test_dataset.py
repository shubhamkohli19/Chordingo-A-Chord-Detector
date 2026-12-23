"""Checks on the manifest, the labels and the MIDI files of the synthetic dataset."""

from pathlib import Path

import mido
import pytest

from chordingo_eval import dataset, theory

REPO_ROOT = Path(__file__).resolve().parents[2]
SYNTHETIC_DIR = REPO_ROOT / "data" / "synthetic"
MANIFEST = SYNTHETIC_DIR / "manifest.json"


@pytest.fixture(scope="module")
def progressions():
    return dataset.load_manifest(MANIFEST)


def parse_lab(text):
    segments = []
    for line in text.splitlines():
        start, end, label = line.split("\t")
        segments.append((float(start), float(end), label))
    return segments


# --- The manifest -----------------------------------------------------------


def test_manifest_has_the_planned_size_and_variety(progressions):
    assert len(progressions) == 15
    keys = {p.key_label for p in progressions}
    assert len(keys) >= 6
    assert {p.mode for p in progressions} == {"major", "minor"}
    assert any(p.detune_cents != 0 for p in progressions)
    assert {p.style for p in progressions} == set(dataset.STYLES)


def test_dev_and_test_splits_both_cover_major_and_minor(progressions):
    for split in dataset.SPLITS:
        modes = {p.mode for p in progressions if p.split == split}
        assert modes == {"major", "minor"}, split
    assert sum(p.split == "test" for p in progressions) >= 4


def test_clips_pair_every_progression_with_a_drums_variant(progressions):
    ids = [clip.clip_id for clip in dataset.clips(progressions)]
    assert len(ids) == 2 * len(progressions)
    assert len(set(ids)) == len(ids)
    for p in progressions:
        assert p.id in ids and f"{p.id}_drums" in ids


def test_clip_lengths_are_reasonable(progressions):
    for p in progressions:
        assert 25 <= p.duration_seconds <= 60, p.id


def test_manifest_rejects_a_bpm_that_would_make_the_tempo_inexact():
    raw = {
        "id": "x1", "tonic": "C", "mode": "major", "numerals": ["I"], "bpm": 90,
        "beats_per_chord": 4, "repeats": 1, "program": 0, "style": "block",
        "detune_cents": 0, "lead_in_bars": 0, "tail_bars": 0, "split": "dev",
    }
    with pytest.raises(ValueError, match="bpm"):
        dataset.Progression.from_dict(raw)
    raw["bpm"] = 100
    dataset.Progression.from_dict(raw)  # a valid one passes
    with pytest.raises(ValueError):
        dataset.Progression.from_dict({**raw, "surprise": 1})  # unknown key (likely a typo)


# --- Labels -----------------------------------------------------------------


def test_labels_cover_the_whole_clip_without_gaps(progressions):
    for p in progressions:
        segments = dataset.label_segments(p)
        assert segments[0][0] == 0.0
        assert segments[-1][1] == pytest.approx(p.duration_seconds)
        for (_, end, _), (start, _, _) in zip(segments, segments[1:]):
            assert start == end, p.id
        for start, end, label in segments:
            assert end > start
            assert theory.LABEL_PATTERN.match(label), label


def test_neighbouring_segments_never_share_a_label(progressions):
    for p in progressions:
        labels = [label for _, _, label in dataset.label_segments(p)]
        assert all(a != b for a, b in zip(labels, labels[1:])), p.id


def test_known_label_sequence():
    raw = {
        "id": "x2", "tonic": "A", "mode": "minor", "numerals": ["i", "bVII", "bVI"], "bpm": 120,
        "beats_per_chord": 4, "repeats": 2, "program": 0, "style": "block",
        "detune_cents": 0, "lead_in_bars": 1, "tail_bars": 1, "split": "dev",
    }
    segments = dataset.label_segments(dataset.Progression.from_dict(raw))
    assert [label for _, _, label in segments] == [
        "N", "A:min", "G:maj", "F:maj", "A:min", "G:maj", "F:maj", "N",
    ]
    assert segments[0] == (0.0, 2.0, "N")
    assert segments[1] == (2.0, 4.0, "A:min")  # 4 beats at 120 bpm = 2 s


def test_the_committed_labels_match_the_generator(progressions, tmp_path):
    """If this fails, rerun eval/make_dataset.py and commit the changed files."""
    for clip in dataset.clips(progressions):
        committed = SYNTHETIC_DIR / "lab" / f"{clip.clip_id}.lab"
        assert committed.is_file(), f"missing {committed}"
        expected = dataset.format_lab(dataset.label_segments(clip.progression))
        assert committed.read_text(encoding="utf-8") == expected, clip.clip_id
        assert (SYNTHETIC_DIR / "mid" / f"{clip.clip_id}.mid").is_file()


def test_the_generator_is_deterministic(progressions, tmp_path):
    dataset.write_dataset(progressions[:3], tmp_path / "a")
    dataset.write_dataset(progressions[:3], tmp_path / "b")
    for path in sorted((tmp_path / "a").rglob("*.*")):
        other = tmp_path / "b" / path.relative_to(tmp_path / "a")
        assert path.read_bytes() == other.read_bytes(), path.name


# --- MIDI -------------------------------------------------------------------


def midi_events(midi):
    """All messages with absolute tick times, as (tick, track index, message)."""
    events = []
    for index, track in enumerate(midi.tracks):
        tick = 0
        for message in track:
            tick += message.time
            events.append((tick, index, message))
    return events


def test_midi_tempo_length_and_tracks(progressions):
    for p in progressions:
        for drums in (False, True):
            midi = dataset.build_midi(p, drums)
            assert midi.ticks_per_beat == dataset.TICKS_PER_BEAT
            tempos = [m.tempo for _, _, m in midi_events(midi) if m.type == "set_tempo"]
            assert tempos == [60_000_000 // p.bpm]
            assert len(midi.tracks) == (3 if drums else 2)
            # With the tempo exact, the file length equals the label length.
            assert midi.length == pytest.approx(p.duration_seconds, abs=1e-6), p.id


def test_the_drums_variant_only_adds_a_drum_track(progressions):
    for p in progressions:
        plain, with_drums = dataset.build_midi(p, False), dataset.build_midi(p, True)
        for a, b in zip(plain.tracks, with_drums.tracks):
            assert list(a) == list(b), p.id
        channels = {m.channel for m in with_drums.tracks[2] if hasattr(m, "channel")}
        assert channels == {dataset.DRUM_CHANNEL}


def test_every_note_is_closed_and_a_pitch_is_never_struck_twice_at_once(progressions):
    for p in progressions:
        midi = dataset.build_midi(p, False)
        sounding = set()
        for _tick, _track, message in sorted(midi_events(midi), key=lambda e: e[0]):
            if message.type == "note_on" and message.velocity > 0:
                assert message.note not in sounding, (p.id, message.note)
                sounding.add(message.note)
            elif message.type in ("note_off", "note_on"):
                sounding.discard(message.note)
        assert not sounding, p.id


def test_the_notes_of_each_chord_stay_inside_their_label_segment(progressions):
    """Chord changes in the audio fall exactly where the labels say."""
    for p in progressions:
        midi = dataset.build_midi(p, False)
        ticks_per_second = dataset.TICKS_PER_BEAT * p.bpm / 60.0
        segments = [s for s in dataset.label_segments(p)]
        starts, ends = {}, {}
        for tick, _track, message in midi_events(midi):
            if message.type == "note_on" and message.velocity > 0:
                starts.setdefault(message.note, []).append(tick / ticks_per_second)
            elif message.type == "note_off":
                ends.setdefault(message.note, []).append(tick / ticks_per_second)
        for pitch, note_starts in starts.items():
            for start, end in zip(sorted(note_starts), sorted(ends[pitch])):
                inside = [s for s in segments if s[0] - 1e-6 <= start < s[1] and end <= s[1] + 1e-6]
                assert inside, (p.id, pitch, start, end)
                assert inside[0][2] != theory.NO_CHORD, (p.id, pitch, start)


def test_detune_is_a_pitch_bend_on_the_instrument_channel_only(progressions):
    for p in progressions:
        midi = dataset.build_midi(p, True)
        bends = [(m.channel, m.pitch) for _, _, m in midi_events(midi) if m.type == "pitchwheel"]
        if p.detune_cents == 0:
            assert bends == []
        else:
            expected = round(p.detune_cents / dataset.PITCH_BEND_RANGE_CENTS * 8192)
            assert bends == [(dataset.INSTRUMENT_CHANNEL, expected)]
            # The pitch-bend range is set to 2 semitones (RPN 0) before the bend.
            controls = [(m.control, m.value) for _, _, m in midi_events(midi) if m.type == "control_change"]
            assert (6, 2) in controls
