# Commercial KPI Platform

[Versão em português](README.md)

A platform that answers a commercial manager's month-close question, with data from a CRM, an ERP and a target workbook
in a PostgreSQL data warehouse, shown in a dashboard, in Power BI and in an Excel report.
**All data is fictitious:** the company, its customers, its sales representatives and its amounts are invented.

**See first:**
[demonstration video (demo-en.mp4, in the latest release)](https://github.com/Daniel-Macedo-dev/commercial-kpi-platform/releases/latest)
· [Excel report (a file of the latest release)](https://github.com/Daniel-Macedo-dev/commercial-kpi-platform/releases/latest)
· [pictures of the Power BI report](#power-bi-report)

## The business question and its answer

At month close: how much did we really sell against target, by region, channel and sales representative, and why do
the CRM and the ERP show different numbers?

March 2026, in the [worked example](docs/definitions.md) calculated by hand:

| | March 2026 |
|---|---|
| Net sales (gross − discount − tax − returns) | R$ 2,656.80 |
| Target | R$ 2,100.00 |
| Achievement (net sales with a target ÷ target) | R$ 1,918.80 ÷ R$ 2,100.00 = 91.37% |
| Gap to target | −R$ 181.20 |
| Net sales without target, shown apart | R$ 738.00 |
| CRM minus ERP | R$ 1,045.00: R$ 1,025.00 explained by reason and R$ 20.00 unexplained |

The example is small, so that you can check it by hand. The pictures below show the larger simulated data set, with
other amounts.

## Dashboard

![Dashboard on the data warehouse, in Portuguese: state of the data and indicators](assets/screenshot.png)

## Power BI report

![Power BI, in Portuguese: result against target](powerbi/screenshots/result-against-target.png)

The other two pages: [CRM against ERP](powerbi/screenshots/crm-against-erp.png) and
[can I trust this month?](powerbi/screenshots/month-trust.png)

## Data flow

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

[docs/architecture.md](docs/architecture.md) explains each step.

## What the project shows

- **SQL:** [CRM against ERP reconciliation, one reason per difference](warehouse/models/marts/fct_crm_erp_match.sql)
- **Power BI:** [DAX measures](powerbi/commercial-kpi.SemanticModel/definition/tables/Key%20Measures.tmdl),
  [compared with SQL](powerbi/checks.md)
- **dbt:** [layered model, with declared tests](warehouse/models/marts/schema.yml)
- **Python:** [publication of the tables in one transaction](pipeline/publish.py)
- **Tests:** [expected results of the worked example](tests/fixtures/worked_example/expected.json)
- **Automation:** [weekly run](.github/workflows/weekly.yml) and
  [Power BI check on every pull request](.github/workflows/powerbi.yml)

## Run it

You need Git, Python 3.12 and Docker with Docker Compose.

Windows (PowerShell):

```powershell
git clone https://github.com/Daniel-Macedo-dev/commercial-kpi-platform.git
cd commercial-kpi-platform
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Linux and macOS:

```bash
git clone https://github.com/Daniel-Macedo-dev/commercial-kpi-platform.git
cd commercial-kpi-platform
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Then, on both systems, start the database, write the source files and start the simulated CRM (it stays running):

```
docker compose up -d --wait
python -m simulator --faults all
python -m simulator.crm_api --faults all
```

In a second terminal, in the same folder and with the environment activated, load the warehouse and open the dashboard
at `http://localhost:8501`:

```
python -m pipeline
streamlit run app.py
```

[docs/running-locally.md](docs/running-locally.md) has the details, the options and how to stop.

### Power BI project

With the database running and the warehouse loaded, open `powerbi/commercial-kpi.pbip` in Power BI Desktop (Windows)
and refresh. [docs/power-bi.md](docs/power-bi.md) covers the database sign-in and the what-if target workbook.

### Summary page, on your computer

The page sums up the answer and offers the Excel report. To build it on your computer, after `python -m pipeline`:

```
python -m report --output report-files
python -m public_page --truth simulation/truth/truth.json --output site --report report-files/commercial-kpi-report_2026-12-21.xlsx
```

Open `site/en/index.html` in your browser (the Portuguese version is `site/index.html`). The
[weekly run](docs/weekly-run.md) also builds the page and keeps it as an artifact of the run.

### Upload your own Excel file

In the sidebar of the dashboard, choose **Excel upload** and upload an `.xlsx` with these 12 columns:

| Column | Content |
|---|---|
| `Date` | date |
| `Region` | region |
| `Channel` | channel |
| `Product Line` | product line |
| `Product` | product |
| `Sales Representative` | sales representative |
| `Revenue` | revenue |
| `Target` | target |
| `Opportunities` | opportunities |
| `Conversions` | conversions |
| `Units Sold` | units sold |
| `Discount` | discount rate, from 0 to 1 |

## Documents

[Business definitions](docs/definitions.md) · [sources](docs/sources.md) · [warehouse](docs/warehouse.md) ·
[planted faults](docs/faults.md) · [decision records](docs/decisions/README.md) ·
[weekly run](docs/weekly-run.md) · [Power BI](docs/power-bi.md)

## Known limits

- GitHub stops the scheduled run after 60 days without activity in the repository.
- A file delivered as A, then B, then A again under the same version number keeps B as current.
- There is no Power BI file with data inside to download, because Power BI Desktop saves the name of the computer's
  user in it. The project opens with the database running.

## Licence

[MIT](LICENSE).
