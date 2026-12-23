"""Render smoke test. Skipped when FluidSynth or a SoundFont is not installed."""

import shutil

import pytest

from chordingo_eval import dataset, render
from test_dataset import MANIFEST

try:
    SOUNDFONT = render.find_soundfont()
except render.RenderError:
    SOUNDFONT = None

pytestmark = pytest.mark.skipif(
    shutil.which("fluidsynth") is None or SOUNDFONT is None,
    reason="FluidSynth and a General MIDI SoundFont are needed (sudo apt-get install fluidsynth fluid-soundfont-gm)",
)


@pytest.mark.parametrize("progression_id", ["p02", "p09"])
def test_rendered_audio_matches_the_label_length(tmp_path, progression_id):
    progression = next(p for p in dataset.load_manifest(MANIFEST) if p.id == progression_id)
    dataset.write_dataset([progression], tmp_path)

    for clip_id in (progression_id, f"{progression_id}_drums"):
        wav = tmp_path / "wav" / f"{clip_id}.wav"
        render.render_midi(tmp_path / "mid" / f"{clip_id}.mid", wav, SOUNDFONT)
        duration = render.wav_duration_seconds(wav)
        # FluidSynth keeps rendering until the last voices have died away, so the
        # audio runs past the labels (2 to 13 s here) with a nearly silent tail.
        # It must never be shorter than the labels.
        assert progression.duration_seconds <= duration <= progression.duration_seconds + 20.0, clip_id


def test_rendering_a_missing_file_reports_an_error(tmp_path):
    with pytest.raises(render.RenderError):
        render.render_midi(tmp_path / "missing.mid", tmp_path / "out.wav", SOUNDFONT)


def test_select_midis_picks_both_variants_and_rejects_unknown_ids(tmp_path, ):
    dataset.write_dataset(dataset.load_manifest(MANIFEST)[:3], tmp_path)
    picked = render.select_midis(tmp_path / "mid", ["p02"])
    assert [f.stem for f in picked] == ["p02", "p02_drums"]
    with pytest.raises(render.RenderError):
        render.select_midis(tmp_path / "mid", ["p99"])
