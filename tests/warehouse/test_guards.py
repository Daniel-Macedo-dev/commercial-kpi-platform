"""Database tests never reach the development database, and CI cannot pass by skipping them.

Each case runs pytest on the publication tests in a child process. The host name cannot resolve, so even a broken
guard cannot reach a real database from here.
"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run_database_tests(**variables):
    env = {name: value for name, value in os.environ.items() if name not in ("KPI_DB_PORT", "KPI_FAIL_ON_SKIP")}
    env.update(KPI_DB_HOST="database.invalid", **variables)
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider", "tests/warehouse/test_publish.py"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )


def test_database_tests_skip_without_a_port():
    result = run_database_tests()

    assert result.returncode == 0, result.stdout
    assert "KPI_DB_PORT is not set" in result.stdout
    assert "4 skipped" in result.stdout


def test_database_tests_fail_on_the_development_port():
    result = run_database_tests(KPI_DB_PORT="36432")

    assert result.returncode == 1, result.stdout
    assert "the development database" in result.stdout
    assert "database.invalid" not in result.stdout


def test_a_skipped_test_fails_the_run_when_asked_to():
    result = run_database_tests(KPI_FAIL_ON_SKIP="1")

    assert result.returncode == 1, result.stdout
    assert "4 skipped, failing the run" in result.stdout
