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
| F5 | A decimal comma, `R$` as text, a Windows-1252 file, and one unreadable amount | The first three load with the right value. The unreadable amount is planted in one line of an invoice that has other, readable lines. That line goes to quarantine and its amount is missing from net sales, visibly. Its won deal then looks partly invoiced, which is correct: the warehouse cannot read that line | `OLD_ENCODING`, `QUARANTINED_ROWS`, and `PARTIAL_INVOICE` for the deal |
| F6 | A partial return, and a return whose invoice does not exist | Both count in the posting month; the second is also listed | `RETURN_WITHOUT_INVOICE` |
| F7 | An invoice is cancelled in a later file | It leaves the net sales of its invoice month and stays in the fact table with status `cancelled` | `INVOICE_CANCELLED` |
| F9 | The same tax ID with two spellings and two names, or in two CRM accounts; an account without tax ID | One customer per tax ID, named after the lowest account ID. Accounts without one stay separate and are listed | `SHARED_TAX_ID`, `NO_TAX_ID` |
| F10 | The API answers 429 and 500, repeats rows between pages and edits old records | The load retries; one row per ID and `updated_at`; the latest `updated_at` counts | nothing: the result is the same |
| F11 | A deal closes between 21:00 and 23:59 of the last day of the month in São Paulo | It belongs to that month, and no false `TIMING` appears | nothing |
| F12 | A deal not invoiced, a sale with no deal, a partial invoice, a deal invoiced next month, a different amount | One [reason code](definitions.md#crm-against-erp) each | the reason code |
| F13 | Targets revised in `_v2`, and a rep and product line without target | Version 2 counts; the missing target shows "no target" | `NO_TARGET` |
| F14 | A customer moves to another territory | A new customer version from the change date; earlier facts keep the old territory | nothing |

## Truth file

The truth file is `simulation/truth/truth.json`. It is outside `landing/`, the folder of the delivered files, and the
pipeline never reads it.

| Field | Content |
|---|---|
| `seed` | The seed of the simulation |
| `as_of` | The date the simulation was run for |
| `faults` | The faults that were switched on |
| `totals` | One record per month, rep and product line: gross, discount, tax, returns, net sales, units and target, counting only delivered files |
| `months` | Per month: invoiced amount, valid invoices, CRM won amount, deals won and lost |
| `quarantined` | The true value of each unreadable row |
| `planted` | For each planted fault: the fault, the keys, and **every** report it causes, side effects included |

Side effects are part of the truth. For example, a corrected amount in F2 also makes its deal `AMOUNT_DIFFERS`, and
an account without tax ID in F9 also makes its sales `INFERRED_CUSTOMER`.

`totals` and `months` leave out the quarantined rows. So the warehouse equals `totals`, and `totals` plus
`quarantined` equals what really happened.
