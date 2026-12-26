# Sources

The platform reads three simulated systems: a CRM (through an API), an ERP (CSV files) and a target workbook
(Excel). All their data is fictitious. These documents define how the platform must behave; much of it is not built
yet.

The columns, types, keys, allowed values and row rules of each source are in the files of
[`contracts/`](../contracts). Those files are the authority. This page explains them.

## Deliveries

| Contract | Delivery | Key | Columns |
|---|---|---|---|
| `erp_invoice_lines` | `landing/erp/<delivery date>/invoice_lines_<ISO week>_v<n>.csv` | invoice_number, line_number | invoice_number, line_number, invoice_date, sales_rep_code, customer_tax_id, product_code, units, unit_price, gross_amount, discount_amount, tax_amount, deal_ref (optional) |
| `erp_cancellations` | `landing/erp/<delivery date>/cancellations_<ISO week>_v<n>.csv` | invoice_number | invoice_number, cancelled_on |
| `erp_returns` | `landing/erp/<delivery date>/returns_<ISO week>_v<n>.csv` | return_number, line_number | return_number, line_number, posted_on, invoice_number, invoice_line_number, sales_rep_code, product_code, units, gross_amount, discount_amount, tax_amount |
| `targets` | `landing/targets/<delivery date>/targets_<year>_v<n>.xlsx`, sheet `Targets` | sales_rep_code, product_line_code | the two codes and 12 month columns named `YYYY-MM`. An empty cell means no target |
| `crm_accounts` | API | account_id | account_id, name, tax_id (optional), updated_at |
| `crm_sales_reps` | API | sales_rep_code | sales_rep_code, name, region_code, channel_code, updated_at |
| `crm_opportunities` | API | opportunity_id | opportunity_id, account_id, sales_rep_code, stage, created_at, closed_at, updated_at, items (product_code, units, amount) |
| `crm_territory_assignments` | API | account_id, valid_from | account_id, region_code, valid_from, updated_at |

- CSV files are UTF-8, with `;` between columns and `.` as the decimal separator. The header is always present.
- A week covers Monday to Sunday and is delivered on the next Monday.
- The three ERP files are delivered every week, even with 0 rows.
- A corrected file is complete and replaces the whole week.
- The delivery date is the folder name. It is the "received on" date everywhere, never the clock of the load.
- A file whose name fits no contract is ignored and written to the log.
- With no file at all, the run stops with a message and exit code 1.
- If one version arrives twice with different content, the later delivery counts.
- In a workbook, one line is one row for counting and for quarantine: a bad cell sends the whole line there. A line
  that is empty in every column is skipped.

The codes and names of product lines, products, regions and channels are in
[`warehouse/seeds/`](../warehouse/seeds).

## Column types

| Type | Meaning |
|---|---|
| `text` | A string of characters, such as a code or a name |
| `integer` | A whole number, such as a count of units |
| `money` | An exact decimal amount with 2 places |
| `date` | A calendar date in ISO form, `2026-03-05` |
| `timestamp` | A moment in ISO form, in UTC, ending in `Z` |
| `tax_id` | The tax identifier of a company, 14 characters after cleaning (see the parsing rules) |
| `list` | Several entries in one value, with their own columns: the items of a deal |

## Rejected files

- A file with a missing or renamed column loads no rows.
- A file that cannot be read counts as rejected too: a file with no header, a workbook with no sheet `Targets`, a
  repeated column or a damaged workbook.
- It is not treated as already loaded: every run checks it again.
- The highest version received decides. While it is rejected, nothing is published, even if an older version of that
  week had loaded.
- When a higher version loads, the rejected one stops blocking and stays listed as rejected.
- An extra column that the contract does not know does not reject the file. The file loads with the warning
  `EXTRA_COLUMN`.

## API answer

A request is `GET <endpoint>?updated_since=<timestamp>&page=<n>`. The answer is
`{"items": […], "next_page": <n or null>}`, and amounts are sent as text.

