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
| A missing or extra page, pages out of order, a report that does not open on page 1 | `check_references.py` |
| A local path, a server other than `127.0.0.1`, a password | `check_references.py` |
| A `.pbix` other than `powerbi/download/commercial-kpi.pbix`, `cache.abf` or `localSettings.json` in Git | `check_references.py` |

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

Python standard library only. The pages the report must have are listed by their displayed name, in their order, in
`EXPECTED_PAGES`, in the script: adding, renaming, moving or removing a page means changing that list.

The one `.pbix` that Git may hold is `powerbi/download/commercial-kpi.pbix`, the report to download with its data (see
[its README](../powerbi/download/README.md)). It is saved by hand in Power BI Desktop, and the script does not read
inside it.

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

## Open the model in Power BI Desktop

From a clean clone:

1. Start the database with `docker compose up -d --wait` and run the pipeline as in
   [running locally](running-locally.md).
2. Open `powerbi/commercial-kpi.pbip` and refresh. When Desktop asks for the database credentials, sign in with the
   local throwaway user `kpi` and the password given in [running locally](running-locally.md).
3. The what-if targets are optional. To load them, set the parameter `WhatIfWorkbook` (Transform data, Edit
   parameters) to the full path of `powerbi/what_if_targets.xlsx` or of a copy of it, and refresh. Desktop may ask
   for access to the file. When it asks for privacy levels, choose Organizational for both the workbook's drive and
   the database server. Do not save that path into the project: the value in Git is empty.

Every run that the pipeline publishes has check rows, and the "as of" date of the model comes from them. A database
filled by hand without them shows an empty selected month and empty month measures, and the three page sentences
(result, CRM and trust) say "sem dados". The comparison with SQL below then checks those sentences too.

### The what-if workbook

Sheet `WhatIf`, with the text headers `sales_rep_code`, `product_line_code` and the 12 months of one year
(`2026-01` to `2026-12`). An empty cell is no target and a completely empty row is skipped. The refresh stops with a
message for a cell that is neither empty nor a number of at least 0.01, an unknown rep or product line, a missing,
repeated or unexpected column, or a repeated rep and product line. It also stops for a filled cell whose month is not
in the calendar of the model (`dim_date`, which starts in November 2024 and ends with the year of the data); an empty
cell of such a month is fine. The sample is written by `python tests/powerbi/make_what_if_workbook.py`: every official
2026 target of the simulated data, from the latest version of the target workbook, raised by 10%. A rep and product
line without a target keeps its cells empty.

The codes in a what-if workbook must exist in the loaded data. The sample workbook fits the simulated data. With
other data an unknown code stops the refresh, so leave the parameter empty.

## Compare DAX with SQL

1. Run `powerbi/checks.dax` in the DAX query view and save the whole result as a CSV file outside the repository.
2. With the same database running:

```
python -m tests.powerbi.sql_checks report --dax <csv> --dataset worked_example --workbook none
```

It writes `powerbi/checks.md` and exits with code 1 on any difference: amounts to the cent, ratios to 4 decimals,
empty where empty. `--dataset simulated` leaves `expected.json` out, `--append` adds a second section to the file, and
`sql --out <csv> --dataset <name>` writes the SQL side alone. The texts of the pages have no SQL side and are only
listed.

Without `--workbook`, the command expects Desktop to have read the sample workbook. Give `--workbook <path>` for
another one, or `--workbook none` when the parameter was empty. `--label <text>` adds a text to the section heading,
to tell several runs of one dataset apart.

## The report

The report has three pages of 1920 x 1080 and opens on the first:

1. "Resultado contra a meta"
2. "CRM contra ERP"
3. "Posso confiar neste mês?"

