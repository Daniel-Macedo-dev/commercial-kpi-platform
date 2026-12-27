# Warehouse

The warehouse is a PostgreSQL database modelled with dbt. These documents define how the platform must behave; the
`fct_quality_check` view is not built yet. All data is fictitious.

This page describes these groups of tables: `raw` (what arrived), `ops` (what the runs did) and `marts` (what
readers use), with the model layers between `raw` and `marts`.

## `raw`

Typed rows as received. Nothing is updated or deleted.

| Table | One row per | Key | Columns |
|---|---|---|---|
| `erp_invoice_line` | invoice line in a loaded file | batch_id, source_row | the columns of the contract, received_on date, file_week text, file_version int |
| `erp_cancellation` | cancellation in a loaded file | batch_id, source_row | the columns of the contract, received_on date, file_week text, file_version int |
| `erp_return_line` | returned line in a loaded file | batch_id, source_row | the columns of the contract, received_on date, file_week text, file_version int |
| `target_cell` | month cell of a row of a target workbook | batch_id, source_row, month_start | sales_rep_code, product_line_code, target_amount numeric(14,2), target_year, received_on, file_version |
| `crm_account` | version of an account | account_id, updated_at | the columns of the contract |
| `crm_sales_rep` | version of a sales rep | sales_rep_code, updated_at | the columns of the contract |
| `crm_opportunity` | version of a deal | opportunity_id, updated_at | the columns of the contract; `items` as jsonb |
| `crm_territory_assignment` | version of a territory assignment | account_id, valid_from, updated_at | the columns of the contract |

The contracts are in [`contracts/`](../contracts) and are explained in [Sources](sources.md).

## `ops`

| Table | One row per | Key | Columns |
|---|---|---|---|
| `run` | pipeline run | run_id bigint, growing | as_of date, started_at, finished_at, status (`running`, `published`, `failed`) |
| `load_batch` | file of a contract, period and content | batch_id; unique (contract, period, file_version, sha256) | run_id, file_name, received_on, status (`loaded`, `rejected`), rows_read, rows_loaded, rows_quarantined, warnings jsonb, error_code |
| `quarantine` | row that could not be loaded | batch_id, source_row | reason_code, column_name, errors jsonb, raw_row jsonb |
| `quality_check` | check result of a run | run_id, check_code, subject | severity (`block`, `warn`), expected numeric, found numeric, status (`pass`, `fail`), detail text |

`period` is part of the unique key because two weeks with 0 returns have files with identical bytes. A rejected file
keeps one `load_batch` row, which each new check updates.

In `quality_check`, a check with nothing to report has one row, with subject `all` and status `pass`.

## Model layers

| Layer | Content |
|---|---|
| `staging` | One view per raw table, named `stg_erp__…`, `stg_crm__…` or `stg_targets__…`: names and types, no joins |
| `intermediate` | The current version of each file, customers by tax ID, and the steps of the CRM and ERP comparison |
| `marts` | What readers use |

## `marts`

