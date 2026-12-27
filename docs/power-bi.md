# Power BI checks

A pull request that breaks the Power BI project under `powerbi/` fails without Power BI Desktop.
The workflow `.github/workflows/powerbi.yml` runs on every pull request and on every push to `main`.

## How to run

On Windows, with Python 3.12 and Node.js (for `npx`):

```
python powerbi/check.py
```

It runs the three checks below, reports each one and exits with code 1 if any of them fails.
`--root <folder>` checks the `powerbi/` folder of another folder, for example a copy.
The first run downloads the tools from GitHub and npm; Tabular Editor is kept in `build/tools/`, which Git ignores.

`pytest tests/powerbi` tests the checks. The tests that plant errors and run the two tools are skipped unless
`KPI_POWERBI_TOOLS=1`, which the workflow sets.

## What is checked

| Error | Found by |
|---|---|
| A report file that does not parse, a listed page that is missing, a report that breaks the PBIR schemas | Report validator |
| A model file that does not parse, a relationship to a column that does not exist, a model rule of severity 3 | Tabular Editor |
| A visual, filter, sort or conditional format that uses a table, column, measure or hierarchy that does not exist | `check_references.py` |
| A measure, calculated column, relationship or sort-by column that uses one that does not exist | `check_references.py` |
| A missing or extra page | `check_references.py` |
| A local path, a server other than `127.0.0.1`, a password | `check_references.py` |
| A `.pbix`, `cache.abf` or `localSettings.json` in Git | `check_references.py` |

### Report validator

[`@microsoft/powerbi-report-authoring-cli`](https://www.npmjs.com/package/@microsoft/powerbi-report-authoring-cli)
0.5.0, `validate`. It must report 0 errors. One warning is accepted: `PBIR_SCHEMA_UNREACHABLE` for
`report/3.5.0`, because Power BI Desktop writes that version and the address of its schema answers 404.
Any other warning fails, and so does output whose summary cannot be read.

### Tabular Editor

[Tabular Editor](https://github.com/TabularEditor/TabularEditor) 2.29.0 portable. The SHA-256 of the zip is
verified before every use. It opens the TMDL definition of the model and applies `powerbi/model_rules.json`.
A rule of severity 3 stops the build; rules of severity 1 and 2 are only shown.

### check_references.py

Python standard library only. The pages the report must have are listed by their displayed name in
`EXPECTED_PAGES`, in the script: adding, renaming or removing a page means changing that list.

A form the script does not understand is reported as a problem, never skipped. This includes report-level
measures, visual calculations and TMDL objects with expressions it does not read. If Power BI Desktop starts
writing one of them, the script has to learn it.

A password is a fixed, non-empty text given to a name that holds `password`, `passwd` or `pwd`: a parameter such
as `DbPassword`, an annotation, a JSON key such as `userPassword` (also in JSON written inside a text), a Power
Query record field or step, or a `name=value` or `name: value` pair inside a text, such as a connection string.
A password inside an address (`://user:password@`) is refused too. A name alone is not a password, and neither is
`""`, `null`, `false`, nothing, or an expression that computes the value; for a measure or calculated column, a
number is not one either. In a `///` description and in a `.md` file only `name=value` is read. A `.xlsx`
file is opened and its XML parts get the local path, server and password checks. A damaged workbook, a part
that is not XML or an image, and any other binary file are reported.

In Power Query (M), the script accepts the standard library that reaches no data (`Table`, `List`, `Text`,
`Date`, `Number` and the like), the file readers, and the connectors whose server it reads (`*.Database`,
`*.DataSource`, `*.Query` and the like). Any other `Namespace.Function`, `Value.NativeQuery` and `#shared` are
reported as something the check cannot vouch for. A new one that is safe has to be added to the script.

## Model rules

`powerbi/model_rules.json` is a selection of
[`BestPracticeRules/BPARules.json`](https://github.com/microsoft/Analysis-Services/blob/50e8ce5028dd7046e73974ec69cb79af225e41b0/BestPracticeRules/BPARules.json)
from Microsoft's repository `microsoft/Analysis-Services`, commit `50e8ce5028dd7046e73974ec69cb79af225e41b0`,
under the MIT licence, Copyright (c) 2016 Microsoft. The rule objects are unchanged.

### Rules left out

| Rule | Reason |
|---|---|
| `FIRST_LETTER_OF_OBJECTS_MUST_BE_CAPITALIZED` | Names in the data are in lower case, such as `dim_product` |
| `RELATIONSHIP_COLUMNS_SHOULD_BE_OF_INTEGER_DATA_TYPE` | The keys of the warehouse are text |
| `PERCENTAGE_FORMATTING` | It asks for 1 decimal; this project shows percentages with 2 |

### MIT licence of the rules

> MIT License
>
> Copyright (c) 2016 Microsoft
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
> documentation files (the "Software"), to deal in the Software without restriction, including without
> limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the
> Software, and to permit persons to whom the Software is furnished to do so, subject to the following
> conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions
> of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED
> TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL
> THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF
> CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
> DEALINGS IN THE SOFTWARE.

## Map of the model

The model imports the `marts` tables of the [warehouse](warehouse.md), with the same names. It does not import
`dim_customer`. It is written as TMDL under `powerbi/commercial-kpi.SemanticModel/`.

| Table | Content |
|---|---|
| `dim_date` | The date table. `month_label` names the last closed month "Último mês fechado", the others as `fev/2026` |
| `dim_product_line`, `dim_product`, `dim_sales_rep` | The other dimensions |
| `fct_invoice_line`, `fct_return_line`, `fct_target_month`, `fct_opportunity`, `fct_crm_erp_match`, `fct_month_close` | The facts |
| `fct_quality_check` | Only the rows of the last run and of the last published run |
| `Chart Month` | One row per month, for the axis of the monthly chart. No relationship |
| `Key Measures` | Every business measure. `Products` stays on `dim_product` |

Relationships are one to many and filter in one direction:

| Dimension | Filters |
|---|---|
| `dim_date` | `fct_invoice_line` (invoice date), `fct_return_line` (posting date), `fct_opportunity` (closing date), `fct_target_month`, `fct_crm_erp_match`, `fct_month_close` (month) |
| `dim_sales_rep` | invoices, returns, targets, deals, comparison rows |
| `dim_product` | invoices, returns |
| `dim_product_line` | invoices, returns, targets |

There is no relationship between `dim_product` and `dim_product_line`, and Desktop is set not to detect or import
relationships.

| Measure folder | Measures |
|---|---|
| Sales | Gross Sales, Discount, Discount Rate, Tax, Returns, Net Sales, Invoiced Amount, Valid Invoices, Units, Average Order Value, Average Price per Unit |
| Targets | Target, Net Sales With Target, Achievement, Gap to Target, Net Sales Without Target |
| CRM and ERP | Deals Won, Deals Lost, Win Rate, CRM Won Amount, CRM Minus ERP, Explained Difference, Unexplained Difference |
| Time | Year to Date, Same Month Last Year, Growth % |
| Month close | Net Sales at Close, Change After Close |
| Monthly chart | Chart Net Sales With Target, Chart Net Sales Without Target, Chart Target |
| Run | As Of |

- Targets are set per month, rep and product line, so a selection of some days of a month compares with the target
  of the whole month. A filter on a product empties the target measures.
- The three time measures use the last selected month that is not after the month of As Of. The idea of writing
  them with explicit date filters comes from
  [Standard time-related calculations](https://www.daxpatterns.com/standard-time-related-calculations/)
  of DAX Patterns; no code was copied.
- The chart measures show the 12 months of `Chart Month` that end in that same month.
