# PostgreSQL as the warehouse

## Context and Problem Statement

The platform loads several sources. A source can send a corrected file, and a run can load the same files again.
Readers must never see a half-built result. Which database holds the warehouse?

## Considered Options

* PostgreSQL
* DuckDB
* SQL Server

## Decision Outcome

Chosen option: "PostgreSQL", because this work needs a real server with constraints, transactions and upserts.
[Publication](../../pipeline/publish.py) is a swap of schemas in one transaction. PostgreSQL also runs the same way in
Docker and in CI.

* DuckDB is rejected. It is simpler, with one file and no server. But it allows one writer at a time, and it has no
  server that Power BI and the dashboard can share.
* SQL Server is rejected, because it is heavier in Docker and CI.

### Consequences

* Good, because readers see either the previous tables or the new ones.
* Bad, because a database server must run before the warehouse can be used.
