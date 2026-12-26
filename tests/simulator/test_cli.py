"""The command replaces only a folder that is empty or that it wrote before."""

import shutil
import sys
from pathlib import Path

import pytest

from simulator.__main__ import main
from tests.simulator.helpers import hashes


def run(out):
    return main(["--out", str(out), "--as-of", "2025-01-20"])


def link_folder(link, target):
    """A junction on Windows, which needs no special right, and a symlink elsewhere."""
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def test_linked_truth_folder_does_not_mark_a_previous_output(tmp_path):
    assert run(tmp_path / "other") == 0
    other = hashes(tmp_path / "other")
    budget = tmp_path / "budget"
    budget.mkdir()
    (budget / "budget.csv").write_text("keep me", encoding="utf-8")
    link_folder(budget / "truth", tmp_path / "other" / "truth")

    assert run(budget) == 1
    assert sorted(path.name for path in budget.iterdir()) == ["budget.csv", "truth"]
    assert (budget / "budget.csv").read_text(encoding="utf-8") == "keep me"
    assert hashes(tmp_path / "other") == other


def test_linked_truth_file_does_not_mark_a_previous_output(tmp_path, monkeypatch):
    assert run(tmp_path / "other") == 0
    target = tmp_path / "other" / "truth" / "truth.json"
    budget = tmp_path / "budget"
    (budget / "truth").mkdir(parents=True)
    (budget / "budget.csv").write_text("keep me", encoding="utf-8")
    link = budget / "truth" / "truth.json"
    try:
        link.symlink_to(target)
    except OSError:
        # Some Windows accounts may not create links to files: let a copy answer as one.
        link.write_bytes(target.read_bytes())
        is_symlink = Path.is_symlink
        monkeypatch.setattr(Path, "is_symlink", lambda path: path == link.resolve() or is_symlink(path))

    assert run(budget) == 1
    assert (budget / "budget.csv").read_text(encoding="utf-8") == "keep me"
    assert not (budget / "landing").exists()


def test_path_through_a_missing_folder_is_judged_where_it_leads(tmp_path, capsys):
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "notes.txt").write_text("keep me", encoding="utf-8")
    before = hashes(reports)

    assert run(reports / "missing" / "..") == 1
    assert hashes(reports) == before
    assert not (reports / "missing").exists()
    assert f"{reports} is not" in capsys.readouterr().err


def test_folder_with_other_content_is_left_alone(tmp_path):
    (tmp_path / "notes.txt").write_text("keep me", encoding="utf-8")
    (tmp_path / "truth").mkdir()
    (tmp_path / "truth" / "other.json").write_text("{}", encoding="utf-8")
    before = hashes(tmp_path)

    assert run(tmp_path) == 1
    assert hashes(tmp_path) == before
    assert not (tmp_path / "landing").exists()


def test_file_is_left_alone(tmp_path, capsys):
    target = tmp_path / "simulation"
    target.write_text("keep me", encoding="utf-8")

    assert run(target) == 1
    assert target.read_text(encoding="utf-8") == "keep me"
    assert str(target) in capsys.readouterr().err


@pytest.mark.parametrize("folder", ["empty", "missing/nested"])
def test_empty_or_missing_folder_is_written(tmp_path, folder):
    out = tmp_path / folder
    if folder == "empty":
        out.mkdir()

    assert run(out) == 0
    assert (out / "truth" / "truth.json").is_file()
    assert (out / "landing" / "erp" / "2025-01-20").is_dir()


def test_before_the_first_delivery_the_landing_folder_is_empty(tmp_path):
    assert main(["--out", str(tmp_path / "out"), "--as-of", "2024-12-01"]) == 0

    assert (tmp_path / "out" / "landing").is_dir()
    assert not list((tmp_path / "out" / "landing").iterdir())
    assert (tmp_path / "out" / "truth" / "truth.json").is_file()


def test_previous_output_is_replaced(tmp_path):
    assert main(["--out", str(tmp_path / "out"), "--as-of", "2025-03-03"]) == 0
    (tmp_path / "out" / "stale.txt").write_text("old", encoding="utf-8")

    assert run(tmp_path / "out") == 0
    assert run(tmp_path / "fresh") == 0
    assert hashes(tmp_path / "out") == hashes(tmp_path / "fresh")


def test_interrupted_replacement_can_be_run_again(tmp_path, monkeypatch):
    """A file held open by another program must not lock the folder for good."""
    assert run(tmp_path / "out") == 0

    def locked(path):
        raise PermissionError(f"{path} is in use")

    with monkeypatch.context() as patch:
        patch.setattr(shutil, "rmtree", locked)
        assert run(tmp_path / "out") == 1

    assert run(tmp_path / "out") == 0
