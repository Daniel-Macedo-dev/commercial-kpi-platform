# The Power BI report to download

`commercial-kpi.pbix`, in this folder, is the report of `powerbi/commercial-kpi.pbip` with the data inside. It opens in
Power BI Desktop without a database.

All its data is simulated and fictitious.

**Date of the data:** 2026-12-21. This is the `as_of` date of the simulated data, the date that `python -m simulator`
uses when none is given. Nothing received after it is in the file.

The file is saved by hand in Power BI Desktop, so it does not change when the report's source files change. To make it
again:

1. Build the warehouse from the simulated data with every fault but F4, as in
   [running locally](../../docs/running-locally.md).
2. Open `powerbi/commercial-kpi.pbip` in Power BI Desktop, leave the parameter `WhatIfWorkbook` empty or load the sample
   workbook, and refresh.
3. Leave the month on "Último mês fechado", go to the first page and save as
   `powerbi/download/commercial-kpi.pbix`.
4. If the data has another date, write it above.

This is the only `.pbix` that `powerbi/check_references.py` accepts in Git.
