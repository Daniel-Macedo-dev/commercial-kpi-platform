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
under the MIT licence, Copyright (c) 2016 Microsoft. The rule objects are unchanged, except for the
severity named below.

### Rules left out

| Rule | Reason |
|---|---|
| `FIRST_LETTER_OF_OBJECTS_MUST_BE_CAPITALIZED` | Names in the data are in lower case, such as `dim_product` |
| `RELATIONSHIP_COLUMNS_SHOULD_BE_OF_INTEGER_DATA_TYPE` | The keys of the warehouse are text |
| `PERCENTAGE_FORMATTING` | It asks for 1 decimal; this project shows percentages with 2 |

### Rules lowered to a warning

| Rule | Severity | Reason |
|---|---|---|
| `PROVIDE_FORMAT_STRING_FOR_MEASURES` | 3 → 2 | The measure `Products` has no format string yet. Raise it again when every measure has one |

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
