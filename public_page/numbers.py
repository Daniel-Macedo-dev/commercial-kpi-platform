"""Fills ``PageData`` from the published warehouse (schema ``marts``) and, for the fault table only, the truth file."""

import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from pipeline.labels import REASONS
from pipeline.measures import last_closed_month, measures, published_as_of
from pipeline.publish import schema_exists
from public_page.data import FaultRow, PageData, ReasonRow

# F8 is retired.
FAULTS = tuple(f"F{number}" for number in range(1, 15) if number != 8)
FIGURES = (
    "net_sales",
    "target",
    "achievement",
    "net_sales_without_target",
    "crm_won_amount",
    "invoiced_amount",
    "crm_minus_erp",
    "explained_difference",
    "unexplained_difference",
)
# The keys of each report, in the order of its subject.
REPORT_KEYS = {
    "MISSING_FILE": ("contract", "period"),
    "FILE_REPLACED": ("contract", "period"),
    "FILE_REJECTED": ("contract", "period"),
    "OLD_ENCODING": ("contract", "period"),
    "QUARANTINED_ROWS": ("contract", "period"),
    "EXTRA_COLUMN": ("contract", "period", "column"),
    "DUPLICATE_LINES": ("contract", "period", "invoice_number", "line_number"),
    "RETURN_WITHOUT_INVOICE": ("return_number", "line_number"),
    "SHARED_TAX_ID": ("tax_id",),
    "INFERRED_CUSTOMER": ("tax_id",),
    "NO_TAX_ID": ("account_id",),
    "NO_TARGET": ("month", "sales_rep_code", "product_line_code"),
    "UNEXPLAINED_DIFFERENCE": ("month",),
    "INVOICE_CANCELLED": ("month", "opportunity_id"),
    "NOT_INVOICED": ("month", "opportunity_id"),
    "PARTIAL_INVOICE": ("month", "opportunity_id"),
    "AMOUNT_DIFFERS": ("month", "opportunity_id"),
    "TIMING": ("month", "opportunity_id", "invoice_number"),
    "NO_DEAL": ("month", "invoice_number"),
}
# A total of the truth file with none of these has no sale: it is there for a target or a cancelled invoice.
SALES_FIELDS = ("gross_sales", "discounts", "taxes", "returns", "units")


class Stop(Exception):
    """The page cannot be made, with the message for the reader."""


@dataclass(frozen=True)
class Truth:
    """What the fault table needs from the truth file."""

    as_of: date
    planted: list[tuple[str, set[tuple[str, str]]]]  # the fault and (code, subject) of its reports, per entry
    net_sales: dict[date, Decimal]  # by first day of month, for the months with sales


def _report(code: str, values: dict) -> tuple[str, str]:
    """A report as (code, subject), which is how the truth and the warehouse are compared."""
    return code, "|".join(str(values[key]) for key in REPORT_KEYS[code])


def read_truth(path: Path) -> Truth:
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
        planted = []
        for entry in content["planted"]:
            if entry["fault"] not in FAULTS:
                raise ValueError(f"unknown fault {entry['fault']!r}")
            planted.append((entry["fault"], {_report(report["code"], report) for report in entry["reports"]}))
        net_sales = defaultdict(Decimal)
        for total in content["totals"]:
            if any(Decimal(total[name]) for name in SALES_FIELDS):
                net_sales[date.fromisoformat(f"{total['month']}-01")] += Decimal(total["net_sales"])
        return Truth(date.fromisoformat(content["as_of"]), planted, dict(net_sales))
    except OSError as error:
        raise Stop(f"Cannot read the truth file {path}: {error.strerror or error}") from None
    except (ValueError, KeyError, TypeError, ArithmeticError) as error:
        raise Stop(f"The truth file {path} is not in the expected format: {error!r}") from None


def page_data(connection, truth: Truth) -> PageData:
    """The data of the page; ``Stop`` when nothing is published or the truth is about another date."""
    as_of = published_as_of(connection) if schema_exists(connection, "marts") else None
    if as_of is None:
        raise Stop("Nothing is published in this database: run the pipeline first (python -m pipeline).")
    if truth.as_of != as_of:
        raise Stop(f"The truth file is as of {truth.as_of}, but the published data is as of {as_of}.")

    month = last_closed_month(connection)
    figures, reasons = {}, []
    if month is not None:
        [of_month] = measures(connection, [month])
        figures = {code: of_month[code] for code in FIGURES}
        reasons = _reasons(connection, month)
    return PageData(as_of, month, figures, reasons, _faults(connection, truth))


def _reasons(connection, month: date) -> list[ReasonRow]:
    rows = connection.execute(
        "select reason_code, sum(difference_amount) from marts.fct_crm_erp_match "
        "where month_start = %s and reason_code <> 'MATCHED' group by reason_code",
        [month],
    ).fetchall()
    order = list(REASONS)
    return [ReasonRow(code, amount) for code, amount in sorted(rows, key=lambda row: order.index(row[0]))]


def _found_reports(connection) -> set[tuple[str, str]]:
    """The failed checks of the last published run and every difference between CRM and ERP."""
    checks = connection.execute(
        "select check_code, subject from marts.fct_quality_check where status = 'fail' "
        "and run_id = (select max(run_id) from ops.run where status = 'published')"
    ).fetchall()
    differences = connection.execute(
        "select reason_code, to_char(month_start, 'YYYY-MM'), opportunity_id, invoice_number "
        "from marts.fct_crm_erp_match where reason_code <> 'MATCHED'"
    ).fetchall()
    names = ("month", "opportunity_id", "invoice_number")
    return set(checks) | {_report(code, dict(zip(names, keys, strict=True))) for code, *keys in differences}


def _same_net_sales(connection, truth: Truth) -> bool:
    """Whether the net sales of every month equal the truth, to the cent, with sales in the same months."""
    months = {month for (month,) in connection.execute("select distinct month_start from marts.dim_date")}
    published = {
        group["month"]: group["net_sales"]
        for group in measures(connection, months | set(truth.net_sales), group_by=("month",))
        if group["net_sales"] is not None
    }
    return published == truth.net_sales


def _faults(connection, truth: Truth) -> list[FaultRow]:
    found = _found_reports(connection)
    same_numbers = _same_net_sales(connection, truth)
    rows = []
    for fault in FAULTS:
        entries = [reports for name, reports in truth.planted if name == fault]
        expected = set().union(*entries)
        met = len(expected & found)
        if not entries:
            result = "not_planted"
        elif expected:
            result = "found" if met == len(expected) else "not_found"
        else:
            # Nothing has to be reported: the proof is that the numbers are still the true ones.
            result = "same_numbers" if same_numbers else "different_numbers"
        rows.append(FaultRow(fault, len(entries), len(expected), met, result))
    return rows
