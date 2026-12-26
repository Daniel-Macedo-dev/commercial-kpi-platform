"""Target workbooks: set without looking at sales, delivered before their year, equal bytes."""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from zipfile import ZipFile

import openpyxl
import pytest

from simulator.build import build_world
from simulator.targets_file import plan_target_files, write_target_files
from simulator.world import yearly_targets
from tests.simulator.helpers import hashes

AS_OF = date(2026, 12, 21)
WORKBOOKS = {
    2025: "targets/2024-12-30/targets_2025_v1.xlsx",
    2026: "targets/2025-12-29/targets_2026_v1.xlsx",
}


def cells(path):
    """(rep, line) to the list of amounts of the 12 months."""
    workbook = openpyxl.load_workbook(path, read_only=True)
    header, *rows = workbook["Targets"].iter_rows(values_only=True)
    workbook.close()
    return {(row[0], row[1]): [Decimal(str(value)) for value in row[2:]] for row in rows}


def test_targets_ignore_sales_volume(tmp_path):
    usual = build_world(42, AS_OF)
    doubled = build_world(42, AS_OF, deals_per_week=(100, 140))
    write_target_files(plan_target_files(usual), tmp_path / "usual")
    write_target_files(plan_target_files(doubled), tmp_path / "doubled")

    assert len(doubled.invoices) > 1.8 * len(usual.invoices)
    assert hashes(tmp_path / "usual") == hashes(tmp_path / "doubled")
    assert sorted(hashes(tmp_path / "usual")) == sorted(WORKBOOKS.values())


def test_target_values(default_run):
    landing = default_run.out / "landing"
    first, second = cells(landing / WORKBOOKS[2025]), cells(landing / WORKBOOKS[2026])

    assert len(first) == len(second) == 125
    for key, months in first.items():
        base = months[0]
        assert months == [base] * 12
        assert 7000 <= base <= 13000 and base % 100 == 0
        assert second[key] == [(base * Decimal("1.05")).quantize(Decimal("0.01"), ROUND_HALF_UP)] * 12


def test_targets_round_half_up():
    # 7,400 grown three times by 5% is 8,566.425: half a cent, which half-even would round down.
    in_2028 = set()
    for seed in range(1, 6):
        first, fourth = yearly_targets(seed, 2025), yearly_targets(seed, 2028)
        in_2028 |= {fourth[key] for key, base in first.items() if base == 7400}

    assert in_2028 == {Decimal("8566.43")}


@pytest.mark.parametrize(("as_of", "years"), [(date(2026, 12, 27), 2), (date(2026, 12, 28), 3)])
def test_workbook_arrives_on_the_last_monday_of_december(as_of, years):
    plan = plan_target_files(build_world(42, as_of))

    assert [f.delivered_on for f in plan] == [date(2024, 12, 30), date(2025, 12, 29), date(2026, 12, 28)][:years]


def test_workbook_holds_no_clock(default_run):
    with ZipFile(default_run.out / "landing" / WORKBOOKS[2025]) as archive:
        names = archive.namelist()
        core = archive.read("docProps/core.xml").decode("utf-8")
        dates = {entry.date_time for entry in archive.infolist()}
        assert not any(b"\r\n" in archive.read(name) for name in names)

    assert names == sorted(names)
    assert len(dates) == 1
    assert core.count(">2000-01-01T00:00:00Z<") == 2
