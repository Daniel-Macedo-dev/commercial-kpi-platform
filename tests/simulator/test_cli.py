"""The command replaces only a folder that is empty or that it wrote before."""

import shutil

import pytest

from simulator.__main__ import main
from tests.simulator.helpers import hashes


def run(out):
    return main(["--out", str(out), "--as-of", "2025-01-20"])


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
