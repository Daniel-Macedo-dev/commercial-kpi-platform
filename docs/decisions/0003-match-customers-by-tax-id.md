# Customers are matched by normalised tax ID only

## Context and Problem Statement

The CRM and the ERP share no customer number. People write company names in many ways, and two companies can have
similar names. How does the platform know that a sale and a CRM account belong to the same customer?

## Considered Options

* Match by normalised tax ID only
* Match by similar names

## Decision Outcome

Chosen option: "Match by normalised tax ID only", because a wrong match moves money to the wrong customer in silence.
A missing match stays visible: the sale goes to a placeholder customer and is reported. Shared and missing tax IDs
are listed for review.

"Normalised" means that punctuation and spaces are removed and letters are upper case. See the
[parsing rules](../sources.md#parsing-rules).

* Match by similar names is rejected, because it can join two different companies and nothing shows the error.

### Consequences

* Good, because a name alone never moves a sale to another customer.
* Bad, because a sale whose tax ID is not in the CRM stays apart from its real account until someone corrects the
  data at the source.
