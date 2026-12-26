"""The list of clips the evaluation knows about: where each one's reference labels are, its group and its split.

Two sources feed it, both under the repo's data/ folder:

* data/synthetic/manifest.json: every progression gives two clips, <id> and <id>_drums.
* data/recordings/sheets/*.txt: one chord sheet per recorded clip (see sheets.py).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import dataset, sheets

# The columns of the README's ablation table, in order.
GROUPS = ("synthetic", "synthetic_drums", "guitar", "guitar_voice")


@dataclass(frozen=True)
class ClipEntry:
    id: str
    group: str
    split: str
    reference: Path  # the .lab file with the true chords


def load_entries(data_dir: str | Path) -> list[ClipEntry]:
    data_dir = Path(data_dir)
    entries: list[ClipEntry] = []

    manifest = data_dir / "synthetic" / "manifest.json"
    if manifest.is_file():
        for clip in dataset.clips(dataset.load_manifest(manifest)):
            entries.append(
                ClipEntry(
                    id=clip.clip_id,
                    group="synthetic_drums" if clip.drums else "synthetic",
                    split=clip.progression.split,
                    reference=data_dir / "synthetic" / "lab" / f"{clip.clip_id}.lab",
                )
            )

    for path in sheets.find_sheets(data_dir / "recordings" / "sheets"):
        sheet = sheets.load_sheet(path)
        entries.append(
            ClipEntry(
                id=sheet.id,
                group=sheet.group,
                split=sheet.split,
                reference=data_dir / "recordings" / "lab" / f"{sheet.id}.lab",
            )
        )

    seen: set[str] = set()
    for entry in entries:
        if entry.id in seen:
            raise ValueError(f"two clips share the id {entry.id!r}")
        seen.add(entry.id)
    return entries


def select(entries: list[ClipEntry], split: str) -> list[ClipEntry]:
    """Entries of one split ('dev' or 'test'), or all of them ('all')."""
    if split == "all":
        return list(entries)
    if split not in dataset.SPLITS:
        raise ValueError(f"unknown split {split!r}")
    return [entry for entry in entries if entry.split == split]
