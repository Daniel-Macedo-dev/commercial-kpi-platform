"""A small model with the ordinary features that Power BI Desktop writes, planted in a copy of the project."""

from pathlib import Path

from tests.powerbi import project as p

INVOICES = r"""table plain_invoice
	lineageTag: 11111111-0000-0000-0000-000000000001

	/// Gross minus discount
	measure 'Plain sales' =
			
			VAR gross = SUM(plain_invoice[gross_amount])
			VAR discount = SUM(plain_invoice[discount_amount])
			RETURN
				gross - discount
		formatString: "R$"\ #,0.00;-"R$"\ #,0.00;"R$"\ #,0.00
		displayFolder: Sales
		lineageTag: 11111111-0000-0000-0000-000000000002

	measure 'Plain YTD' = TOTALYTD([Plain sales], plain_date[date_day])
		formatString: #,0.00

	measure LY = CALCULATE([Plain sales], SAMEPERIODLASTYEAR(plain_date[date_day]), REMOVEFILTERS(dim_product))
		formatString: #,0.00

	measure 'Plain growth %' = DIVIDE([Plain sales], [LY]) - 1
		formatString: 0.00%;-0.00%;0.00%

	measure Ranked = RANKX(ALL(dim_product[name]), [Plain sales],, DESC, Dense)
		formatString: 0

	measure Hidden = IF(ISFILTERED(dim_product) || NOT ISBLANK([LY]), BLANK(), SWITCH(TRUE(), [LY] > 0, "up", "down"))

	measure Best = VAR t = ADDCOLUMNS(VALUES(dim_product[name]), "@n", [LY]) RETURN MAXX(TOPN(1, t, [@n]), [@n])

	/// Date of the invoice
	column invoice_date
		displayFolder: Dates
		dataType: dateTime
		formatString: Short Date
		lineageTag: 11111111-0000-0000-0000-0000000000aa
		summarizeBy: none
		sourceColumn: invoice_date

		annotation SummarizationSetBy = Automatic

		annotation UnderlyingDateTimeDataType = Date

	column product_code
		dataType: string
		isHidden
		summarizeBy: none
		sourceColumn: product_code

		changedProperty = AnyThing

	column gross_amount
		dataType: decimal
		summarizeBy: none
		sourceColumn: gross_amount

		changedProperty = DataType

		annotation SummarizationSetBy = User

		annotation PBI_FormatHint = {"currencyCulture":"pt-BR"}

	column discount_amount
		dataType: decimal
		summarizeBy: none
		sourceColumn: discount_amount

	partition plain_invoice = m
		mode: import
		source =
				let
					Source = PostgreSQL.Database(Server, Database),
					Rows = Source{[Schema="marts",Item="fct_invoice_line"]}[Data],
					#"Changed Type" = Table.TransformColumnTypes(Rows, {{"invoice_date", type date}})
				in
					#"Changed Type"
"""

DATES = """table plain_date
	dataCategory: Time

	column date_day
		dataType: dateTime
		isKey
		formatString: yyyy-mm-dd
		summarizeBy: none
		sourceColumn: date_day

	column month_name
		dataType: string
		summarizeBy: none
		sourceColumn: month_name
		sortByColumn: month_number

	column month_number
		dataType: int64
		formatString: 0
		summarizeBy: none
		sourceColumn: month_number

	hierarchy Calendar

		level Month
			column: month_name

		level Day
			column: date_day

	partition plain_date = m
		mode: import
		source =
				let
					Source = PostgreSQL.Database(Server, Database),
					Rows = Source{[Schema="marts",Item="dim_date"]}[Data]
				in
					Rows
"""

WHAT_IF = """table what_if
	lineageTag: 11111111-0000-0000-0000-0000000000ac

	column target
		dataType: double
		isHidden
		summarizeBy: none
		sourceColumn: target

		changedProperty = IsHidden

	partition what_if = m
		mode: import
		source =
				let
					Source = Excel.Workbook(File.Contents(WhatIfFile), null, true),
					Sheet = Source{[Item="WhatIf",Kind="Sheet"]}[Data],
					#"Promoted Headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
					Rows = Table.UnpivotOtherColumns(#"Promoted Headers", {"sales_rep_code"}, "month", "target"),
					Checked = Table.TransformColumns(Rows, {{"target",
						each if _ is number and _ >= 0.01 then _ else error Error.Record("Bad target", "x", _),
						type number}}),
					Dates = Table.TransformColumns(Checked, {{"month",
						each Date.FromText(_ & "-01", [Format="yyyy-MM-dd", Culture="en-US"]), type date}})
				in
					Dates

	annotation PBI_NavigationStepName = Navigation

	annotation PBI_ResultType = Table
"""

CALCULATED = """table calc

	column A
		dataType: string
		isNameInferred
		summarizeBy: none
		sourceColumn: [A]

	partition calc = calculated
		mode: import
		source = DATATABLE("A", STRING, {{"x"}, {"y"}})
"""

ENTERED = """table reasons

	column c
		dataType: string
		summarizeBy: none
		sourceColumn: c

	partition reasons = m
		mode: import
		source =
				let
					Source = Table.FromRows(
						Json.Document(Binary.Decompress(
							Binary.FromText("i44FAA==", BinaryEncoding.Base64), Compression.Deflate)),
						let _t = ((type nullable text) meta [Serialized.Text = true]) in type table [c = _t]),
					#"Changed Type" = Table.TransformColumnTypes(Source,{{"c", type text}})
				in
					#"Changed Type"
"""

RELATIONSHIPS = """relationship 22222222-0000-0000-0000-000000000001
	fromColumn: plain_invoice.product_code
	toColumn: dim_product.product_code

relationship 22222222-0000-0000-0000-000000000002
	joinOnDateBehavior: datePartOnly
	fromColumn: plain_invoice.invoice_date
	toColumn: plain_date.date_day

relationship 22222222-0000-0000-0000-000000000003
	isActive: false
	crossFilteringBehavior: bothDirections
	fromColumn: plain_invoice.product_code
	toColumn: dim_product.product_code
"""

CULTURE = """cultureInfo en-US

	linguisticMetadata =
			{
				"Version": "1.0.0",
				"Language": "en-US"
			}
		contentType: json
"""

PARAMETER = """
/// Full path of the workbook
expression WhatIfFile = "" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]
	lineageTag: 11111111-0000-0000-0000-0000000000ab

	annotation PBI_ResultType = Text
"""


def plant(root: Path) -> None:
    for table, text in [
        ("plain_invoice", INVOICES),
        ("plain_date", DATES),
        ("what_if", WHAT_IF),
        ("calc", CALCULATED),
        ("reasons", ENTERED),
    ]:
        name = f"{p.MODEL}/tables/{table}.tmdl"
        assert not (root / name).exists(), f"{name} belongs to the project"
        p.write(root, name, text)
        first = "ref table dim_product\n"
        p.replace(root, f"{p.MODEL}/model.tmdl", first, f"{first}ref table {table}\n")
    p.append_relationships(root, RELATIONSHIPS)
    p.write(root, f"{p.MODEL}/cultures/en-US.tmdl", CULTURE)
    p.write(root, p.EXPRESSIONS, p.read(root, p.EXPRESSIONS) + PARAMETER)
