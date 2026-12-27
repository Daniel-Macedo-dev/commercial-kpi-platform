import subprocess
import sys
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from report.as_of import last_monday

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        # A Sunday belongs to the week of the Monday before it.
        (datetime(2026, 4, 26, 12, 0, tzinfo=UTC), date(2026, 4, 20)),
        # A Monday is its own answer.
        (datetime(2026, 4, 27, 12, 0, tzinfo=UTC), date(2026, 4, 27)),
        # 01:00 UTC on a Monday is still Sunday in São Paulo.
        (datetime(2026, 4, 27, 1, 0, tzinfo=UTC), date(2026, 4, 20)),
        # The day turns in São Paulo at 03:00 UTC: one second before it is still Sunday.
        (datetime(2026, 4, 27, 2, 59, 59, tzinfo=UTC), date(2026, 4, 20)),
        (datetime(2026, 4, 27, 3, 0, tzinfo=UTC), date(2026, 4, 27)),
        # The same moment written with another offset gives the same answer.
        (datetime(2026, 4, 27, 10, 0, tzinfo=timezone(timedelta(hours=9))), date(2026, 4, 20)),
    ],
)
def test_last_monday_is_read_in_sao_paulo(now, expected):
    assert last_monday(now) == expected


def test_a_moment_without_time_zone_is_refused():
    with pytest.raises(ValueError):
        last_monday(datetime(2026, 4, 27, 12, 0))


def test_the_command_prints_only_the_date():
    before = last_monday(datetime.now(UTC))
    done = subprocess.run(
        [sys.executable, "-m", "report.as_of"], cwd=ROOT, capture_output=True, text=True, check=True, timeout=60
    )
    after = last_monday(datetime.now(UTC))

    assert done.stdout in {f"{before.isoformat()}\n", f"{after.isoformat()}\n"}
