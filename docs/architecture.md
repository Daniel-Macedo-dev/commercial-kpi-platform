# Data flow

All data is fictitious.

```mermaid
%%{init: {"flowchart": {"rankSpacing": 30, "nodeSpacing": 16, "padding": 8}}}%%
flowchart TB
    sim[Simulator]
    sim --> api[CRM API]
    sim --> erp[ERP files]
    sim --> xlsx[Target<br>workbook]
    sim -.-> truth[Truth file]

    api --> load[Load<br>raw, ops]
    erp --> load
    xlsx --> load
    load --> dbt[dbt<br>staging,<br>intermediate]
    dbt --> build[marts_build]
    build --> checks[Checks]
    checks -->|swap| marts[marts]
    checks -->|fail| kept[Published<br>marts stay]

    marts --> dash[Dashboard]
    marts --> report[Excel report]
    marts --> page[Public page]
    marts --> pbi[Power BI]

    truth -.-> tests[Tests]
    truth -.->|fault table| page
```

1. The [simulator](faults.md) writes the three [sources](sources.md): a CRM API, ERP files and a target workbook.
2. The load keeps the rows as received in `raw`. It records files and bad rows in `ops`.
3. dbt models the data through `staging` and `intermediate` into `marts_build`. The
   [warehouse](warehouse.md) page describes the tables.
4. If every blocking [check](warehouse.md#checks) passes, a swap turns `marts_build` into `marts` in one transaction.
5. If a check fails, the published `marts` stay as they were.
6. Readers use `marts`: the dashboard, the Excel report, the public page and [Power BI](power-bi.md). The dashboard and the
   public page also read the list of runs in `ops`.
7. The truth file holds the right answers. The tests and the fault table of the public page read it. The pipeline
   never reads it.

The [decision records](decisions/README.md) explain the main choices.
