"""The tables, relationships and measures that the semantic model must hold."""

import importlib.util
import json
import os
import re

from tests.powerbi import project as p

spec = importlib.util.spec_from_file_location("check_references", p.REPOSITORY / "powerbi" / "check_references.py")
check_references = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_references)

SEMANTIC_MODEL = p.REPOSITORY / "powerbi" / "commercial-kpi.SemanticModel"

STR, INT, DEC, DAY, BOOL = "string", "int64", "decimal", "dateTime", "boolean"
# The marts tables of the warehouse (without dim_customer), plus the month label of the report.
COLUMNS = {
    "dim_date": dict(date_day=DAY, month_start=DAY, month_number=INT, quarter=INT, year=INT, month_is_closed=BOOL,
                     closes_on=DAY, month_label=STR),
    "dim_product_line": dict(product_line_code=STR, name_en=STR, name_pt=STR),
    "dim_product": dict(product_code=STR, name=STR, product_line_code=STR),
    "dim_sales_rep": dict(sales_rep_code=STR, name=STR, region_code=STR, region_en=STR, region_pt=STR,
                          channel_code=STR, channel_en=STR, channel_pt=STR),
    "fct_invoice_line": dict(invoice_number=STR, line_number=INT, invoice_date=DAY, customer_key=STR, product_code=STR,
                             product_line_code=STR, sales_rep_code=STR, units=INT, unit_price=DEC, gross_amount=DEC,
                             discount_amount=DEC, tax_amount=DEC, status=STR, cancelled_on=DAY, deal_ref=STR,
                             received_on=DAY, file_version=INT),
    "fct_return_line": dict(return_number=STR, line_number=INT, posted_on=DAY, customer_key=STR, product_code=STR,
                            product_line_code=STR, sales_rep_code=STR, units=INT, gross_amount=DEC,
                            discount_amount=DEC, tax_amount=DEC, net_amount=DEC, invoice_number=STR,
                            invoice_found=BOOL),
    "fct_opportunity": dict(opportunity_id=STR, customer_key=STR, sales_rep_code=STR, stage=STR, created_on=DAY,
                            closed_on=DAY, amount=DEC),
    "fct_target_month": dict(month_start=DAY, sales_rep_code=STR, product_line_code=STR, target_amount=DEC),
    "fct_crm_erp_match": dict(match_key=STR, month_start=DAY, opportunity_id=STR, invoice_number=STR,
                              sales_rep_code=STR, reason_code=STR, difference_amount=DEC, is_explained=BOOL),
    "fct_month_close": dict(month_start=DAY, closes_on=DAY, is_closed=BOOL, net_sales_at_close=DEC,
                            net_sales_now=DEC, change_after_close=DEC),
    "fct_quality_check": dict(run_id=INT, check_code=STR, subject=STR, severity=STR, expected=DEC, found=DEC,
                              status=STR, detail=STR, run_status=STR, as_of=DAY, started_at=DAY, is_latest_run=BOOL),
}
OTHER_TABLES = {"Chart Month": dict(month_start=DAY, month_label=STR), "Key Measures": dict(placeholder=STR)}

# (many side, one side)
RELATIONSHIPS = {
    ("fct_invoice_line.invoice_date", "dim_date.date_day"),
    ("fct_return_line.posted_on", "dim_date.date_day"),
    ("fct_opportunity.closed_on", "dim_date.date_day"),
    ("fct_target_month.month_start", "dim_date.date_day"),
    ("fct_crm_erp_match.month_start", "dim_date.date_day"),
    ("fct_month_close.month_start", "dim_date.date_day"),
    ("fct_invoice_line.sales_rep_code", "dim_sales_rep.sales_rep_code"),
    ("fct_return_line.sales_rep_code", "dim_sales_rep.sales_rep_code"),
    ("fct_target_month.sales_rep_code", "dim_sales_rep.sales_rep_code"),
    ("fct_opportunity.sales_rep_code", "dim_sales_rep.sales_rep_code"),
    ("fct_crm_erp_match.sales_rep_code", "dim_sales_rep.sales_rep_code"),
    ("fct_invoice_line.product_code", "dim_product.product_code"),
    ("fct_return_line.product_code", "dim_product.product_code"),
    ("fct_invoice_line.product_line_code", "dim_product_line.product_line_code"),
    ("fct_return_line.product_line_code", "dim_product_line.product_line_code"),
    ("fct_target_month.product_line_code", "dim_product_line.product_line_code"),
}

