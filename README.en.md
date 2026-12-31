<h1 align="center">Commercial KPI Platform</h1>

<p align="center">
  <b>How much did the company really sell against target, and why do the CRM and the ERP show different numbers?</b><br>
  A complete data pipeline, from the API and the files to Power BI, with every number checked.
</p>

<p align="center">
  <a href="https://github.com/Daniel-Macedo-dev/commercial-kpi-platform/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/Daniel-Macedo-dev/commercial-kpi-platform/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="https://github.com/Daniel-Macedo-dev/commercial-kpi-platform/actions/workflows/weekly.yml"><img alt="Weekly run" src="https://github.com/Daniel-Macedo-dev/commercial-kpi-platform/actions/workflows/weekly.yml/badge.svg?branch=main"></a>
  <br>
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white">
  <img alt="PostgreSQL 18" src="https://img.shields.io/badge/PostgreSQL-18-4169E1?logo=postgresql&logoColor=white">
  <img alt="dbt 1.12" src="https://img.shields.io/badge/dbt-1.12-FF694B?logo=dbt&logoColor=white">
  <img alt="Power BI DAX" src="https://img.shields.io/badge/Power_BI-DAX-D9A400">
  <img alt="Streamlit 1.69" src="https://img.shields.io/badge/Streamlit-1.69-FF4B4B?logo=streamlit&logoColor=white">
  <img alt="Docker Compose" src="https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white">
</p>

<p align="center">
  <a href="https://github.com/Daniel-Macedo-dev/commercial-kpi-platform/releases/latest">Video and Excel report</a> ·
  <a href="#power-bi">Power BI</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#run-it">Run it</a> ·
  <a href="README.md">Português</a>
</p>

![Demonstration: the dashboard filtered by region, sales month by month against target, and the difference between CRM and ERP split by reason](assets/demo-en.gif)

<p align="center"><sub>All data is fictitious: the company, its customers, its sales representatives and its amounts are invented.</sub></p>

## The problem

At month close, the CRM says one amount, the ERP says another, and the target is in a spreadsheet. The commercial
manager needs a number to trust.

This platform brings the three sources into one data warehouse, gives **one reason for each difference** between CRM and
ERP, and publishes the numbers only when the checks pass. What has no explanation is shown on the screen, not hidden.

## Highlights

- **CRM × ERP reconciliation:** cancelled invoice, sale invoiced in another month, partial invoice and other reasons,
  calculated in [SQL](warehouse/models/marts/fct_crm_erp_match.sql).
- **Safe publication:** 7 blocking checks. If one fails, the published numbers stay as they were; if all pass, the
  tables are swapped in [one transaction](pipeline/publish.py).
- **13 kinds of problem planted on purpose:** a late file, a duplicate line, a decimal comma, an API that answers 429
  and others. A separate answer key makes it possible to [test whether the process gets it right](docs/faults.md).
- **DAX checked against SQL:** the main Power BI measures are [compared with the warehouse](powerbi/checks.md), with no difference.
- **More than 1,700 automated tests**, run in GitHub Actions on every pull request.
- **Automatic weekly run**, which does the whole process again from zero and writes the Excel report.

## Power BI

![Power BI, in Portuguese: result against target, by month, region, channel and sales representative](powerbi/screenshots/result-against-target.png)

| CRM against ERP | Can I trust this month? |
|---|---|
| [![Power BI: difference between CRM and ERP by reason](powerbi/screenshots/crm-against-erp.png)](powerbi/screenshots/crm-against-erp.png) | [![Power BI: state of the checks of the month](powerbi/screenshots/month-trust.png)](powerbi/screenshots/month-trust.png) |

## How it works

```mermaid
flowchart LR
    api[CRM API] --> raw
    erp[ERP files] --> raw
    xlsx[Target workbook] --> raw
    raw[Python load<br>data as received] --> dbt[dbt models<br>cleaning and rules]
    dbt --> checks{Checks}
    checks -->|pass| marts[(Published tables<br>PostgreSQL)]
    checks -->|fail| kept[Nothing changes]
    marts --> pbi[Power BI]
    marts --> dash[Dashboard]
    marts --> report[Excel report]
```

| Step | Technology | Where to look |
|---|---|---|
| Load with retries and quarantine of bad rows | Python, REST API, CSV, Excel | [pipeline/](pipeline) |
| Layered model, with declared tests | dbt, SQL, PostgreSQL | [warehouse/models](warehouse/models) |
| Measures and report | Power BI, DAX | [powerbi/](powerbi) |
| Dashboard in Portuguese and English | Streamlit, Pandas, Plotly | [app.py](app.py) |
| Continuous integration and weekly run | GitHub Actions, Docker | [.github/workflows](.github/workflows) |

[docs/architecture.md](docs/architecture.md) explains each step.

## An example checked by hand

March 2026, in the [worked example](docs/definitions.md), small on purpose so that anyone can do the sum again:

| | March 2026 |
|---|---|
| Net sales (gross − discount − tax − returns) | R$ 2,656.80 |
| Target | R$ 2,100.00 |
| Achievement (only sales that have a target) | R$ 1,918.80 ÷ R$ 2,100.00 = 91.37% |
| CRM minus ERP | R$ 1,045.00: R$ 1,025.00 explained by reason and R$ 20.00 unexplained |

## Run it

<details>
<summary><b>Step by step</b> (Git, Python 3.12 and Docker)</summary>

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

</details>

<details>
<summary><b>Power BI, summary page and your own workbook</b></summary>

**Power BI project**

With the database running and the warehouse loaded, open `powerbi/commercial-kpi.pbip` in Power BI Desktop (Windows)
and refresh. [docs/power-bi.md](docs/power-bi.md) covers the database sign-in and the what-if target workbook.

**Summary page, on your computer**

The page sums up the answer and offers the Excel report. To build it on your computer, after `python -m pipeline`:

```
python -m report --output report-files
python -m public_page --truth simulation/truth/truth.json --output site --report report-files/commercial-kpi-report_2026-12-21.xlsx
```

Open `site/en/index.html` in your browser (the Portuguese version is `site/index.html`). The
[weekly run](docs/weekly-run.md) also builds the page and keeps it as an artifact of the run.

**Upload your own Excel file**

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

</details>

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
