# What net sales means

## Context and Problem Statement

The manager asks how much the company really sold against target. "Sales" can mean the gross amount, the invoiced
amount or what is left after taxes and returns. Which one does the platform report?

## Considered Options

* Net sales: gross − discount − tax − returns
* Gross amount
* Invoiced amount: gross − discount

## Decision Outcome

Chosen option: "Net sales", with cancelled invoices left out. In the fictitious example, March 2026 is
3,700.00 − 170.00 − 635.40 − 237.80 = **2,656.80**.

The order of the deductions follows the Brazilian definition of net revenue
([Decree-Law 1,598/1977, art. 12, §1](https://www.planalto.gov.br/ccivil_03/decreto-lei/del1598.htm)).
Net sales is a management figure, not an accounting statement.

Achievement compares net sales with the target only where there is a target. In March it is 91.37%. A mix of all net
sales with the target shows 126.51% and hides a missed target.

* Gross amount is rejected as "sales". It still includes discounts, taxes and returns (3,700.00 in March).
* Invoiced amount is rejected as "sales". It still includes taxes and returns (3,530.00 in March).

The [business definitions](../definitions.md#terms) give every term.

### Consequences

* Good, because discounts, taxes and returns cannot make sales look better than they are.
* Bad, because a CRM deal has no tax and no returns, so the [CRM and ERP comparison](../definitions.md#crm-against-erp)
  must use the invoiced amount instead.
