# Power BI against SQL

Run `powerbi/checks.dax` in Power BI Desktop, save the result as CSV and run
`python -m tests.powerbi.sql_checks report --dax <csv> --dataset <worked_example or simulated>`.
See [docs/power-bi.md](../docs/power-bi.md).
