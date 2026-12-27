# No Power BI Service

## Context and Problem Statement

This is a public project, and a visitor must be able to see the report. To publish in Power BI Service, also with its
public "Publish to web" link, the owner of the project needs a work or school account. How does the project share the
report?

## Considered Options

* Keep the report in the repository, with pictures of its pages
* Publish the report in Power BI Service

## Decision Outcome

Chosen option: "Keep the report in the repository", because it needs no work or school account.

The report is versioned as text in the repository and [checked in every pull request](../power-bi.md). The repository
shows a picture of each page. Anyone with Power BI Desktop can open the project with the database running.

* Power BI Service is rejected, because it needs a work or school account that the project does not depend on.

### Consequences

* Good, because nobody needs an account to see the pictures or to open the project.
* Bad, because a visitor cannot click through the report online, and there is no scheduled refresh.
* Bad, because there is no Power BI file with data inside to download: Power BI Desktop saves the name of the
  computer's user in it.
