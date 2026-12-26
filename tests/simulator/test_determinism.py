"""Same inputs give the same bytes, and a later date only adds files."""

import time

from simulator.__main__ import main
from tests.simulator.helpers import hashes, run_command


def invoice_files(files):
    return {name: digest for name, digest in files.items() if "invoice_lines" in name}


def test_same_inputs_same_bytes(default_run, tmp_path):
    time.sleep(2.1)  # A clock written into a file would differ now.
    run_command(tmp_path, "--out", "again", "--as-of", "2026-12-21", "--seed", "42", PYTHONHASHSEED="1")

    first = hashes(default_run.out)
    assert "truth/truth.json" in first
    assert hashes(tmp_path / "again") == first


def test_another_seed_gives_other_invoices(default_run, tmp_path):
    assert main(["--out", str(tmp_path / "other"), "--seed", "43"]) == 0

    other = invoice_files(hashes(tmp_path / "other"))
    base = invoice_files(hashes(default_run.out))
    assert other.keys() == base.keys()
    assert all(other[name] != base[name] for name in base)


def test_later_as_of_only_adds_files(default_run, tmp_path):
    assert main(["--out", str(tmp_path / "early"), "--as-of", "2026-06-01"]) == 0

    early = hashes(tmp_path / "early" / "landing")
    late = hashes(default_run.out / "landing")
    assert early.items() <= late.items()
    assert len(late) > len(early)
