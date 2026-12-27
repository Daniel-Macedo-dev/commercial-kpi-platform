# Planted faults

A simulator writes the data of the CRM, the ERP and the target workbook. It can plant known faults in it, and it
records the right answer in a truth file, so that tests can prove that the numbers are right and that every planted
fault was found. All data is fictitious. These documents define how the platform must behave; much of it is not
built yet.

## Faults

Faults are numbered F1 to F14. F8 is not used.

| Fault | What is planted | What must happen | Reported as |
|---|---|---|---|
| F1 | An ERP weekly file arrives one week late | Until then, `MISSING_FILE` names the week. On arrival its sales go to their invoice month; if that month is closed, they appear in the change after close | `MISSING_FILE` |
| F2 | A week is sent again as `_v2` with corrections | Version 2 counts, version 1 stays in `raw` | `FILE_REPLACED` |
| F3 | A line appears twice, equal in every column | It is counted once | `DUPLICATE_LINES` |
| F4 | A column is renamed or missing, or a new one appears | Renamed or missing: the file is rejected and nothing is published. New: a warning | `FILE_REJECTED`, `EXTRA_COLUMN` |
| F5 | A decimal comma, `R$` as text, a Windows-1252 file (the space after `R$` is a non-breaking one), and one unreadable amount | The first three load with the right value. The unreadable amount is planted in one line of an invoice that has other, readable lines. That line goes to quarantine and its amount is missing from net sales, visibly. Its won deal then looks partly invoiced, which is correct: the warehouse cannot read that line | `OLD_ENCODING`, `QUARANTINED_ROWS`, and `PARTIAL_INVOICE` for the deal |
| F6 | A partial return, and a return whose invoice does not exist | Both count in the posting month; the second is also listed | `RETURN_WITHOUT_INVOICE` |
| F7 | An invoice is cancelled in a later file | It leaves the net sales of its invoice month and stays in the fact table with status `cancelled` | `INVOICE_CANCELLED` |
| F9 | The same tax ID with two spellings and two names, or in two CRM accounts; an account without tax ID | One customer per tax ID, named after the lowest account ID. Accounts without one stay separate and are listed | `SHARED_TAX_ID`, `NO_TAX_ID` |
| F10 | The API answers 429 and 500, repeats rows between pages and edits old records | The load retries; one row per ID and `updated_at`; the latest `updated_at` counts | nothing: the result is the same |
| F11 | A deal closes between 21:00 and 23:59 of the last day of the month in São Paulo | It belongs to that month, and no false `TIMING` appears | nothing |
| F12 | A deal not invoiced, a sale with no deal, a partial invoice, a deal invoiced next month, a different amount | One [reason code](definitions.md#crm-against-erp) each | the reason code |
| F13 | Targets revised in `_v2`, and a rep and product line without target | Version 2 counts; the missing target shows "no target" | `NO_TARGET` |
| F14 | A customer moves to another territory | A new customer version from the change date; earlier facts keep the old territory | nothing |

`MISSING_FILE` looks at each ERP contract and each week from the first week delivered to the last one whose delivery
Monday (the Monday after the week ends) is not after `as_of`.

## Where the simulator plants them

`python -m simulator --faults F2,F6` switches faults on by name, and `--faults all` switches on every fault except F4.
Without the option there is no fault. F10 belongs to the API: it changes no file, and the truth file lists it once.

| Fault | Where |
|---|---|
| F1 | The invoice file of the week that contains 1 October arrives 7 days late, each year. The other two files of that week arrive on time |
| F2 | The invoice file of the week that contains the 15th of February, May, August and November is sent again as `_v2`, 28 days after the first. In up to two invoices, one line has 5% of its gross added to the discount, and its tax calculated again |
| F3 | One invoice line appears twice in the week that contains the 8th of January, May and September |
| F4 | Week 2026-W10: `tax_amount` is called `tax_value` in the invoice file. Week 2026-W12: the invoice file has one more column, `cost_center`, with the value `CC01` |
| F5 | The invoice file of the week that contains the 22nd of March, July and November is written in Windows-1252, with money like `R$ 1.234,56`, where the space is a non-breaking one. One line of an invoice that has at least two lines has `#REF!` as its gross amount |
| F6 | Each month: part of the units of one line comes back 10 days after the invoice. February, June and October also have one return whose invoice number, `900001` and up, does not exist |
| F7 | Each month: one invoice is cancelled 14 days after its date |
| F9 | Account 81 is new and has the tax ID of account 5, written with punctuation, and another name; every second deal of account 5 belongs to it. Account 12 has no tax ID in the CRM. In the ERP files, the tax ID of account 7 is written with punctuation |
| F11 | Each month: one deal that closed in the last 5 days of the month closes at 22:30 of the last day in São Paulo instead, and its invoice has that date |
| F12 | Each month, one deal of each kind. *Not invoiced:* its invoice does not exist. *No deal:* the deal is not in the CRM and the invoice has no `deal_ref`. *Partial:* one item is invoiced with one unit less. *Next month:* the invoice is dated on the 3rd of the next month. *Different amount:* one line has a unit price 5.00 lower |
| F13 | The workbook of each year is sent again as `_v2` on the first Monday of July, with the targets of July to December 5% lower. In both versions the cells of rep R23, Clinical Products, are empty |
| F14 | Account 40 moves on 2025-09-10 and account 20 on 2026-05-15, each to the next region of the list (after South comes North) |

Amounts that change are calculated again from units, price and discount, each rounded half up to the cent.

Each place is fixed by the calendar, so a later `as_of` only adds files. Each fault picks its own deals, and no deal
has two faults. F9 and F10 are the exceptions. F9 moves every second deal of account 5 to account 81 and writes the
tax ID of account 7 with punctuation in the ERP files, so these deals can carry another fault too. F10 can also edit a
deal that another fault changed, and the latest values of that deal, apart from `updated_at`, stay the same. Where a
month or a week has no suitable deal, it has none. Only F1 touches an invoice of a week that F1 delays. An occurrence
is listed once everything it changes is delivered; F1 is listed from the day its file is missing, and has no report
after the file arrives.

## Truth file

The truth file is `simulation/truth/truth.json`. It is outside `landing/`, the folder of the delivered files, and the
pipeline never reads it.

Side effects are part of the truth. For example, a corrected amount in F2 also makes its deal `AMOUNT_DIFFERS`, and
an account without tax ID in F9 also makes its sales `INFERRED_CUSTOMER`.

`totals` and `months` leave out the quarantined rows. So the warehouse equals `totals`, and `totals` plus
`quarantined` equals what really happened.

### Format of the truth file

Money is text with 2 places, units and counts are numbers, and a month is `YYYY-MM`. Lists are sorted by their keys.

| Field | Content |
|---|---|
| `seed` | A number: the seed of the simulation |
| `as_of` | The date the simulation was run for |
| `faults` | The list of the names of the faults that were switched on |
| `totals` | Records with `month`, `sales_rep_code`, `product_line_code`, `gross_sales`, `discounts`, `taxes`, `returns`, `net_sales`, `units` and `target` (text or null). There is one record for each combination that has an invoice line, a return line or a target, from January 2025 to the month of `as_of`, counting only delivered files |
| `months` | Records with `month`, `invoiced_amount`, `valid_invoices`, `crm_won_amount`, `deals_won` and `deals_lost`, for the same months |
| `quarantined` | Records with `contract`, `period`, `month`, the key columns of the contract, `sales_rep_code`, `product_line_code`, and the true `gross_sales`, `discounts`, `taxes` and `units` |
| `planted` | Records with `fault`, `keys` (an object with what was changed) and `reports`, a list of objects with `code` and the keys of the table below. It lists **every** report the fault causes, side effects included |

### Keys of each report

The keys of a report are the same in the truth file and in the warehouse. In `ops.quality_check`, `subject` is the
values in this order, joined by `|`.

| Code | Keys |
|---|---|
| `MISSING_FILE`, `FILE_REPLACED`, `FILE_REJECTED`, `OLD_ENCODING`, `QUARANTINED_ROWS` | contract, period |
| `EXTRA_COLUMN` | contract, period, column |
| `DUPLICATE_LINES` | contract, period, invoice_number, line_number |
| `RETURN_WITHOUT_INVOICE` | return_number, line_number |
| `SHARED_TAX_ID`, `INFERRED_CUSTOMER` | tax_id |
| `NO_TAX_ID` | account_id |
| `NO_TARGET` | month, sales_rep_code, product_line_code; one per month with an invoice or return line |
| `UNEXPLAINED_DIFFERENCE` | month |
| `INVOICE_CANCELLED`, `NOT_INVOICED`, `PARTIAL_INVOICE`, `AMOUNT_DIFFERS` | month, opportunity_id |
| `TIMING` | month, opportunity_id, invoice_number; two reports, one per month |
| `NO_DEAL` | month, invoice_number |

The last three lines of the table are rows of `fct_crm_erp_match`, not of `ops.quality_check`.
