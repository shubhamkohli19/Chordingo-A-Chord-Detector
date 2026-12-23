import pytest

from chordingo_eval import theory


@pytest.mark.parametrize(
    "name, expected",
    [("C", 0), ("C#", 1), ("Db", 1), ("D", 2), ("Eb", 3), ("F#", 6), ("Bb", 10), ("B", 11), ("Cb", 11), ("B#", 0)],
)
def test_parse_note(name, expected):
    assert theory.parse_note(name) == expected


@pytest.mark.parametrize("name", ["", "H", "c", "C##", "Cx", "C#b", "C "])
def test_parse_note_rejects_bad_names(name):
    with pytest.raises(ValueError):
        theory.parse_note(name)


@pytest.mark.parametrize(
    "numeral, expected",
    [
        ("I", (0, "maj")),
        ("ii", (2, "min")),
        ("iii", (4, "min")),
        ("IV", (5, "maj")),
        ("V", (7, "maj")),
        ("vi", (9, "min")),
        ("bVII", (10, "maj")),
        ("bVI", (8, "maj")),
        ("bIII", (3, "maj")),
        ("i", (0, "min")),
        ("iv", (5, "min")),
        ("v", (7, "min")),
    ],
)
def test_parse_roman(numeral, expected):
    assert theory.parse_roman(numeral) == expected


@pytest.mark.parametrize("numeral", ["", "Iv", "VIII", "viii", "7", "I7", "bb7", "ø"])
def test_parse_roman_rejects_bad_numerals(numeral):
    with pytest.raises(ValueError):
        theory.parse_roman(numeral)


def test_chord_label_uses_sharps():
    assert theory.chord_label(0, "maj") == "C:maj"
    assert theory.chord_label(10, "min") == "A#:min"
    assert theory.chord_label(12, "maj") == "C:maj"
    with pytest.raises(ValueError):
        theory.chord_label(0, "7")


def test_triads():
    assert theory.triad_pitch_classes(0, "maj") == (0, 4, 7)
    assert theory.triad_pitch_classes(9, "min") == (9, 0, 4)
    assert theory.triad_pitch_classes(11, "maj") == (11, 3, 6)


def test_key_label():
    assert theory.key_label(0, "major") == "C:maj"
    assert theory.key_label(9, "minor") == "A:min"
    with pytest.raises(ValueError):
        theory.key_label(0, "dorian")


def test_label_pattern():
    for good in ("N", "C:maj", "F#:min", "A#:maj"):
        assert theory.LABEL_PATTERN.match(good)
    for bad in ("", "Db:maj", "C", "C:7", "c:maj", "N:maj", "C:maj\n"):
        assert not theory.LABEL_PATTERN.match(bad), bad
