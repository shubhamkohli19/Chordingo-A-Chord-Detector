"""The clip index, the folder-level scoring and the evaluate.py and make_recording_labels.py commands."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

from chordingo_eval import evaluation, index, labio, metrics, theory
from chordingo_eval.labio import Segment

EVAL_DIR = Path(__file__).resolve().parents[1]


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"script_{name}", EVAL_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def data_dir(repo_root):
    return repo_root / "data"


@pytest.fixture
def perfect_estimates(tmp_path, data_dir):
    """An estimate folder that equals the reference labels."""
    out = tmp_path / "perfect"
    out.mkdir()
    for path in (data_dir / "synthetic" / "lab").glob("*.lab"):
        (out / path.name).write_bytes(path.read_bytes())
    return out


@pytest.fixture
def shifted_estimates(tmp_path, data_dir):
    """Estimates with every boundary 0.4 s late and every third chord wrong."""
    out = tmp_path / "shifted"
    out.mkdir()
    for path in (data_dir / "synthetic" / "lab").glob("*.lab"):
        reference = labio.read_lab(path)
        estimate = [Segment(0.0, 0.4, theory.NO_CHORD)]
        for i, segment in enumerate(reference):
            label = segment.label if i % 3 else "D:maj"
            estimate.append(Segment(segment.start + 0.4, segment.end + 0.4, label))
        labio.write_lab(out / path.name, estimate)
    return out


# --- The clip index ---------------------------------------------------------


def test_the_synthetic_clips_are_indexed_with_their_groups_and_splits(data_dir):
    entries = index.load_entries(data_dir)
    assert len(entries) == 30
    assert {e.group for e in entries} == {"synthetic", "synthetic_drums"}
    assert len(index.select(entries, "dev")) == 20
    assert len(index.select(entries, "test")) == 10
    assert len(index.select(entries, "all")) == 30
    assert all(e.reference.is_file() for e in entries)
    assert {e.id for e in index.select(entries, "test")} >= {"p04", "p04_drums", "p15"}


def test_an_unknown_split_is_an_error(data_dir):
    with pytest.raises(ValueError, match="unknown split"):
        index.select(index.load_entries(data_dir), "val")


def test_recordings_are_indexed_from_their_sheets(tmp_path, data_dir):
    sheets_dir = tmp_path / "recordings" / "sheets"
    sheets_dir.mkdir(parents=True)
    (sheets_dir / "r01.txt").write_text("group: guitar\nsplit: dev\nbpm: 90\nlead_in: 1\n| C |\n", encoding="utf-8")
    (sheets_dir / "r02.txt").write_text("group: guitar_voice\nsplit: test\nbpm: 90\nlead_in: 1\n| C |\n", encoding="utf-8")
    (sheets_dir / "_skip.txt").write_text("not a sheet")
    entries = index.load_entries(tmp_path)
    assert [(e.id, e.group, e.split) for e in entries] == [("r01", "guitar", "dev"), ("r02", "guitar_voice", "test")]
    assert entries[0].reference == tmp_path / "recordings" / "lab" / "r01.lab"


# --- Scoring a folder -------------------------------------------------------


def test_perfect_estimates_score_one_everywhere(data_dir, perfect_estimates):
    entries = index.select(index.load_entries(data_dir), "all")
    results = evaluation.evaluate_clips(entries, perfect_estimates)
    assert all(r.score.wcsr == pytest.approx(1.0) for r in results)
    assert evaluation.pooled(results).wcsr == pytest.approx(1.0)


def test_shifted_estimates_score_between_zero_and_one_and_agree_with_mir_eval(data_dir, shifted_estimates):
    entries = index.select(index.load_entries(data_dir), "dev")
    results = evaluation.evaluate_clips(entries, shifted_estimates)
    assert all(0.0 < r.score.wcsr < 1.0 for r in results)
    assert evaluation.crosscheck_with_mir_eval(results, shifted_estimates) < 1e-9


def test_a_missing_estimate_is_an_error_not_a_zero(data_dir, perfect_estimates):
    (perfect_estimates / "p01.lab").unlink()
    entries = index.select(index.load_entries(data_dir), "dev")
    with pytest.raises(evaluation.EvaluationError, match="p01"):
        evaluation.evaluate_clips(entries, perfect_estimates)


def test_a_broken_estimate_file_is_reported_with_its_name(data_dir, perfect_estimates):
    (perfect_estimates / "p02.lab").write_text("0 1 C:maj\n2 3 G:maj\n", encoding="utf-8")  # gap
    entries = index.select(index.load_entries(data_dir), "dev")
    with pytest.raises(labio.LabError, match=r"p02\.lab"):
        evaluation.evaluate_clips(entries, perfect_estimates)


def test_clips_weigh_by_length_in_the_group_score():
    def result(clip_id, group, matched, total):
        entry = index.ClipEntry(clip_id, group, "dev", Path("x.lab"))
        return evaluation.ClipResult(entry, metrics.Score(matched, total))

    results = [result("a", "synthetic", 1.0, 2.0), result("b", "synthetic", 9.0, 10.0), result("c", "guitar", 5.0, 10.0)]
    groups = evaluation.by_group(results)
    assert list(groups) == ["synthetic", "guitar"]  # README column order, empty groups left out
    assert evaluation.pooled(groups["synthetic"]).wcsr == pytest.approx(10 / 12)
    table = evaluation.format_group_table(results)
    assert "| synthetic | 2 | 12.0 | 0.833 |" in table
    assert "| **all** | 3 | 22.0 | **0.682** |" in table


def test_json_output_has_overall_groups_and_clips(data_dir, perfect_estimates):
    entries = index.select(index.load_entries(data_dir), "dev")
    results = evaluation.evaluate_clips(entries, perfect_estimates)
    document = json.loads(evaluation.to_json(results, "dev"))
    assert document["split"] == "dev"
    assert document["overall"]["clips"] == 20
    assert document["overall"]["wcsr"] == 1.0
    assert set(document["groups"]) == {"synthetic", "synthetic_drums"}
    assert len(document["clips"]) == 20


# --- evaluate.py ------------------------------------------------------------


def test_command_scores_two_files(tmp_path, capsys, data_dir):
    script = load_script("evaluate")
    reference = data_dir / "synthetic" / "lab" / "p01.lab"
    assert script.main(["--ref", str(reference), "--est", str(reference)]) == 0
    assert "WCSR 1.0000" in capsys.readouterr().out


def test_command_scores_a_folder_and_writes_json(tmp_path, capsys, data_dir, shifted_estimates):
    script = load_script("evaluate")
    out = tmp_path / "results" / "row.json"
    code = script.main(["--est-dir", str(shifted_estimates), "--data-dir", str(data_dir), "--json", str(out), "--crosscheck"])
    assert code == 0
    printed = capsys.readouterr().out
    assert "| synthetic_drums |" in printed and "| **all** | 20 |" in printed
    assert "Checked against mir_eval: all 20 clips agree" in printed
    assert json.loads(out.read_text(encoding="utf-8"))["overall"]["clips"] == 20


def test_the_test_clips_need_the_final_flag(capsys, data_dir, perfect_estimates):
    script = load_script("evaluate")
    with pytest.raises(SystemExit) as stopped:
        script.main(["--est-dir", str(perfect_estimates), "--split", "test"])
    assert stopped.value.code == 2
    assert "--final" in capsys.readouterr().err

    assert script.main(["--est-dir", str(perfect_estimates), "--split", "test", "--final"]) == 0
    printed = capsys.readouterr().out
    assert "FINAL RUN on the test clips" in printed and "| **all** | 10 |" in printed


def test_command_reports_a_missing_estimate_and_exits_with_2(capsys, data_dir, perfect_estimates):
    (perfect_estimates / "p03.lab").unlink()
    script = load_script("evaluate")
    assert script.main(["--est-dir", str(perfect_estimates)]) == 2
    assert "p03" in capsys.readouterr().err


def test_command_needs_pair_or_folder(capsys):
    script = load_script("evaluate")
    with pytest.raises(SystemExit) as stopped:
        script.main([])
    assert stopped.value.code == 2
    with pytest.raises(SystemExit):
        script.main(["--ref", "a.lab"])


def test_the_script_runs_from_the_command_line(data_dir):
    reference = data_dir / "synthetic" / "lab" / "p01.lab"
    done = subprocess.run(
        [sys.executable, str(EVAL_DIR / "evaluate.py"), "--ref", str(reference), "--est", str(reference)],
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    assert "WCSR 1.0000" in done.stdout


# --- make_recording_labels.py ----------------------------------------------


def test_recording_labels_are_written_and_checked(tmp_path, capsys):
    script = load_script("make_recording_labels")
    sheets_dir = tmp_path / "sheets"
    sheets_dir.mkdir()
    sheet = sheets_dir / "r01.txt"
    sheet.write_text("group: guitar\nsplit: dev\nbpm: 120\nlead_in: 2\n| C | G |\n", encoding="utf-8")

    assert script.main(["--dir", str(tmp_path), "--check"]) == 1  # nothing written yet
    assert "Out of date: r01.lab" in capsys.readouterr().err

    assert script.main(["--dir", str(tmp_path)]) == 0
    lab = (tmp_path / "lab" / "r01.lab").read_text(encoding="utf-8")
    assert lab == "0.000000\t2.000000\tN\n2.000000\t4.000000\tC:maj\n4.000000\t6.000000\tG:maj\n"
    assert script.main(["--dir", str(tmp_path), "--check"]) == 0

    sheet.write_text("group: guitar\nsplit: dev\nbpm: 120\nlead_in: 2\n| C | D |\n", encoding="utf-8")
    assert script.main(["--dir", str(tmp_path), "--check"]) == 1


def test_recording_labels_explain_a_bad_sheet(tmp_path, capsys):
    script = load_script("make_recording_labels")
    (tmp_path / "sheets").mkdir()
    (tmp_path / "sheets" / "r01.txt").write_text("group: guitar\nsplit: dev\nbpm: 120\nlead_in: 2\n| Csus4 |\n", encoding="utf-8")
    assert script.main(["--dir", str(tmp_path)]) == 2
    assert "r01.txt" in capsys.readouterr().err


def test_recording_labels_with_no_sheets_is_not_an_error(tmp_path, capsys):
    script = load_script("make_recording_labels")
    assert script.main(["--dir", str(tmp_path)]) == 0
    assert "No sheets found" in capsys.readouterr().out


def test_an_unknown_id_is_reported(tmp_path, capsys):
    script = load_script("make_recording_labels")
    (tmp_path / "sheets").mkdir()
    assert script.main(["r09", "--dir", str(tmp_path)]) == 2
    assert "r09" in capsys.readouterr().err
