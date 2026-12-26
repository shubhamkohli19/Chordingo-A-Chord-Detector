"""Rough checks of a recording against its chord sheet.

These are tools for a person labelling clips, not part of the chord detector.
They catch the mistakes that spoil a test set: a wrong lead_in or bpm, a typo
in a chord, a recording that clips. They never change a label. Anything they
flag is for you to listen to.

The chord check is a deliberately crude version of "template matching": fold
the spectrum into 12 pitch classes and compare it with 24 triad shapes. The real
engine will do this better, and its numbers do not depend on this code.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import gcd
from pathlib import Path
from typing import Sequence

import numpy as np

from . import theory
from .labio import Segment

SAMPLE_RATE = 22050


class AudioError(RuntimeError):
    """An audio file that cannot be read."""


def load_audio_mono(path: str | Path, target_rate: int = SAMPLE_RATE) -> tuple[np.ndarray, int]:
    """Read a WAV, FLAC or OGG file, mix it down to mono and resample it to `target_rate`."""
    import soundfile
    from scipy.signal import resample_poly

    try:
        data, rate = soundfile.read(str(path), dtype="float32", always_2d=True)
    except Exception as error:  # soundfile raises several error types for unreadable files
        raise AudioError(
            f"cannot read {path}: {error}. Convert it to FLAC or WAV first (see docs/RECORDING.md)."
        ) from None
    mono = data.mean(axis=1)
    if rate != target_rate:
        divisor = gcd(int(rate), target_rate)
        mono = resample_poly(mono, target_rate // divisor, int(rate) // divisor).astype(np.float32)
    return mono, target_rate


@dataclass(frozen=True)
class AudioStats:
    seconds: float
    peak_dbfs: float
    rms_dbfs: float
    clipped_fraction: float  # share of samples within 1% of full scale


def audio_stats(samples: np.ndarray, rate: int) -> AudioStats:
    if samples.size == 0:
        raise AudioError("the recording is empty")
    magnitude = np.abs(samples.astype(np.float64))
    peak = float(magnitude.max())
    rms = float(np.sqrt(np.mean(magnitude**2)))
    return AudioStats(
        seconds=samples.size / rate,
        peak_dbfs=20 * np.log10(max(peak, 1e-9)),
        rms_dbfs=20 * np.log10(max(rms, 1e-9)),
        clipped_fraction=float(np.mean(magnitude >= 0.99)),
    )


def _frames(samples: np.ndarray, size: int, hop: int) -> np.ndarray:
    if samples.size < size:
        samples = np.pad(samples, (0, size - samples.size))
    return np.lib.stride_tricks.sliding_window_view(samples, size)[::hop]


# --- Timing -----------------------------------------------------------------


def onset_strength(samples: np.ndarray, rate: int, size: int = 1024, hop: int = 256) -> tuple[np.ndarray, np.ndarray]:
    """Spectral flux: how much new energy appears in each frame. Returns (strength, frame times in seconds).

    A frame's time is its centre, so a note is reported about a frame later than it starts.
    """
    frames = _frames(samples, size, hop) * np.hanning(size)
    log_magnitude = np.log1p(20 * np.abs(np.fft.rfft(frames, axis=1)))
    rise = np.diff(log_magnitude, axis=0, prepend=log_magnitude[:1])
    strength = np.maximum(rise, 0).sum(axis=1)
    times = (np.arange(strength.size) * hop + size / 2) / rate
    return strength, times


def first_onset(strength: np.ndarray, times: np.ndarray, ratio: float = 0.3) -> float | None:
    """Time of the first clear peak: the first local maximum at least `ratio` of the strongest one."""
    if strength.size < 3 or strength.max() <= 0:
        return None
    threshold = ratio * strength.max()
    for k in range(1, strength.size - 1):
        if strength[k] >= threshold and strength[k] >= strength[k - 1] and strength[k] > strength[k + 1]:
            return float(times[k])
    return None


def bar_alignment(
    strength: np.ndarray,
    times: np.ndarray,
    lead_in: float,
    seconds_per_bar: float,
    bars: int,
    window: float = 0.15,
    min_ratio: float = 0.2,
) -> list[float | None]:
    """For each bar line, how many milliseconds after it the strongest onset within +-`window` seconds falls.

    None means no clear onset was found near that bar line. That is normal for a
    chord that is held across the bar line.
    """
    offsets: list[float | None] = []
    peak = strength.max() if strength.size else 0.0
    for bar in range(bars):
        target = lead_in + bar * seconds_per_bar
        near = np.where((times >= target - window) & (times <= target + window))[0]
        if near.size == 0 or peak <= 0:
            offsets.append(None)
            continue
        best = near[np.argmax(strength[near])]
        offsets.append(float((times[best] - target) * 1000) if strength[best] >= min_ratio * peak else None)
    return offsets


# --- Chords -----------------------------------------------------------------

_TEMPLATE_LABELS = [theory.chord_label(root, quality) for quality in theory.QUALITIES for root in range(12)]
_TEMPLATES = np.zeros((24, 12))
for _row, (_quality, _root) in enumerate((q, r) for q in theory.QUALITIES for r in range(12)):
    for _pc in theory.triad_pitch_classes(_root, _quality):
        _TEMPLATES[_row, _pc] = 1.0
_TEMPLATES /= np.linalg.norm(_TEMPLATES, axis=1, keepdims=True)


def chromagram(
    samples: np.ndarray, rate: int, size: int = 8192, hop: int = 2048, low_hz: float = 65.0, high_hz: float = 2100.0
) -> tuple[np.ndarray, np.ndarray]:
    """Energy in each of the 12 pitch classes per frame (shape frames x 12) and the frame times in seconds."""
    spectrum = np.abs(np.fft.rfft(_frames(samples, size, hop) * np.hanning(size), axis=1))
    freqs = np.fft.rfftfreq(size, 1 / rate)
    keep = (freqs >= low_hz) & (freqs <= high_hz)
    pitch_class = np.round(69 + 12 * np.log2(freqs[keep] / 440.0)).astype(int) % 12
    fold = np.zeros((keep.sum(), 12))
    fold[np.arange(keep.sum()), pitch_class] = 1.0
    chroma = np.sqrt(spectrum[:, keep]) @ fold
    times = (np.arange(chroma.shape[0]) * hop + size / 2) / rate
    return chroma, times


def rank_triads(chroma_vector: np.ndarray) -> list[tuple[str, float]]:
    """All 24 triad labels with their cosine similarity to the chroma vector, best first."""
    norm = np.linalg.norm(chroma_vector)
    similarity = _TEMPLATES @ chroma_vector / norm if norm > 0 else np.zeros(24)
    order = np.argsort(-similarity, kind="stable")
    return [(_TEMPLATE_LABELS[i], float(similarity[i])) for i in order]


@dataclass(frozen=True)
class SegmentFit:
    start: float
    end: float
    label: str  # what the sheet says
    best_label: str  # the triad that fits the audio best
    rank: int  # where the sheet's label comes in: 1 means it fits best
    label_similarity: float
    best_similarity: float

    @property
    def agrees(self) -> bool:
        return self.rank == 1


def check_chords(
    samples: np.ndarray, rate: int, segments: Sequence[Segment], min_seconds: float = 0.75
) -> list[SegmentFit]:
    """Compare each labelled chord with the triad that fits the audio best.

    Segments that are "N", shorter than `min_seconds`, or that start after the
    audio ends are skipped. The first and last 15% of a segment are ignored,
    because a chord change is rarely perfectly on the beat.
    """
    chroma, times = chromagram(samples, rate)
    audio_seconds = samples.size / rate
    fits = []
    for segment in segments:
        if segment.label == theory.NO_CHORD or segment.duration < min_seconds or segment.start >= audio_seconds:
            continue
        margin = 0.15 * segment.duration
        inside = (times >= segment.start + margin) & (times <= segment.end - margin)
        if not inside.any():
            inside = np.zeros(times.size, dtype=bool)
            inside[int(np.argmin(np.abs(times - (segment.start + segment.end) / 2)))] = True
        ranked = rank_triads(chroma[inside].mean(axis=0))
        names = [name for name, _ in ranked]
        similarity = dict(ranked)
        fits.append(
            SegmentFit(
                start=segment.start,
                end=segment.end,
                label=segment.label,
                best_label=ranked[0][0],
                rank=names.index(segment.label) + 1,
                label_similarity=similarity[segment.label],
                best_similarity=ranked[0][1],
            )
        )
    return fits
