"""The tables, relationships and measures that the semantic model must hold."""

import importlib.util
import json
import os
import re

import pytest

from pipeline import labels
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
    "dim_reason": dict(reason_code=STR, reason_pt=STR),
    "dim_check": dict(check_code=STR, check_pt=STR),
    "what_if_target": dict(month_start=DAY, sales_rep_code=STR, product_line_code=STR, target_amount=DEC),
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
    ("fct_crm_erp_match.reason_code", "dim_reason.reason_code"),
    ("fct_quality_check.check_code", "dim_check.check_code"),
    ("what_if_target.month_start", "dim_date.date_day"),
    ("what_if_target.sales_rep_code", "dim_sales_rep.sales_rep_code"),
    ("what_if_target.product_line_code", "dim_product_line.product_line_code"),
}

MEASURES = [
    "Gross Sales", "Discount", "Discount Rate", "Tax", "Returns", "Net Sales", "Invoiced Amount", "Valid Invoices",
    "Target", "Net Sales With Target", "Achievement", "Gap to Target", "Net Sales Without Target", "Units",
    "Average Order Value", "Average Price per Unit", "Deals Won", "Deals Lost", "Win Rate", "CRM Won Amount",
    "CRM Minus ERP", "Explained Difference", "Unexplained Difference", "Year to Date", "Same Month Last Year",
    "Growth %", "Net Sales at Close", "Change After Close", "As Of", "Chart Net Sales With Target",
    "Chart Net Sales Without Target", "Chart Target", "Selected Month", "Month State", "Rep Status", "Closing Text",
    "Result Message", "CRM Message", "Trust Message", "All Checks", "Failed Checks", "Quarantined Rows",
    "Missing Files", "Replaced Files", "What-if Target", "What-if Achievement", "Page Subtitle", "Gap Signed",
    "Last Year Text", "Growth Text", "Rep Status Color", "Without Target Text",
    "Product Net Sales", "Chart Product Net Sales", "Product Sales Color",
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
    # Every measure of the model is listed above or is one of the hidden helpers.
    helpers = {"sales zero", "crm and erp zero", "one whole month only"}
    assert set(found) == {name.casefold() for name in MEASURES} | helpers


# DAX keywords and function names that a variable must not take: Desktop refuses the measure. Not the whole language.
RESERVED_IN_DAX = set(
    """
    abs addcolumns all allexcept allselected and asc average blank boolean calculate calculatetable calendar
    ceiling column combine concatenate contains count countrows currency currentgroup date datediff datetime day define
    desc distinct distinctcount divide double earlier earliest error evaluate even exact except exp false filter filters
    find first fixed floor format generate geomean hour if ignore in index int integer intersect keepfilters last left
    len limit ln log lookup lower max measure median mid min minute mod month mround not now odd offset or order path pi
    power product quarter quotient rand rank related relationship replace return rept right rollup round row rownumber
    sample search second selectcolumns sign sqrt start status string substitute sum summarize switch table time today
    topn treatas trim true trunc union upper userelationship utcnow value values var variant weekday window year
    """.split()
)


def test_no_dax_variable_takes_a_reserved_word():
    variables = []
    for _, tree in parsed_files():
        for _, node in tree.walk():
            if node.keyword in check_references.DAX_KEYWORDS and node.expression is not None:
                tokens = [
                    match.group()
                    for match in check_references.DAX_TOKEN.finditer(node.expression)
                    if match.lastgroup != "skip"
                ]
                pairs = zip(tokens, tokens[1:], strict=False)
                variables += [(node.name, name) for var, name in pairs if var.casefold() == "var"]
    assert variables
    assert not [(measure, name) for measure, name in variables if name.casefold() in RESERVED_IN_DAX]


@pytest.mark.parametrize(("table", "names"), [("dim_reason", labels.REASONS), ("dim_check", labels.CHECKS)])
def test_typed_tables_hold_the_words_of_pipeline_labels(table, names):
    text = (SEMANTIC_MODEL / "definition" / "tables" / f"{table}.tmdl").read_text(encoding="utf-8-sig")
    rows = re.findall(r'\{"([A-Z_]+)", "([^"]+)"\}', text)
    assert rows == [(code, name["pt"]) for code, name in names.items()]


def test_official_measures_never_read_the_what_if_targets():
    (measures_table,) = [table for table in nodes("table") if table.name == "Key Measures"]
    reading = {
        node.name
        for node in measures_table.children
        if node.keyword == "measure" and re.search(r"what_if_target|\[What-if", node.expression)
    }
    assert reading == {"What-if Target", "What-if Achievement"}


def test_decimal_columns_are_fixed_decimal_in_power_query():
    # Without the type, Power Query hands over a plain number and Desktop saves the column as double.
    money_tables = 0
    for table in nodes("table"):
        decimals = {name for name, column in columns_of(table).items() if column["dataType"] == DEC}
        for partition in (node for node in table.children if node.keyword == "partition" and node.expression == "m"):
            (source,) = [node.expression for node in partition.children if node.keyword == "source"]
            typed = re.findall(r'\{"(\w+)", Currency\.Type\}|\b(\w+) = Currency\.Type\b', source)
            assert {name for pair in typed for name in pair if name} == decimals, table.name
            money_tables += bool(decimals)
    assert money_tables == len([columns for columns in COLUMNS.values() if DEC in columns.values()])


@pytest.mark.parametrize("name", ["Result Message", "CRM Message", "Trust Message"])
def test_a_page_sentence_says_sem_dados_before_anything_else_without_an_as_of_date(name):
    (measures_table,) = [table for table in nodes("table") if table.name == "Key Measures"]
    (expression,) = [node.expression for node in measures_table.children if node.name == name]
    assert re.search(r'\bRETURN\s+SWITCH\(\s*TRUE\(\),\s*ISBLANK\(\[As Of\]\), "sem dados",', expression)


def on_one_line(table, measure=None):
    """The text of a measure of Key Measures, or of a whole table file, with single spaces."""
    text = (SEMANTIC_MODEL / "definition" / "tables" / f"{table}.tmdl").read_text(encoding="utf-8-sig")
    if measure:
        (measures_table,) = [node for node in nodes("table") if node.name == table]
        (text,) = [node.expression for node in measures_table.children if node.name == measure]
    return " ".join(text.split())


MONTH_SALES = "VAR MonthSales = CALCULATE([Net Sales], REMOVEFILTERS(dim_sales_rep), REMOVEFILTERS(dim_product_line))"


def test_a_missed_target_without_a_sale_in_a_month_with_data_is_not_sem_dados():
    text = on_one_line("Key Measures", "Result Message")
    assert MONTH_SALES in text
    assert 'ISBLANK(SalesTotal) && (ISBLANK(Reached) || ISBLANK(MonthSales)), "sem dados",' in text
    assert 'ISBLANK(SalesTotal), "sem dados"' not in text


def test_the_text_measures_use_the_two_decimals_of_the_cards():
    text = on_one_line("Key Measures")
    formats = re.findall(r'FORMAT\([^"]*?, "([#0][#0,.]*%?)", "pt-BR"\)', text)
    assert formats
    assert {form for form in formats if form != "#,##0"} == {"0.00%", "#,##0.00"}, formats
    # The only whole numbers are counts of warnings.
    assert formats.count("#,##0") == 1


def test_the_sentence_knows_an_open_month_only_when_one_month_is_selected():
    text = on_one_line("Key Measures", "Result Message")
    assert 'VAR IsOpenMonth = COUNTROWS(VALUES(dim_date[month_start])) = 1 && [Month State] = "aberto"' in text
    assert 'VAR DataDate = FORMAT([As Of], "dd/MM/yyyy", "pt-BR")' in text
    assert (
        'VAR Opening = Heading & IF(IsOpenMonth, " está em ", " ficou em ") & FORMAT(Reached, "0.00%", "pt-BR") '
        '& " da meta" & IF(IsOpenMonth, " até " & DataDate) & ": "'
    ) in text


@pytest.mark.parametrize(
    "branch",
    [
        'Gap < 0, Opening & IF(IsOpenMonth, "faltam ", "faltaram ") & GapText & ".",',
        'Gap > 0, Opening & IF(IsOpenMonth, "já superou em ", "superou em ") & GapText & ".",',
        'Opening & IF(IsOpenMonth, "já bateu a meta.", "bateu a meta.") )',
    ],
    ids=["below", "above", "met"],
)
def test_the_sentence_of_an_open_month(branch):
    assert branch in on_one_line("Key Measures", "Result Message")


def test_the_sentences_of_closed_and_several_months_and_the_other_branches_stay():
    text = on_one_line("Key Measures", "Result Message")
    for words in (' ficou em ', '"faltaram "', '"superou em "', '"bateu a meta."', '"O período"', '": não há meta."'):
        assert words in text, words
    assert "Com um produto selecionado não há meta: as metas são por linha de produto." in text


def test_rep_status_is_empty_in_a_month_without_sales_of_anyone():
    text = on_one_line("Key Measures", "Rep Status")
    assert MONTH_SALES in text
    assert "IF( NOT ISCROSSFILTERED(dim_product) && NOT ISBLANK(MonthSales), SWITCH(" in text


def test_the_trust_sentence_looks_for_data_of_the_whole_month():
    text = on_one_line("Key Measures", "Trust Message")
    month = "REMOVEFILTERS(dim_date), dim_date[month_start] = SelectedMonth"
    everyone = "REMOVEFILTERS(dim_sales_rep), REMOVEFILTERS(dim_product_line), REMOVEFILTERS(dim_product)"
    assert f"VAR SalesTotal = CALCULATE( [Net Sales], {month}, {everyone} )" in text
    assert f"VAR CrmZero = CALCULATE( [CRM and ERP Zero], {month}, {everyone} )" in text
    # The amount changed after close keeps following the filters.
    assert f"VAR Change = CALCULATE([Change After Close], {month}) " in text


def test_a_filled_what_if_cell_of_a_month_outside_the_calendar_is_refused():
    text = on_one_line("what_if_target")
    days = 'Warehouse{[Schema = "marts", Item = "dim_date"]}[Data][date_day]'
    assert f"Days = List.Buffer(List.Transform({days}, Date.From))" in text
    assert (
        "not row[Cells]{At(month)}[Blank] and not List.Contains(Days, "
        "#date(Number.FromText(Year), Number.FromText(Text.End(month, 2)), 1))" in text
    )
    assert '", month " & month & " is filled, but the month is not in the calendar (dim_date)"' in text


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
