"""The scorer against hand-worked answers and against mir_eval, the reference implementation."""

import random

import mir_eval
import numpy as np
import pytest

from chordingo_eval import labio, metrics, theory
from chordingo_eval.labio import Segment


def segs(*items):
    return [Segment(start, end, label) for start, end, label in items]


def mir_eval_wcsr(reference, estimate):
    def split(segments):
        return np.array([[s.start, s.end] for s in segments]), [s.label for s in segments]

    ref_intervals, ref_labels = split(reference)
    est_intervals, est_labels = split(estimate)
    return mir_eval.chord.evaluate(ref_intervals, ref_labels, est_intervals, est_labels)["majmin"]


REF = segs((0, 2, "C:maj"), (2, 4, "G:maj"), (4, 6, "N"))

# (name, estimate, hand-worked WCSR). The reference is REF: 6 seconds.
CASES = [
    ("exact", segs((0, 2, "C:maj"), (2, 4, "G:maj"), (4, 6, "N")), 1.0),
    ("everything wrong", segs((0, 2, "D:maj"), (2, 4, "A:min"), (4, 6, "C:maj")), 0.0),
    ("one of three right", segs((0, 2, "C:maj"), (2, 4, "G:min"), (4, 6, "C:maj")), 2 / 6),
    ("boundary half a second late", segs((0, 2.5, "C:maj"), (2.5, 4, "G:maj"), (4, 6, "N")), 5.5 / 6),
    ("major instead of minor", segs((0, 2, "C:min"), (2, 4, "G:maj"), (4, 6, "N")), 4 / 6),
    ("one chord for the whole clip", segs((0, 6, "C:maj")), 2 / 6),
    ("silent over a no-chord tail: the tail counts as N", segs((0, 2, "C:maj"), (2, 4, "G:maj")), 1.0),
    ("starts one second late: the missing second counts as N", segs((1, 2, "C:maj"), (2, 4, "G:maj"), (4, 6, "N")), 5 / 6),
    ("extends past the end: ignored", segs((0, 2, "C:maj"), (2, 4, "G:maj"), (4, 9, "N")), 1.0),
    ("starts before the beginning: ignored", segs((-3, 2, "C:maj"), (2, 4, "G:maj"), (4, 6, "N")), 1.0),
    ("only the tail", segs((4, 6, "N")), 2 / 6),
]


@pytest.mark.parametrize("name, estimate, expected", CASES, ids=[c[0] for c in CASES])
def test_hand_worked_cases_agree_with_mir_eval(name, estimate, expected):
    assert metrics.wcsr(REF, estimate) == pytest.approx(expected, abs=1e-12)
    assert mir_eval_wcsr(REF, estimate) == pytest.approx(expected, abs=1e-12)


def test_the_score_reports_matched_and_total_seconds():
    score = metrics.score(REF, segs((0, 2.5, "C:maj"), (2.5, 4, "G:maj"), (4, 6, "N")))
    assert score.matched_seconds == pytest.approx(5.5)
    assert score.total_seconds == pytest.approx(6.0)


def test_a_reference_that_does_not_start_at_zero():
    reference = segs((1, 3, "C:maj"), (3, 5, "N"))
    estimate = segs((0, 2, "C:maj"), (2, 5, "N"))
    assert metrics.wcsr(reference, estimate) == pytest.approx(mir_eval_wcsr(reference, estimate))
    assert metrics.wcsr(reference, estimate) == pytest.approx(3 / 4)


def test_an_estimate_in_a_different_spelling_scores_the_same():
    reference = labio.parse_lab("0 2 C#:maj\n2 4 A#:min\n")
    estimate = labio.parse_lab("0 2 Db:maj\n2 4 Bb:min\n")
    assert metrics.wcsr(reference, estimate) == 1.0


def test_scores_add_up_across_clips_weighted_by_length():
    short = metrics.Score(1.0, 2.0)  # 50% of 2 s
    long = metrics.Score(9.0, 10.0)  # 90% of 10 s
    total = short + long
    assert total.wcsr == pytest.approx(10 / 12)


def test_an_empty_reference_is_rejected():
    with pytest.raises(ValueError):
        metrics.score([], REF)


def _random_segmentation(rng, start, end):
    """Contiguous segments from start to end with boundaries on a 0.1 s grid, so boundaries often coincide."""
    labels = [theory.NO_CHORD] + [theory.chord_label(root, quality) for root in range(12) for quality in theory.QUALITIES]
    # Few labels in play, so that neighbours and the two sides often agree.
    palette = rng.sample(labels, 4)
    boundaries = [start]
    while boundaries[-1] < end - 0.2:
        boundaries.append(round(boundaries[-1] + rng.uniform(0.2, 3.0), 1))
    boundaries[-1] = end
    boundaries = sorted(set(boundaries))
    return [Segment(a, b, rng.choice(palette)) for a, b in zip(boundaries, boundaries[1:])]


def test_random_clips_agree_with_mir_eval():
    rng = random.Random(20261226)
    compared = 0
    for _ in range(600):
        length = round(rng.uniform(4, 20), 1)
        reference = _random_segmentation(rng, 0.0, length)
        # The estimate may start late or early and end early or late, but always overlaps the reference.
        est_start = round(rng.uniform(-1.0, 2.0), 1)
        est_end = round(rng.uniform(length - 2.0, length + 1.0), 1)
        estimate = _random_segmentation(rng, est_start, est_end)
        # mir_eval raises an error when an estimate segment only touches the reference's span from outside
        # (one that ends exactly at the start, or starts exactly at the end). Ours simply ignores it.
        if any(s.end == 0.0 or s.start == length for s in estimate):
            assert metrics.wcsr(reference, estimate) >= 0.0
            continue
        assert metrics.wcsr(reference, estimate) == pytest.approx(mir_eval_wcsr(reference, estimate), abs=1e-9)
        compared += 1
    assert compared > 450


def test_real_labels_with_a_shifted_and_corrupted_estimate_agree_with_mir_eval(repo_root):
    rng = random.Random(7)
    for path in sorted((repo_root / "data" / "synthetic" / "lab").glob("p0[1-4]*.lab")):
        reference = labio.read_lab(path)
        # Every boundary 0.37 s late, and every third chord replaced by a random major chord.
        estimate = [Segment(0.0, 0.37, theory.NO_CHORD)]
        for index, segment in enumerate(reference):
            label = segment.label if index % 3 else theory.chord_label(rng.randrange(12), "maj")
            estimate.append(Segment(segment.start + 0.37, segment.end + 0.37, label))
        expected = mir_eval_wcsr(reference, estimate)
        assert 0.0 < expected < 1.0
        assert metrics.wcsr(reference, estimate) == pytest.approx(expected, abs=1e-9)
