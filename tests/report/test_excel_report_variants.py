"""`python -m report` on builds of its own: no closed month, recorded checks, a rep with a target and no sale."""

from datetime import date, datetime
from decimal import Decimal

import openpyxl
import pytest

from pipeline import checks
from pipeline.labels import CHECKS, SEVERITIES, STATUSES
from tests.conftest import WORKED_EXAMPLE_AS_OF, require_test_database
from tests.report.test_excel_report import cents, rows, run_report, summary

pytestmark = pytest.mark.db


@pytest.fixture
def publish_worked_example(request, tmp_path):
    """Build and publish the worked example for a date, after `change` had its say on the landing folder."""
    require_test_database(request, "publish_worked_example")

    from pipeline import db
    from pipeline.files import finish_run
    from tests.warehouse.conftest import drop_schemas
    from tests.warehouse.helpers import build_as_of, load_worked_example
    from tests.worked_example_files import write_landing

    with db.connect(autocommit=True) as connection:

        def publish(as_of, change=lambda landing: None):
            landing = write_landing(tmp_path / "landing")
            change(landing)
            drop_schemas(connection)
            load_worked_example(connection, landing, as_of)
            build_as_of(as_of)
            [run_id] = connection.execute("select run_id from ops.run where status = 'running'").fetchone()
            finish_run(connection, run_id, "published")
            return connection, run_id

        yield publish
        drop_schemas(connection)


def test_without_a_closed_month_the_file_is_still_written(publish_worked_example, tmp_path):
    # March closes at the end of 10 April.
    publish_worked_example(date(2026, 4, 10))

    book = run_report(tmp_path / "report")

    assert book["Resumo"]["B3"].value == "ainda não há mês fechado"
    cells = summary(book)
    assert [cells[name] for name in ("Meta", "Atingimento", "Diferença para a meta")] == ["sem meta"] * 3
    assert {value for name, value in cells.items() if name not in ("Meta", "Atingimento", "Diferença para a meta")} == {
        "sem dado"
    }
    for name in ("Vendedores", "CRM x ERP"):
        assert book[name]["A5"].value == "nenhum"


def test_every_check_of_the_last_run_is_there(publish_worked_example, tmp_path):
    connection, run_id = publish_worked_example(WORKED_EXAMPLE_AS_OF)
    # The build of the test records no check; these are written as the pipeline writes them.
    checks.write(connection, run_id, "ROW_BALANCE", [])
    checks.write(connection, run_id, "NO_TARGET", [("2026-03|R23|CLINICAL_PRODUCTS", 1, None)])
    checks.write(connection, run_id, "MISSING_FILE", [("erp_returns|2026-W02", 1, None)])

    lines = rows(run_report(tmp_path / "report")["Verificações"])

    assert [(row["Verificação"], row["Item"], row["Severidade"], row["Situação"]) for row in lines] == [
        (CHECKS["MISSING_FILE"]["pt"], "erp_returns|2026-W02", SEVERITIES["warn"]["pt"], STATUSES["fail"]["pt"]),
        (CHECKS["NO_TARGET"]["pt"], "2026-03|R23|CLINICAL_PRODUCTS", SEVERITIES["warn"]["pt"], STATUSES["fail"]["pt"]),
        (CHECKS["ROW_BALANCE"]["pt"], "all", SEVERITIES["block"]["pt"], STATUSES["pass"]["pt"]),
    ]


def add_april_target_for_r23(landing):
    """R23 sells nothing in April; the line is added to every version of the 2026 targets."""
    paths = list(landing.glob("targets/*/targets_2026_v*.xlsx"))
    assert paths
    for path in paths:
        workbook = openpyxl.load_workbook(path)
        sheet = workbook["Targets"]
        titles = [cell.value for cell in sheet[1]]
        line = dict.fromkeys(titles)
        line |= {titles[0]: "R23", titles[1]: "CLINICAL_PRODUCTS", "2026-04": 500}
        sheet.append(list(line.values()))
        workbook.save(path)


def test_a_rep_with_a_target_and_no_sale_is_listed_with_zeros(publish_worked_example, tmp_path):
    # April closes at the end of 10 May.
    publish_worked_example(date(2026, 5, 11), add_april_target_for_r23)

    book = run_report(tmp_path / "report")

    assert book["Resumo"]["B3"].value == datetime(2026, 4, 1)
    idle = {row["Código"]: row for row in rows(book["Vendedores"])}["R23"]
    assert idle["Venda líquida com meta"] == idle["Venda líquida sem meta"] == idle["Atingimento"] == 0
    assert cents(idle["Meta"]) == Decimal("500.00")
    assert cents(idle["Diferença para a meta"]) == Decimal("-500.00")
