"""The date a weekly run pretends to be on. `python -m report.as_of` prints it for the present moment."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

SAO_PAULO = ZoneInfo("America/Sao_Paulo")


def last_monday(now: datetime) -> date:
    """The last Monday that is not after the day of `now` in São Paulo."""
    if now.utcoffset() is None:
        raise ValueError("the moment needs a time zone")
    day = now.astimezone(SAO_PAULO).date()
    return day - timedelta(days=day.weekday())


if __name__ == "__main__":
    print(last_monday(datetime.now(UTC)).isoformat())
