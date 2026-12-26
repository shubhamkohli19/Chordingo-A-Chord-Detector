"""Score a folder of estimated .lab files against the reference labels, clip by clip and group by group."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from . import index, labio, metrics


class EvaluationError(RuntimeError):
    """The evaluation cannot run, for example because an estimate file is missing."""


@dataclass(frozen=True)
class ClipResult:
    entry: index.ClipEntry
    score: metrics.Score


def evaluate_clips(entries: list[index.ClipEntry], estimate_dir: str | Path) -> list[ClipResult]:
    """Score every entry. A missing estimate file is an error: scoring it as zero would hide a bug."""
    estimate_dir = Path(estimate_dir)
    missing = [entry.id for entry in entries if not (estimate_dir / f"{entry.id}.lab").is_file()]
    if missing:
        shown = ", ".join(missing[:10]) + (f" and {len(missing) - 10} more" if len(missing) > 10 else "")
        raise EvaluationError(f"no estimate .lab file in {estimate_dir} for: {shown}")

    results = []
    for entry in entries:
        if not entry.reference.is_file():
            raise EvaluationError(
                f"reference labels for {entry.id} are missing: {entry.reference}. "
                "Run eval/make_dataset.py or eval/make_recording_labels.py."
            )
        reference = labio.read_lab(entry.reference)
        estimate = labio.read_lab(estimate_dir / f"{entry.id}.lab")
        results.append(ClipResult(entry, metrics.score(reference, estimate)))
    return results


def pooled(results: list[ClipResult]) -> metrics.Score:
    """Matched and total seconds over several clips. Longer clips weigh more, as in mir_eval's corpus averages."""
    total = metrics.ZERO
    for result in results:
        total = total + result.score
    return total


def by_group(results: list[ClipResult]) -> dict[str, list[ClipResult]]:
    """Results of each group that has any clips, in the README's column order."""
    return {
        group: [r for r in results if r.entry.group == group]
        for group in index.GROUPS
        if any(r.entry.group == group for r in results)
    }


def format_clip_table(results: list[ClipResult]) -> str:
    lines = ["| clip | group | split | seconds | WCSR |", "|---|---|---|---:|---:|"]
    for r in results:
        lines.append(
            f"| {r.entry.id} | {r.entry.group} | {r.entry.split} | {r.score.total_seconds:.1f} | {r.score.wcsr:.3f} |"
        )
    return "\n".join(lines)


def format_group_table(results: list[ClipResult]) -> str:
    lines = ["| group | clips | seconds | WCSR |", "|---|---:|---:|---:|"]
    for group, members in by_group(results).items():
        total = pooled(members)
        lines.append(f"| {group} | {len(members)} | {total.total_seconds:.1f} | {total.wcsr:.3f} |")
    overall = pooled(results)
    lines.append(f"| **all** | {len(results)} | {overall.total_seconds:.1f} | **{overall.wcsr:.3f}** |")
    return "\n".join(lines)


def to_json(results: list[ClipResult], split: str) -> str:
    def block(members: list[ClipResult]) -> dict:
        total = pooled(members)
        return {
            "clips": len(members),
            "seconds": round(total.total_seconds, 6),
            "matched_seconds": round(total.matched_seconds, 6),
            "wcsr": round(total.wcsr, 6),
        }

    document = {
        "metric": "wcsr_majmin",
        "split": split,
        "overall": block(results),
        "groups": {group: block(members) for group, members in by_group(results).items()},
        "clips": [
            {
                "id": r.entry.id,
                "group": r.entry.group,
                "split": r.entry.split,
                "seconds": round(r.score.total_seconds, 6),
                "matched_seconds": round(r.score.matched_seconds, 6),
                "wcsr": round(r.score.wcsr, 6),
            }
            for r in results
        ],
    }
    return json.dumps(document, indent=2) + "\n"


def crosscheck_with_mir_eval(results: list[ClipResult], estimate_dir: str | Path) -> float:
    """Recompute every clip's score with mir_eval and return the largest difference.

    mir_eval reads the .lab files itself, so this checks the reader and the
    metric together. Raises EvaluationError if any clip differs by more than 1e-6.
    """
    try:
        import mir_eval
    except ImportError:
        raise EvaluationError("mir_eval is not installed; run: pip install -r eval/requirements.txt") from None

    estimate_dir = Path(estimate_dir)
    worst = 0.0
    for r in results:
        ref_intervals, ref_labels = mir_eval.io.load_labeled_intervals(str(r.entry.reference))
        est_intervals, est_labels = mir_eval.io.load_labeled_intervals(str(estimate_dir / f"{r.entry.id}.lab"))
        expected = mir_eval.chord.evaluate(ref_intervals, ref_labels, est_intervals, est_labels)["majmin"]
        difference = abs(expected - r.score.wcsr)
        worst = max(worst, difference)
        if difference > 1e-6:
            raise EvaluationError(
                f"{r.entry.id}: this scorer says {r.score.wcsr:.6f} but mir_eval says {expected:.6f}"
            )
    return worst
