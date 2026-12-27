"""What stops ``python -m public_page`` before it can reach a database."""

import socket

import pytest

from tests.public_page.command import AS_OF, planted, report, stops, total, write_truth

EMPTY = {"as_of": AS_OF.isoformat(), "totals": [], "planted": []}


def test_a_missing_truth_file_writes_nothing(tmp_path):
    stops(tmp_path / "truth.json", tmp_path / "site", "Cannot read the truth file")


@pytest.mark.parametrize("content", [
    "not JSON",
    "[]",
    {"as_of": AS_OF.isoformat(), "totals": []},
    EMPTY | {"planted": [planted("F8")]},
    EMPTY | {"planted": [planted("F2", report("NO_SUCH_CODE"))]},
    EMPTY | {"totals": [total("2026-03", "abc")]},
], ids=["not JSON", "a list", "no planted", "unknown fault", "unknown code", "bad amount"])  # fmt: skip
def test_an_unreadable_truth_file_writes_nothing(tmp_path, content):
    stops(write_truth(tmp_path, content), tmp_path / "site", "is not in the expected format")


def test_a_database_that_does_not_answer_writes_nothing(tmp_path):
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        port = str(server.getsockname()[1])  # Nobody listens on it once it is closed.

    truth = write_truth(tmp_path, EMPTY)

    stops(truth, tmp_path / "site", "The database cannot be used", KPI_DB_HOST="127.0.0.1", KPI_DB_PORT=port)
