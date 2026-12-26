import pytest

from chordingo_eval import labio, sheets
from chordingo_eval.sheets import SheetError

HEADER = "group: guitar\nsplit: dev\nbpm: 120\nlead_in: 2.0\n"  # 120 bpm in 4/4: a bar lasts 2 seconds


def parse(body, header=HEADER, sheet_id="r01"):
    return sheets.parse_sheet(header + body, sheet_id)


def segments(body, header=HEADER):
    return [(s.start, s.end, s.label) for s in sheets.label_segments(parse(body, header))]


def test_bars_become_timed_segments_after_a_no_chord_lead_in():
    assert segments("| C | G |") == [(0.0, 2.0, "N"), (2.0, 4.0, "C:maj"), (4.0, 6.0, "G:maj")]


def test_chords_in_one_bar_share_it_equally():
    assert segments("| C G | Am |")[1:] == [(2.0, 3.0, "C:maj"), (3.0, 4.0, "G:maj"), (4.0, 6.0, "A:min")]
    labels = [label for _, _, label in segments("| C G D Em |")]
    assert labels == ["N", "C:maj", "G:maj", "D:maj", "E:min"]


def test_three_four_time():
    header = HEADER + "beats_per_bar: 3\n"
    result = segments("| C D E |", header)  # a bar is 1.5 s
    assert result[1:] == [(2.0, 2.5, "C:maj"), (2.5, 3.0, "D:maj"), (3.0, 3.5, "E:maj")]


def test_the_number_of_chords_has_to_divide_the_bar():
    with pytest.raises(SheetError, match="3 chords do not divide a bar of 4 beats"):
        parse("| C G D |")


def test_neighbours_with_the_same_chord_are_merged():
    assert segments("| C | C | G |")[1:] == [(2.0, 6.0, "C:maj"), (6.0, 8.0, "G:maj")]


def test_no_lead_in_means_no_leading_segment():
    result = segments("| C |", HEADER.replace("lead_in: 2.0", "lead_in: 0"))
    assert result == [(0.0, 2.0, "C:maj")]


def test_n_means_nothing_is_played():
    assert [label for _, _, label in segments("| C | N | G |")] == ["N", "C:maj", "N", "G:maj"]


@pytest.mark.parametrize(
    "token, label",
    [
        ("G", "G:maj"),
        ("Am", "A:min"),
        ("F#m", "F#:min"),
        ("Bb", "A#:maj"),
        ("Ebm", "D#:min"),
        ("G7", "G:maj"),
        ("Cmaj7", "C:maj"),
        ("Am7", "A:min"),
        ("Dadd9", "D:maj"),
        ("Em9", "E:min"),
        ("Cmin", "C:min"),
        ("C-", "C:min"),
    ],
)
def test_chord_names_are_reduced_to_a_major_or_minor_triad(token, label):
    assert sheets.parse_chord(token) == label


@pytest.mark.parametrize("token", ["Dsus4", "Bdim", "Caug", "E5", "C/G", "Hm", "x", "Am7b5", "cm", "G:maj"])
def test_chords_outside_version_1_are_rejected(token):
    with pytest.raises(SheetError):
        sheets.parse_chord(token)


def test_a_capo_turns_the_shapes_you_play_into_the_chords_that_sound():
    header = HEADER + "capo: 2\n"
    labels = [label for _, _, label in segments("| G | D | Em | C |", header)][1:]
    assert labels == ["A:maj", "E:maj", "F#:min", "D:maj"]


def test_a_capo_wraps_around_the_octave():
    assert sheets.parse_chord("B", capo=2) == "C#:maj"


def test_comments_are_ignored_but_a_sharp_inside_a_chord_is_not_a_comment():
    sheet = parse("# verse\n| F# | Bm |  # the chorus follows", HEADER + "title: Test # not part of the title\n")
    assert sheet.bars == (("F#:maj",), ("B:min",))
    assert sheet.title == "Test"


def test_bars_can_continue_over_several_lines():
    sheet = parse("| C | G |\n| Am | F |\n")
    assert len(sheet.bars) == 4


def test_a_bar_line_may_leave_out_the_closing_bar():
    assert len(parse("| C | G").bars) == 2


