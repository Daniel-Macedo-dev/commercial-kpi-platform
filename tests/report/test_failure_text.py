import json
import subprocess
import sys
from pathlib import Path

import pytest

from report.failure_text import failure_text

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_STEP = "Run the pipeline"


def write_summary(folder, failed_checks, *, status="failed", step="checks"):
    path = folder / "summary.json"
    summary = {"as_of": "2026-04-27", "status": status, "step": step, "failed_checks": failed_checks}
    path.write_text(json.dumps(summary), encoding="utf-8")
    return path


def checks(code, *subjects):
    return [{"check_code": code, "subject": subject} for subject in subjects]


def test_one_failed_check_names_the_step_and_the_check(tmp_path):
    path = write_summary(tmp_path, checks("FILE_REJECTED", "erp_returns|2026-W15"))

    assert failure_text(path, WORKFLOW_STEP) == (
        "The pipeline failed at step 'checks'.\n"
        "Failed blocking checks:\n"
        "- FILE_REJECTED: 1 subject: erp_returns|2026-W15"
    )


def test_many_subjects_of_one_code_show_the_count_and_the_first_five(tmp_path):
    path = write_summary(tmp_path, checks("UNIQUE_KEY", *[f"key-{number}" for number in range(1, 13)]))

    lines = failure_text(path, WORKFLOW_STEP).splitlines()

    assert lines[2:] == ["- UNIQUE_KEY: 12 subjects, the first 5: key-1, key-2, key-3, key-4, key-5"]


def test_every_failed_code_gets_one_line(tmp_path):
    failed = checks("ROW_BALANCE", "a") + checks("ORPHAN_KEY", "b", "c") + checks("ROW_BALANCE", "d\ne")
    path = write_summary(tmp_path, failed)

    lines = failure_text(path, WORKFLOW_STEP).splitlines()

    assert lines[2:] == ["- ROW_BALANCE: 2 subjects: a, d e", "- ORPHAN_KEY: 2 subjects: b, c"]


def test_a_failed_test_without_a_check_code_is_named_on_its_own_line(tmp_path):
    failed = checks("", "unique_dim_date_date_day", "not_null_dim_date_year") + checks("ROW_BALANCE", "a")
    path = write_summary(tmp_path, failed, step="build")

    assert failure_text(path, WORKFLOW_STEP).splitlines()[1:] == [
        "Failed blocking checks:",
        "- test unique_dim_date_date_day (not in the list of checks)",
        "- test not_null_dim_date_year (not in the list of checks)",
        "- ROW_BALANCE: 1 subject: a",
    ]


def test_a_step_that_failed_without_a_check(tmp_path):
    path = write_summary(tmp_path, [], step="load")

    assert failure_text(path, WORKFLOW_STEP) == (
        "The pipeline failed at step 'load'.\nNo blocking check is listed as failed."
    )


def test_a_published_run_failed_later_in_the_workflow(tmp_path):
    path = write_summary(tmp_path, [], status="published", step="publish")

    assert failure_text(path, "Build the site") == "The run failed at workflow step 'Build the site'."


def test_no_file_names_the_workflow_step(tmp_path):
    expected = f"The run failed at workflow step '{WORKFLOW_STEP}'."

    assert failure_text(tmp_path / "missing.json", WORKFLOW_STEP) == expected
    # A folder exists but cannot be read as a file.
    assert failure_text(tmp_path, WORKFLOW_STEP) == expected


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"Traceback (most recent call last):",
        b'{"status": "failed"',
        b"\xff\xfe\x00",
        pytest.param(b"[" * 100_000, id="nested-too-deep"),
        b"[]",
        b'"failed"',
        b"{}",
        b'{"status": "running", "step": "load", "failed_checks": []}',
        b'{"status": "failed", "step": null, "failed_checks": []}',
        b'{"status": "failed", "step": "load", "failed_checks": null}',
        b'{"status": "failed", "step": "load", "failed_checks": {}}',
        b'{"status": "failed", "step": "load", "failed_checks": {"ROW_BALANCE": "all"}}',
        b'{"status": "failed", "step": "load", "failed_checks": ""}',
        b'{"status": "failed", "step": "load", "failed_checks": 0}',
        b'{"status": "failed", "step": "", "failed_checks": []}',
        b'{"status": "failed", "step": "   ", "failed_checks": []}',
        b'{"status": "failed", "step": "\\n\\t", "failed_checks": []}',
        b'{"status": "failed", "step": "load", "failed_checks": ["ROW_BALANCE"]}',
        b'{"status": "failed", "step": "load", "failed_checks": [{"check_code": "ROW_BALANCE"}]}',
    ],
)
def test_a_file_that_is_not_a_summary_names_the_workflow_step(tmp_path, content):
    path = tmp_path / "summary.json"
    path.write_bytes(content)

    assert failure_text(path, WORKFLOW_STEP) == f"The run failed at workflow step '{WORKFLOW_STEP}'."


def test_the_command_prints_utf_8(tmp_path):
    path = write_summary(tmp_path, checks("KEY_CONFLICT", "São José|1"))

    done = subprocess.run(
        [sys.executable, "-m", "report.failure_text", "--summary-file", str(path), "--workflow-step", WORKFLOW_STEP],
        cwd=ROOT,
        capture_output=True,
        check=True,
        timeout=60,
    )

    assert done.stdout.decode("utf-8").splitlines() == failure_text(path, WORKFLOW_STEP).splitlines()
