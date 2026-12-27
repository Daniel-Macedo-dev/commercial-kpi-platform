# No Power BI Service

## Context and Problem Statement

This is a public project, and a visitor must be able to see the report. Power BI Service needs a work or school
account. How does the project share the report?

## Considered Options

* Keep the report in the repository and offer it as a file, with a public page for the result
* Publish the report in Power BI Service

## Decision Outcome

Chosen option: "Keep the report in the repository", because a visitor without a work or school account cannot open a
report in the Service.

The report is versioned as text in the repository and [checked in every pull request](../power-bi.md). It is offered
as a file to download. A public page shows the result without any login.

* Power BI Service is rejected, because a visitor cannot open the report there.

### Consequences

* Good, because nobody needs a login to see the result.
* Bad, because there is no scheduled refresh. The file shows the date of its data.
