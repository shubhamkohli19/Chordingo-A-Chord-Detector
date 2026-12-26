import math

import pytest

from chordingo_eval import labio
from chordingo_eval.labio import LabError, Segment


def test_parse_tab_separated_lines():
    segments = labio.parse_lab("0.0\t2.0\tC:maj\n2.0\t4.5\tN\n")
    assert segments == [Segment(0.0, 2.0, "C:maj"), Segment(2.0, 4.5, "N")]


def test_blank_lines_comments_and_spaces_are_accepted():
    text = "# a comment\n\n0 1.5   A:min\n   \n1.5 3 \t G:maj\n"
    assert labio.parse_lab(text) == [Segment(0.0, 1.5, "A:min"), Segment(1.5, 3.0, "G:maj")]


def test_flats_are_written_with_sharps():
    segments = labio.parse_lab("0 1 Bb:min\n1 2 Db:maj\n2 3 Gb:maj\n")
    assert [s.label for s in segments] == ["A#:min", "C#:maj", "F#:maj"]


@pytest.mark.parametrize(
    "label", ["C", "C:7", "C:maj7", "C:dim", "H:maj", "c:maj", "C:MAJ", "X", "n", "C#b:maj", "C:", ":maj", "N:maj"]
)
def test_labels_outside_the_vocabulary_are_rejected(label):
    with pytest.raises(LabError, match="unknown chord label"):
        labio.parse_lab(f"0 1 {label}\n")


@pytest.mark.parametrize("line", ["0 1", "0 1 C:maj extra", "0", "C:maj"])
def test_wrong_number_of_fields(line):
    with pytest.raises(LabError, match="expected 'start end label'"):
        labio.parse_lab(line + "\n")


@pytest.mark.parametrize("line", ["a 1 N", "0 b N", "nan 1 N", "0 inf N", "-0.5 1 N", "1 1 N", "2 1 N"])
def test_bad_times(line):
    with pytest.raises(LabError):
        labio.parse_lab(line + "\n")


def test_overlap_is_an_error():
    with pytest.raises(LabError, match="overlap"):
        labio.parse_lab("0 2 C:maj\n1.9 3 G:maj\n")


def test_gap_is_an_error_and_the_message_names_the_lines():
    with pytest.raises(LabError, match=r"gap between line 1 .* and line 2"):
        labio.parse_lab("0 1 C:maj\n1.5 3 G:maj\n")


def test_rounding_sized_gap_is_tolerated():
    segments = labio.parse_lab("0 1 C:maj\n1.0000004 3 G:maj\n")
    assert len(segments) == 2


def test_lines_out_of_order_are_sorted():
    segments = labio.parse_lab("2 4 G:maj\n0 2 C:maj\n")
    assert [s.label for s in segments] == ["C:maj", "G:maj"]


def test_error_message_names_the_source_and_line():
    with pytest.raises(LabError, match=r"my\.lab:3"):
        labio.parse_lab("0 1 N\n1 2 N\n2 3 Q:maj\n", source="my.lab")


@pytest.mark.parametrize("text", ["", "\n\n", "# only a comment\n"])
def test_a_file_without_segments_is_an_error(text):
    with pytest.raises(LabError, match="no segments"):
        labio.parse_lab(text)


def test_write_then_read_round_trips_and_uses_unix_newlines(tmp_path):
    segments = [Segment(0.0, 1.234567, "N"), Segment(1.234567, 3.0, "F#:min")]
    path = tmp_path / "x.lab"
    labio.write_lab(path, segments)
    assert b"\r" not in path.read_bytes()
    assert labio.read_lab(path) == segments


def test_reading_a_missing_file_is_a_lab_error(tmp_path):
    with pytest.raises(LabError, match="cannot read"):
        labio.read_lab(tmp_path / "missing.lab")


def test_every_committed_reference_label_file_reads_and_covers_its_clip(repo_root):
    paths = sorted((repo_root / "data" / "synthetic" / "lab").glob("*.lab"))
    assert len(paths) == 30
    for path in paths:
        segments = labio.read_lab(path)
        assert segments[0].start == 0.0
        assert math.isclose(segments[-1].end, sum(s.duration for s in segments), rel_tol=1e-9)
