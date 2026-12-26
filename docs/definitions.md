# Business definitions

**All data here is fictitious.** The company, its customers, its sales representatives and its amounts are invented.

**Net sales is a management figure, not an accounting statement.** It follows the order of the Brazilian definition
of net revenue (returns and cancelled sales, unconditional discounts, taxes) in
[Decree-Law 1,598/1977, art. 12](https://www.planalto.gov.br/ccivil_03/decreto-lei/del1598.htm).

These documents define how the platform must behave; much of it is not built yet.

## The question

The commercial manager of a fictitious distributor of health supplies asks at month close: how much did we really
sell against target, by region, channel and sales representative ("rep"), and why do the CRM and the ERP show
different numbers?

The CRM is the system where reps record their deals. The ERP is the system that issues invoices, cancellations and
returns. Targets come from a spreadsheet. [Sources](sources.md) describes each of them.

## Terms

All amounts are in R$ (Brazilian reais). Money is an exact decimal with 2 places. Ratios are rounded half up, and
only when shown. The worked example is March 2026.

| Term | Definition | Worked example |
|---|---|---|
| Gross sales | Sum of `units × unit_price` of the valid invoice lines of the month | 3,700.00 |
| Discount | Sum of the discount written on those lines. Rate = discount ÷ gross, so big sales weigh more | 170.00; 4.59% |
| Tax | Sum of the single tax amount the ERP writes per line. Tax is never calculated by the platform | 635.40 |
| Returns | `gross − discount − tax` of the lines returned, in the month the return is **posted** | 237.80 |
| **Net sales** | Gross − discount − tax − returns | 3,700.00 − 170.00 − 635.40 − 237.80 = **2,656.80** |
| Invoiced amount | Gross − discount. Before tax and returns, because a CRM deal has neither | 3,530.00 |
| Valid invoice | Belongs to the current version of its file and is not cancelled. A cancelled invoice leaves its **own** month | 4 in March |
| Target | Set per month, rep and product line, latest version | 2,100.00 |
| **Achievement** | Net sales **of the combinations that have a target** ÷ target | 1,918.80 ÷ 2,100.00 = 91.37% |
| Gap to target | The same net sales − target | −181.20 |
| Net sales without target | Shown beside achievement, never mixed into it | 738.00 |
| Units | Units on the valid invoice lines; returned units are not subtracted | 22 |
| Average order value | Invoiced amount ÷ valid invoices | 3,530.00 ÷ 4 = 882.50 |
| Average price per unit | Invoiced amount ÷ units invoiced | 3,530.00 ÷ 22 = 160.45 |
| Win rate | Deals won ÷ (won + lost), by closing month. Open deals do not count | 6 ÷ 8 = 75.00% |
| CRM won amount | Sum of the item amounts of won deals, by closing month | 4,575.00 |
| CRM minus ERP | CRM won amount − invoiced amount | 1,045.00 |
| Explained difference | Sum of the comparison rows with any reason code except `AMOUNT_DIFFERS` | 1,025.00 |
| Unexplained difference | Sum of the `AMOUNT_DIFFERS` rows | 20.00 |
| Year to date | Net sales from 1 January to the end of the month | April 2026: 2,656.80 + 414.10 = 3,070.90 (the example has no sales in January and February) |
| Same month last year | Net sales of the same month one year before. Empty when there is no data for it | Empty: the example has no 2025 data |
| Growth | Net sales ÷ same month last year − 1. Empty when that month is empty, zero or negative | If March 2025 had been 2,500.00: 2,656.80 ÷ 2,500.00 − 1 = 6.27% |

Year to date, same month last year and growth belong to one month: when several months are selected, the last one
that is not after the month of `as_of`. "No data" means no invoice line and no return line in that month. An open month
is compared as it is and marked "open".

The target rule matters. Without it, March achievement would be 2,656.80 ÷ 2,100.00 = 126.51%: the sales of a rep
with no target would hide a missed target.

## Month rule

| Event | Its month comes from |
|---|---|
| Invoice | The invoice date |
| Return | The posting date |
| Deal | `closed_at`, converted from UTC to `America/Sao_Paulo` |

Invoice and posting dates are plain dates, already in local time. Deal D2 of the example closed at 2026-04-01 01:30
UTC, which is 31 March 22:30 in São Paulo, so it is a March deal.

## Closed month

Month M closes at the end of day 10 of month M+1. It is shown as closed when `as_of` is later than that day; on day
10 itself it is still open.
`as_of` is the date a run pretends to be on. It is a parameter of the run; by default it is the latest ERP delivery
date among the delivered files (the `landing/` folder).

A run ignores everything after `as_of`:

- files with a later delivery date are not loaded, and rows already stored from them are not used;
- CRM records with `updated_at` after the end of the `as_of` day in São Paulo are not used either.

The CRM API offers only the newest version of a record, so going back to an earlier `as_of` is exact only for CRM
records that were already stored.

Files delivered after the closing day and up to `as_of` still correct month M, and the change is shown:

- **Net sales at close** uses only files received up to the closing day. March, closed on 10 April: 2,673.20.
- **Net sales now** uses everything up to `as_of`. With `as_of` 27 April: 2,656.80.
- **Change after close** is net sales now − net sales at close: −16.40. On 20 April a corrected file gave invoice
  001006 a discount of 20.00, so 20.00 less was invoiced, with 3.60 less tax.

Up to and including its closing day, a month is shown as "open" and has no value at close.

## March by hand

These are the current lines of the example. A negative net is a return.

| Invoice | Rep, line | Gross | Discount | Tax | Net |
|---|---|---|---|---|---|
| 001001 line 1 | R16, Medical Devices | 1,000.00 | 50.00 | 171.00 | 779.00 |
| 001001 line 2 | R16, Hospital Solutions | 800.00 | 0.00 | 144.00 | 656.00 |
| 001006 (version 2) | R16, Hospital Solutions | 400.00 | 20.00 | 68.40 | 311.60 |
| 001002 | R16, Medical Devices | 500.00 | 0.00 | 90.00 | 410.00 |
| 001004 | R23, Clinical Products | 1,000.00 | 100.00 | 162.00 | 738.00 |
| Return D0001 | R16, Medical Devices | 200.00 | 10.00 | 34.20 | −155.80 |
| Return D0002, unknown invoice | R16, Medical Devices | 100.00 | 0.00 | 18.00 | −82.00 |
| **March** | | | | | **2,656.80** |

Invoice 001003 is cancelled and counts nowhere. Return D0003 was posted on 3 April and counts in April.

The input rows are in [`inputs.json`](../tests/fixtures/worked_example/inputs.json) and the expected results in
[`expected.json`](../tests/fixtures/worked_example/expected.json). The results cover five fixed cases, which every
calculation of the measures must reproduce: March total; March, Southeast region; March, Medical Devices; March, a
rep without target; April total.

## CRM against ERP

The CRM holds deals, and the ERP holds invoices. Each ERP invoice line carries the deal number it came from
(`deal_ref`), when there is one. Every difference between the two gets one reason code, and for every month the sum
of the rows equals CRM won amount minus invoiced amount, with nothing left over.

For a won deal, let A be its amount and I the invoiced amount of its valid invoices.

1. **No valid invoice:** one row of +A in the closing month. The code is `INVOICE_CANCELLED` if a cancelled invoice
   names the deal, and `NOT_INVOICED` otherwise.
2. **A valid invoice in another month than the closing month:** `TIMING`, plus its amount in the closing month and
   minus the same amount in the invoice month.
3. **A − I is not zero:** let P be the sum, over the items of the deal, of item amount × units not invoiced ÷ units,
   each rounded to the cent. P is `PARTIAL_INVOICE` and the rest, A − I − P, is `AMOUNT_DIFFERS`. If that rest is at
   most 0.01 per item and P is not zero, it is rounding and joins `PARTIAL_INVOICE`. Both rows go in the closing
   month, even when the invoice is from another month. Units not invoiced are never below 0, and an invoiced product
   that is not in the deal goes to the rest. "At most 0.01 per item" is without the sign and counts the items of the
   deal. A row of 0.00 is not written, except `MATCHED`.
4. **A valid invoice with no won deal behind it:** `NO_DEAL`, minus its amount in the invoice month.
5. **A won deal with no row from rules 1 to 3:** one `MATCHED` row of 0.00.

Rows from rules 1, 3 and 5 carry the rep of the deal. `TIMING` and `NO_DEAL` rows carry the rep of the invoice.

### Reason codes in the example

| Deal | CRM | Invoice | Row |
|---|---|---|---|
| D1 | 1,750.00 | 1,750.00 | `MATCHED` 0.00 |
| D2 | 600.00 (31 March) | 600.00 (2 April) | `TIMING` +600.00 in March, −600.00 in April |
| D3 | 300.00 | cancelled | `INVOICE_CANCELLED` +300.00 |
| D4 | 1,125.00 (5 units) | 900.00 (4 units) | `PARTIAL_INVOICE` +225.00 |
| D5 | 400.00 | none | `NOT_INVOICED` +400.00 |
| D9 | 400.00 | 380.00 (1 of 1 unit) | `AMOUNT_DIFFERS` +20.00 |
| none | none | 001002, 500.00 | `NO_DEAL` −500.00 |

For March, 600.00 + 300.00 + 225.00 + 400.00 − 500.00 = 1,025.00 is explained. Adding the 20.00 that is unexplained
gives 1,045.00, which is 4,575.00 − 3,530.00.