- A page holds at most 100 records. Pages start at 1.
- `updated_since` is optional: it is absent in the first load. It includes the records with exactly that time.
- Records are ordered by `updated_at`, then by the key.
- `as_of` is not sent: later records are stored and not used.

## Loading from the API

- The loader waits 10 seconds for an answer.
- It tries again after 429, any 5xx, a timeout or a lost connection. It waits what `Retry-After` says, and otherwise
  1, 2, 4 and 8 seconds.
- After 5 attempts, or at once for another 4xx, the run fails with exit code 1. What was stored stays, and nothing is
  published.
- Each endpoint has one row in `ops.load_batch` per run: `period` is `run-<run_id>`, `file_name` is the endpoint and
  `file_version` is 1.
- A record that breaks its contract goes to quarantine. Its `source_row` is its place in the order received.

## Region and territory

There are 25 sales representatives ("reps"), R01 to R25. The regions are North, Northeast, Midwest, Southeast and
South, in that order, with five reps each. Inside a region the channels are Hospital, Distributor, Retail, Online
and Clinic, in that order. So R16 is Southeast, Hospital. One rep has one region and one channel.

Region and territory are different things:

- **Region** always means the region of the sales rep. Every measure by region or channel follows the rep on the
  invoice.
- **Territory** means where the customer is assigned in the CRM on the date of the sale.

Both use the same five codes, so the CRM column of territory assignments is also called `region_code`. The warehouse
calls it `territory_code`.

## Parsing rules

| Value | Accepted | Otherwise |
|---|---|---|
| money | `1234.56`, `1234.5`, `1234`, `1234,56`, `1.234,56`. The two forms with a decimal comma may also follow `R$` and spaces. A non-breaking space counts as a space | `abc` gives `BAD_NUMBER`, and so do a sign and more than 2 decimals. `1.234` and `1,234` give `AMBIGUOUS_NUMBER`: the mark can separate thousands or decimals |
| integer | Digits only | `BAD_NUMBER` |
| timestamp | `2026-03-04T15:00:00Z` | `BAD_DATE` |
| list | At least one item, each item good, no repeated product | The reason of the first bad item. An empty list gives `MISSING_VALUE`, and a repeated product `ROW_RULE` |
| date | `2026-03-05` | `BAD_DATE`. `05/03/2026` too, because day and month cannot be told apart |
| tax_id | Remove `.`, `/`, `-` and spaces and use upper case; the result must be 14 characters from A to Z and 0 to 9 (letters exist since July 2026) | `BAD_CODE` |
| file encoding | UTF-8. If the bytes are not valid UTF-8, the file is read as Windows-1252, with the warning `OLD_ENCODING` | |

A value that does not parse sends its row to quarantine with a reason. No bad or missing value becomes zero.

## Check digits of tax IDs

The last two of the 14 characters are check digits. Each one is calculated from the characters before it:

1. take the ASCII code of each character minus 48;
2. multiply by the weights 2 to 9 from right to left, starting again at 2 after 9;
3. add the products and divide the sum by 11;
4. a remainder under 2 gives the digit 0; otherwise the digit is 11 minus the remainder.

For example, `12ABC34501DE` gives 35 and `112223330001` gives 81.

Every simulated tax ID has other check digits **on purpose**, so that it cannot belong to a real company. The loader
therefore does not check them.

## Quarantine reasons

A row that cannot be loaded is kept apart, in quarantine. It has one quarantine record, with its first failing
column as the reason and the list of all its errors.

| Reason | Meaning |
|---|---|
| `MISSING_VALUE` | A required value is empty |
| `BAD_NUMBER` | A number cannot be read |
| `AMBIGUOUS_NUMBER` | A number can be read in two ways |
| `BAD_DATE` | A date is not in the accepted form |
| `BAD_CODE` | A code breaks its `pattern` in the contract, a tax ID has the wrong form, or a rep or product code is unknown |
| `OUT_OF_RANGE` | A value is under its `minimum` in the contract, or too big for the column |
| `NOT_ALLOWED` | A value is not in the allowed list of the contract |
| `ROW_RULE` | The row breaks a row rule of the contract, or the line has more or fewer fields than the header |