| Table | One row per | Key | Columns |
|---|---|---|---|
| `dim_date` | day, from 2024-11-01 to the end of the year of `as_of` | date_day date | month_start date, month_number, quarter, year, month_is_closed bool, closes_on date |
| `dim_customer` | customer version | customer_key text | customer_id text, tax_id text null, name, territory_code null, valid_from date, valid_to date, is_current bool, is_inferred bool |
| `dim_product_line` | product line | product_line_code | name_en, name_pt |
| `dim_product` | product | product_code | name, product_line_code |
| `dim_sales_rep` | rep | sales_rep_code | name, region_code, region_en, region_pt, channel_code, channel_en, channel_pt |
| `fct_invoice_line` | current invoice line | invoice_number, line_number | invoice_date, customer_key, product_code, product_line_code, sales_rep_code, units int, unit_price, gross_amount, discount_amount, tax_amount, status (`valid`, `cancelled`), cancelled_on null, deal_ref null, received_on, file_version |
| `fct_return_line` | returned line | return_number, line_number | posted_on, customer_key null, product_code, product_line_code, sales_rep_code, units, gross_amount, discount_amount, tax_amount, net_amount (positive; net sales subtracts it), invoice_number, invoice_found bool |
| `fct_opportunity` | CRM deal | opportunity_id | customer_key, sales_rep_code, stage, created_on, closed_on null (São Paulo dates), amount |
| `fct_target_month` | month, rep and product line | month_start, sales_rep_code, product_line_code | target_amount |
| `fct_crm_erp_match` | [comparison](definitions.md#crm-against-erp) row | match_key text | month_start, opportunity_id null, invoice_number null, sales_rep_code, reason_code, difference_amount, is_explained bool |
| `fct_month_close` | month, from the first with a delivered file to the month of `as_of` | month_start | closes_on, is_closed, net_sales_at_close null, net_sales_now, change_after_close null |
| `fct_quality_check` (view on `ops.quality_check`) | run, check and subject | run_id, check_code, subject | the columns of `ops.quality_check`, plus the status of the run, as_of, started_at and is_latest_run bool |

### Rules of the tables

- Money is `numeric(14,2)`.
- `customer_key` and `match_key` are MD5 texts, so they are the same after a rebuild. `customer_key` is made from
  `customer_id|valid_from`. `match_key` is made from `opportunity_id|invoice_number|reason_code|month_start`, with
  nothing between the bars for a missing part.
- In `fct_crm_erp_match`, `invoice_number` is filled for `TIMING`, `NO_DEAL` and `MATCHED` (the lowest number, if a
  matched deal has several invoices) and empty for the other codes.
- `customer_id` is the normalised tax ID, or `account:<account_id>` for an account without one.
- Customer versions run from `valid_from` to the day before the next one. The first starts on 2000-01-01, whatever its
  date in the CRM, and the last ends on 9999-12-31.
- A fact takes the customer version of its own date: the invoice date, the posting date of a return, or the closing
  date of a deal (its creation date while it is open).
- With two accounts on one tax ID, the lowest account ID, in text order, gives the name and the territory.
- Each tax ID that is not in the CRM gets its own placeholder customer: that tax ID, the name "Not in CRM", no
  territory and `is_inferred` true. When the CRM later has the tax ID, the next build replaces the placeholder.
- Facts join only through dimensions. Targets have no product, so they relate to `dim_product_line`, which also
  filters the sales facts directly.

## Checks

A check is either blocking or a warning.

**Blocking checks.** A failed one stops publication.

| Check | Fails when |
|---|---|
| `FILE_REJECTED` | The highest version received of a file is rejected |
| `KEY_CONFLICT` | The same key has different values among current rows |
| `ROW_BALANCE` | For a file, rows read differ from rows loaded plus rows in quarantine; or, for a current file, rows loaded differ from lines in the model plus identical copies removed |
| `UNIQUE_KEY` | A key of a table is not unique |
| `ORPHAN_KEY` | A foreign key finds no dimension row |
| `NET_SALES_BALANCE` | Net sales by month in `marts` differ from `staging` |
| `COMPARISON_RESIDUAL` | For some month, the comparison rows do not add up to CRM won amount minus invoiced amount |

**Warnings.** They are shown and do not stop publication. They are `MISSING_FILE`, `FILE_REPLACED`, `DUPLICATE_LINES`,
`EXTRA_COLUMN`, `OLD_ENCODING`, `QUARANTINED_ROWS`, `RETURN_WITHOUT_INVOICE`, `SHARED_TAX_ID`, `NO_TAX_ID`,
`NO_TARGET`, `INFERRED_CUSTOMER` (a sale whose tax ID is not in the CRM) and `UNEXPLAINED_DIFFERENCE` (a comparison
amount with no known cause).
