import numpy as np
import pytest
import soundfile

from chordingo_eval import audio_check, sheets, theory
from chordingo_eval.audio_check import AudioError
from chordingo_eval.labio import Segment

RATE = audio_check.SAMPLE_RATE


def chord_audio(labels, lead_in=1.0, seconds_per_chord=2.0, rate=RATE):
    """A strummed, decaying chord for each label after `lead_in` seconds of near silence."""
    rng = np.random.default_rng(0)
    total = int((lead_in + seconds_per_chord * len(labels)) * rate)
    audio = 1e-4 * rng.standard_normal(total)
    for index, label in enumerate(labels):
        root, quality = int(theory.parse_note(label.split(":")[0])), label.split(":")[1]
        start = int((lead_in + index * seconds_per_chord) * rate)
        t = np.arange(int(seconds_per_chord * rate)) / rate
        for k, pitch_class in enumerate(theory.triad_pitch_classes(root, quality)):
            midi = 48 + (pitch_class - 48) % 12  # all notes within one octave above C3
            for harmonic in (1, 2, 3):
                frequency = 440.0 * 2 ** ((midi - 69) / 12) * harmonic
                audio[start : start + t.size] += 0.1 / harmonic * np.sin(2 * np.pi * frequency * t) * np.exp(-t / 1.5)
    return audio.astype(np.float32)


PROGRESSION = ["C:maj", "G:maj", "A:min", "F:maj"]


def test_the_first_strum_is_found_close_to_where_it_starts():
    strength, times = audio_check.onset_strength(chord_audio(PROGRESSION), RATE)
    onset = audio_check.first_onset(strength, times)
    assert onset == pytest.approx(1.0, abs=0.06)


def test_silence_has_no_onset():
    strength, times = audio_check.onset_strength(np.zeros(RATE, dtype=np.float32), RATE)
    assert audio_check.first_onset(strength, times) is None


def test_bar_lines_that_match_the_audio_have_small_offsets():
    strength, times = audio_check.onset_strength(chord_audio(PROGRESSION), RATE)
    offsets = audio_check.bar_alignment(strength, times, lead_in=1.0, seconds_per_bar=2.0, bars=4)
    assert all(offset is not None and abs(offset) < 60 for offset in offsets)


def test_bar_lines_in_the_wrong_place_find_nothing():
    strength, times = audio_check.onset_strength(chord_audio(PROGRESSION), RATE)
    offsets = audio_check.bar_alignment(strength, times, lead_in=1.9, seconds_per_bar=2.0, bars=4)
    assert offsets == [None] * 4


def segments_for(labels, lead_in=1.0, seconds_per_chord=2.0):
    return [
        Segment(lead_in + i * seconds_per_chord, lead_in + (i + 1) * seconds_per_chord, label)
        for i, label in enumerate(labels)
    ]


def test_correct_labels_all_fit_the_audio():
    fits = audio_check.check_chords(chord_audio(PROGRESSION), RATE, segments_for(PROGRESSION))
    assert len(fits) == 4
    assert all(fit.agrees for fit in fits)


def test_a_wrong_label_is_flagged_and_the_right_chord_is_suggested():
    wrong = ["C:maj", "G:maj", "A:maj", "F:maj"]  # A major written down, A minor played
    fits = audio_check.check_chords(chord_audio(PROGRESSION), RATE, segments_for(wrong))
    disagree = [fit for fit in fits if not fit.agrees]
    assert len(disagree) == 1
    assert disagree[0].label == "A:maj"
    assert disagree[0].best_label == "A:min"
    assert disagree[0].rank > 1


def test_no_chord_short_and_out_of_range_segments_are_skipped():
    audio = chord_audio(["C:maj"])  # 3 seconds long
    segments = [
        Segment(0.0, 1.0, "N"),
        Segment(1.0, 1.4, "C:maj"),  # too short
        Segment(1.4, 2.9, "C:maj"),
        Segment(5.0, 7.0, "G:maj"),  # after the end of the audio
    ]
    fits = audio_check.check_chords(audio, RATE, segments)
    assert [(fit.start, fit.label) for fit in fits] == [(1.4, "C:maj")]