Each page has, from the top: the page name with the month, "aberto" or "fechado" and the date of the data; the month
slicer; one sentence; one card visual; the body of the page; and a note that the data is fictitious. The month slicer
is in the same place on the three pages, is synchronised between them and opens on the last closed month. Every number,
sentence and state is a measure of the model. The text measures write percentages and amounts with two decimals, as
the cards do, and short amounts with "Mi" and "Mil". Every negative number has the same minus sign, "−" (U+2212): the
format strings of the measures and the sentences write it. In the three tables, the headers of the number columns are
aligned to the right, like their values.

### What Desktop takes from its own language

The report's format locale is pt-BR, so numbers have comma decimals in Power BI Desktop in any language. The units of
a short number and the word for "all" follow the language of Desktop: "Mi", "Mil" and "Todos" in Portuguese, "M", "K"
and "All" in English. The sentences are written by measures and stay the same.

### Resultado contra a meta

Beside the month there is a product slicer, for this page only. The cards hold five numbers and their comparisons.
Below them are sales and target by month, by region and by channel, and a table of sales reps.

The table has the columns Vendedor, Vendas, Com meta, Meta, Atingimento, Diferença and Situação. Vendas is all the net
sales of the rep. Atingimento is Com meta divided by Meta, and Diferença is Com meta minus Meta. The largest shortfall
comes first and the title says so; with a product selected there is no gap, the title is "Vendedores, vendas do
produto" and the reps come in the order of their sales, the largest first. The columns that are empty then stay.

A click on a region, a channel or a sales rep filters the card, the other charts and the table; it does not highlight
them.

With one open month selected, the sentence says where the month stands up to the date of the data, for example
"Dezembro está em 63,78% da meta até 21/12/2026: faltam R$ 443.815,17.", or "já superou em" or "já bateu a meta".
For a closed month or several months it says "ficou em", with "faltaram", "superou em" or "bateu a meta".

With exactly one region, channel or sales rep selected, the sentence starts with that name, as in "Centro-Oeste ·
Novembro ficou em ...". Selections of more than one of these kinds are joined, in that order: region, channel, sales
rep. Two regions, two channels or two reps add no name.

### CRM contra ERP

The sentence says by how much the CRM and the ERP differ and how much of it has no explanation. The cards show the
amount won in the CRM, the amount invoiced in the ERP, the difference with its explained and unexplained parts, and the
won deals as a share of the closed ones.

Below them, a bar chart has the difference of each reason, with its name in Portuguese and its value in full, with
cents. The unexplained
difference is the last bar and is amber; the explained reasons are teal. A positive difference is not red. Rows that
match, with a difference of 0.00, stay out. Beside the chart, a list shows the reason, deal, invoice, sales rep and
amount of each row, the largest amount first.

A click on a bar filters the list. No click on the chart or the list changes the cards or the sentence, so the page
never shows two totals.

### Posso confiar neste mês?

The sentence says how far the month can be trusted. The cards show:

- whether the month is open or closed, and the day it closes;
- net sales now, at close and the change since then, with its sign; an open month shows "mês aberto" in place of the
  value at close;
- the warnings of the last run, out of how many results, and the blocking failures;
- the rows in quarantine in the last run;
- the files missing or replaced in the last run.

The last three are of the last run, not of the selected month, and their labels say so. A failed check that would block
the publication never reaches a published run, so there the failures are warnings, and the page calls them "avisos".

Below the cards, a table holds every result of the last run: the failed ones first, then blocking before warning. Each
has an icon and a word, "✖ Falhou" or "✔ Passou". Passed is teal, a warning amber and a blocking failure red. A check
with nothing to report shows a dash in place of the file or key. This table has no total row; the two other tables keep
theirs. A click on the table changes neither the cards nor the sentence.

### Colours

The look comes from the Fluent 2 base theme and a small theme of the project,
`commercial-kpi.Report/StaticResources/RegisteredResources/CommercialKpi-7c1e4a92.json`. It holds text sizes and the
colours, and no visual sets either one, except where a measure gives a colour by rule: the status word of the rep
table, the bars of the reasons and the result of a check.