@pytest.mark.parametrize(
    "header, message",
    [
        ("split: dev\nbpm: 90\nlead_in: 1\n", "missing setting"),
        ("group: guitar\nsplit: dev\nbpm: 90\nlead_in: 1\ncolour: red\n", "unknown setting 'colour'"),
        ("group: piano\nsplit: dev\nbpm: 90\nlead_in: 1\n", "group: must be one of"),
        ("group: guitar\nsplit: val\nbpm: 90\nlead_in: 1\n", "split: must be one of"),
        ("group: guitar\nsplit: dev\nbpm: fast\nlead_in: 1\n", "bpm: must be a number"),
        ("group: guitar\nsplit: dev\nbpm: 900\nlead_in: 1\n", "outside 30 to 300"),
        ("group: guitar\nsplit: dev\nbpm: 90\nlead_in: -1\n", "cannot be negative"),
        ("group: guitar\nsplit: dev\nbpm: 90\nbpm: 91\nlead_in: 1\n", "bpm is set twice"),
        ("group: guitar\nsplit: dev\nbpm: 90\nlead_in: 1\ncapo: 12\n", "outside 0 to 11"),
        ("group: guitar\nsplit: dev\nbpm: 90\nlead_in: 1\nbeats_per_bar: 1\n", "outside 2 to 12"),
        ("group: guitar\nsplit: dev\nbpm: 90\nlead_in: 1\nhello\n", "expected 'key: value'"),
    ],
)
def test_header_mistakes_are_explained(header, message):
    with pytest.raises(SheetError, match=message):
        sheets.parse_sheet(header + "| C |\n", "r01")


def test_settings_after_the_first_bar_are_rejected():
    with pytest.raises(SheetError, match="settings must come before"):
        parse("| C |\nbpm: 100\n", header=HEADER.replace("bpm: 120\n", ""))


def test_a_sheet_needs_bars():
    with pytest.raises(SheetError, match="no bars"):
        parse("")


def test_an_empty_bar_is_an_error():
    with pytest.raises(SheetError, match="empty bar"):
        parse("| C | | G |")


def test_a_bad_chord_is_reported_with_its_line():
    with pytest.raises(SheetError, match=r"line 6: 'Csus4'"):
        parse("| C |\n| Csus4 |")


@pytest.mark.parametrize("name", ["R01", "1r", "r 1", "r-1", ""])
def test_sheet_names_are_checked(name):
    with pytest.raises(SheetError, match="sheet name"):
        sheets.parse_sheet(HEADER + "| C |", name)


def test_duration_and_counts():
    sheet = parse("| C G | Am | F |")
    assert sheet.duration_seconds == pytest.approx(2.0 + 3 * 2.0)
    assert sheet.chord_count == 4


def test_label_segments_survive_the_lab_file_round_trip():
    sheet = parse("| C | G Am | F |")
    expected = sheets.label_segments(sheet)
    reread = labio.parse_lab(labio.format_lab(expected))
    assert [s.label for s in reread] == [s.label for s in expected]
    assert reread[-1].end == pytest.approx(sheet.duration_seconds)


def test_the_example_sheet_in_the_repo_is_valid(repo_root):
    text = (repo_root / "data" / "recordings" / "sheets" / "_example.txt").read_text(encoding="utf-8")
    sheet = sheets.parse_sheet(text, "r01")  # a copy of the example would be named like this
    assert sheet.group in sheets.GROUPS
    assert sheet.title == "Pop strum in G, four chords"
    assert len(sheet.bars) == 12
    assert sheet.seconds_per_bar == pytest.approx(4 * 60 / 90)


def test_find_sheets_skips_examples_and_other_files(tmp_path):
    for name in ["r02.txt", "r01.txt", "_example.txt", "notes.md"]:
        (tmp_path / name).write_text("x")
    assert [p.name for p in sheets.find_sheets(tmp_path)] == ["r01.txt", "r02.txt"]
    assert sheets.find_sheets(tmp_path / "missing") == []


def test_load_sheet_names_the_file_in_errors(tmp_path):
    (tmp_path / "r05.txt").write_text(HEADER + "| Csus4 |")
    with pytest.raises(SheetError, match=r"r05\.txt: .*Csus4"):
        sheets.load_sheet(tmp_path / "r05.txt")