def test_rank_triads_prefers_the_chord_that_is_there():
    chroma = np.zeros(12)
    chroma[[0, 4, 7]] = 1.0  # C, E, G
    ranked = audio_check.rank_triads(chroma)
    assert ranked[0][0] == "C:maj"
    assert ranked[0][1] == pytest.approx(1.0)
    assert len(ranked) == 24
    assert audio_check.rank_triads(np.zeros(12))[0][1] == 0.0


def test_stats_notice_clipping_and_level():
    stats = audio_check.audio_stats(np.ones(RATE, dtype=np.float32), RATE)
    assert stats.clipped_fraction == 1.0
    assert stats.peak_dbfs == pytest.approx(0.0, abs=1e-6)
    quiet = audio_check.audio_stats(0.01 * np.sin(np.arange(RATE) * 0.1).astype(np.float32), RATE)
    assert quiet.clipped_fraction == 0.0
    assert quiet.peak_dbfs == pytest.approx(-40.0, abs=0.1)


def test_empty_audio_is_an_error():
    with pytest.raises(AudioError):
        audio_check.audio_stats(np.zeros(0, dtype=np.float32), RATE)


def test_loading_mixes_to_mono_and_resamples(tmp_path):
    tone = 0.3 * np.sin(2 * np.pi * 440 * np.arange(2 * 44100) / 44100)
    path = tmp_path / "stereo.wav"
    soundfile.write(path, np.column_stack([tone, -tone]), 44100)  # opposite channels cancel in the mix-down
    mono, rate = audio_check.load_audio_mono(path)
    assert rate == RATE
    assert mono.size == pytest.approx(2 * RATE, abs=2)
    assert np.abs(mono).max() < 1e-4

    soundfile.write(path, np.column_stack([tone, tone]), 44100)
    mono, _ = audio_check.load_audio_mono(path)
    assert np.abs(mono).max() == pytest.approx(0.3, abs=0.02)


def test_flac_files_can_be_read(tmp_path):
    path = tmp_path / "clip.flac"
    soundfile.write(path, chord_audio(["C:maj"]), RATE)
    samples, rate = audio_check.load_audio_mono(path)
    assert rate == RATE and samples.size == 3 * RATE


def test_an_unreadable_file_gives_a_clear_error(tmp_path):
    path = tmp_path / "clip.m4a"
    path.write_bytes(b"this is not audio")
    with pytest.raises(AudioError, match="Convert it to FLAC or WAV"):
        audio_check.load_audio_mono(path)


def test_check_a_whole_recording_the_way_the_command_does(tmp_path, capsys):
    """A recording and a sheet that agree produce a clean report."""
    data = tmp_path / "recordings"
    (data / "sheets").mkdir(parents=True)
    (data / "audio").mkdir()
    (data / "sheets" / "r01.txt").write_text(
        "group: guitar\nsplit: dev\nbpm: 120\nlead_in: 1.0\n| C | G | Am | F |\n", encoding="utf-8"
    )
    soundfile.write(data / "audio" / "r01.flac", chord_audio(PROGRESSION), RATE)

    import importlib.util
    import pathlib

    script = pathlib.Path(__file__).resolve().parents[1] / "check_recording.py"
    spec = importlib.util.spec_from_file_location("check_recording", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.main(["r01", "--dir", str(data)]) == 0
    report = capsys.readouterr().out
    assert "fits the audio best in 4 of 4 segments" in report
    assert "Nothing to fix." in report

    # The same recording with one wrong chord on the sheet is reported.
    (data / "sheets" / "r01.txt").write_text(
        "group: guitar\nsplit: dev\nbpm: 120\nlead_in: 1.0\n| C | G | A | F |\n", encoding="utf-8"
    )
    assert module.main(["r01", "--dir", str(data)]) == 0
    report = capsys.readouterr().out
    assert "REVIEW" in report and "sheet says A:maj, the audio fits A:min best" in report


def test_the_command_explains_a_missing_recording(tmp_path, capsys):
    data = tmp_path / "recordings"
    (data / "sheets").mkdir(parents=True)
    (data / "sheets" / "r01.txt").write_text("group: guitar\nsplit: dev\nbpm: 120\nlead_in: 1.0\n| C |\n", encoding="utf-8")

    import importlib.util
    import pathlib

    script = pathlib.Path(__file__).resolve().parents[1] / "check_recording.py"
    spec = importlib.util.spec_from_file_location("check_recording_missing", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.main(["r01", "--dir", str(data)]) == 2
    assert "no audio for r01" in capsys.readouterr().err