| Colour | Meaning |
|---|---|
| `#2563EB` blue | Net sales with a target |
| `#0284C7` light blue | Sales of the filtered product in the charts |
| `#B45309` amber | Sales without a target; unexplained difference; warning (`neutral`) |
| `#64748B` grey | Target, last year |
| `#0F766E` teal | On target, explained difference, passed check (`good`) |
| `#B91C1C` red | Below target, blocking failure (`bad`) |

## Map of the model

The model imports the `marts` tables of the [warehouse](warehouse.md), with the same names. It does not import
`dim_customer`. It is written as TMDL under `powerbi/commercial-kpi.SemanticModel/`.

| Table | Content |
|---|---|
| `dim_date` | The date table. `month_label` names the last closed month "Último mês fechado", the others as `fev/2026` |
| `dim_product_line`, `dim_product`, `dim_sales_rep` | The other dimensions |
| `dim_reason`, `dim_check` | The Portuguese words of the difference reasons and of the checks, typed in the model |
| `what_if_target` | The targets of the what-if workbook; empty without the parameter |
| `fct_invoice_line`, `fct_return_line`, `fct_target_month`, `fct_opportunity`, `fct_crm_erp_match`, `fct_month_close` | The facts |
| `fct_quality_check` | Only the rows of the last run and of the last published run |
| `Chart Month` | One row per month, for the axis of the monthly chart. No relationship |
| `Key Measures` | Every measure |

Relationships are one to many and filter in one direction:

| Dimension | Filters |
|---|---|
| `dim_date` | `fct_invoice_line` (invoice date), `fct_return_line` (posting date), `fct_opportunity` (closing date), `fct_target_month`, `what_if_target`, `fct_crm_erp_match`, `fct_month_close` (month) |
| `dim_sales_rep` | invoices, returns, targets, what-if targets, deals, comparison rows |
| `dim_product` | invoices, returns |
| `dim_product_line` | invoices, returns, targets, what-if targets |
| `dim_reason` | comparison rows |
| `dim_check` | checks |

`fct_opportunity` holds only the deals with a closing date.

There is no relationship between `dim_product` and `dim_product_line`, and Desktop is set not to detect or import
relationships.

| Measure folder | Measures |
|---|---|
| Sales | Gross Sales, Discount, Discount Rate, Tax, Returns, Net Sales, Invoiced Amount, Valid Invoices, Units, Average Order Value, Average Price per Unit, Product Net Sales |
| Targets | Target, Net Sales With Target, Achievement, Gap to Target, Gap Signed, Net Sales Without Target |
| CRM and ERP | Deals Won, Deals Lost, Deals Closed, Win Rate, CRM Won Amount, CRM Minus ERP, Explained Difference, Unexplained Difference, Reason Difference, Reason Color |
| Time | Selected Month, Year to Date, Same Month Last Year, Last Year Text, Growth %, Growth Text |
| Messages | Page Subtitle, Month State, Rep Status, Rep Status Color, Rep Table Title, Closing Text, Result Message, CRM Message, Trust Message |
| Quality | All Checks, Failed Checks, Warning Checks, Blocking Failures, Quarantined Rows, Missing Files, Replaced Files, Files With Warning, Check Expected, Check Found, Check Status Color |
| What if | What-if Target, What-if Achievement |
| Month close | Net Sales at Close, Change After Close, Change Text, Closes On |
| Monthly chart | Chart Net Sales With Target, Chart Net Sales Without Target, Chart Product Net Sales, Chart Target |
| Run | As Of |

- Targets are set per month, rep and product line, so a selection of some days of a month compares with the target
  of the whole month. A filter on a product empties the target measures.
- The three time measures use the last selected month that is not after the month of As Of. The idea of writing
  them with explicit date filters comes from
  [Standard time-related calculations](https://www.daxpatterns.com/standard-time-related-calculations/)
  of DAX Patterns; no code was copied.
- The chart measures show the 12 months of `Chart Month` that end in that same month.