MEASURES = [
    "Gross Sales", "Discount", "Discount Rate", "Tax", "Returns", "Net Sales", "Invoiced Amount", "Valid Invoices",
    "Target", "Net Sales With Target", "Achievement", "Gap to Target", "Net Sales Without Target", "Units",
    "Average Order Value", "Average Price per Unit", "Deals Won", "Deals Lost", "Win Rate", "CRM Won Amount",
    "CRM Minus ERP", "Explained Difference", "Unexplained Difference", "Year to Date", "Same Month Last Year",
    "Growth %", "Net Sales at Close", "Change After Close", "As Of", "Chart Net Sales With Target",
    "Chart Net Sales Without Target", "Chart Target",
]  # fmt: skip


def parsed_files():
    """Each TMDL file of the model, as (its lines, its tree)."""
    for path in sorted(SEMANTIC_MODEL.glob("definition/**/*.tmdl")):
        text = path.read_text(encoding="utf-8-sig")
        problems = []
        tree = check_references.parse_tmdl(text, problems.append)
        assert not problems, (path.name, problems)
        yield text.split("\n"), tree


def nodes(keyword):
    return [node for _, tree in parsed_files() for node in tree.children if node.keyword == keyword]


def properties(node):
    return {child.keyword: child.value for child in node.children}


def columns_of(table):
    return {child.name: properties(child) for child in table.children if child.keyword == "column"}


def test_tables_columns_and_types():
    found = {table.name: {name: c["dataType"] for name, c in columns_of(table).items()} for table in nodes("table")}
    assert found == COLUMNS | OTHER_TABLES


def test_no_table_has_the_reserved_name_measures():
    # Power BI Desktop refuses to open a project with a table of this name.
    names = [table.name for table in nodes("table")]
    assert names
    assert not [name for name in names if name.strip().casefold() == "measures"]


def test_relationships_are_the_listed_ones_one_to_many_in_one_direction():
    found = []
    for node in nodes("relationship"):
        written = properties(node)
        # No cardinality, cross filtering or isActive: the defaults are many to one, one direction, active.
        assert set(written) == {"fromColumn", "toColumn"}, node.name
        found.append((written["fromColumn"], written["toColumn"]))
    assert len(found) == len(RELATIONSHIPS)
    assert set(found) == RELATIONSHIPS


def test_date_table_keys_and_no_implicit_measures():
    tables = {table.name: table for table in nodes("table")}
    assert properties(tables["dim_date"])["dataCategory"] == "Time"
    assert "isKey" in columns_of(tables["dim_date"])["date_day"]
    for name, table in tables.items():
        for column, written in columns_of(table).items():
            assert written["summarizeBy"] == "none", (name, column)
    for side in {side for pair in RELATIONSHIPS for side in pair}:
        table, column = side.split(".")
        assert "isHidden" in columns_of(tables[table])[column], side
    (model,) = nodes("model")
    assert "discourageImplicitMeasures" in properties(model)


def test_each_measure_exists_once_with_format_description_and_folder():
    found = {}
    for lines, tree in parsed_files():
        for table in tree.children:
            for node in table.children:
                if node.keyword == "measure":
                    described = lines[node.line - 2].strip().startswith("///")
                    found.setdefault(node.name.casefold(), []).append((table.name, properties(node), described))
    for name in MEASURES:
        assert len(found.get(name.casefold(), [])) == 1, name
        ((table, written, described),) = found[name.casefold()]
        assert table == "Key Measures", name
        assert written.get("formatString"), name
        assert written.get("displayFolder"), name
        assert described, name
    ((table, written, _),) = found["products"]
    assert table == "dim_product"
    assert written.get("formatString")


def test_desktop_does_not_add_relationships():
    settings = json.loads((SEMANTIC_MODEL / ".pbi" / "editorSettings.json").read_text(encoding="utf-8-sig"))
    assert settings["autodetectRelationships"] is False
    assert settings["relationshipImportEnabled"] is False


def test_no_file_of_the_model_holds_a_user_folder_or_a_computer_name():
    computer = os.environ.get("COMPUTERNAME", "").casefold()
    for path in SEMANTIC_MODEL.rglob("*"):
        if not path.is_file() or path.name in ("localSettings.json", "cache.abf"):  # ignored by Git
            continue
        text = check_references.URL.sub("", path.read_text(encoding="utf-8-sig"))
        assert not check_references.LOCAL_PATH.search(text), path.name
        assert not re.search(r"\b(?:DESKTOP|LAPTOP)-[A-Z0-9]{5,}", text, re.IGNORECASE), path.name
        assert len(computer) < 5 or computer not in text.casefold(), path.name
