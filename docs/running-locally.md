# Running locally

This builds the warehouse on your machine. You need Python 3.12 and Docker with Docker Compose. Run every command
from the root of the repository.

## Create the environment

Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Linux and macOS:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

If PowerShell does not allow the activation script, skip it and write `.venv\Scripts\python.exe` instead of `python`.

## Start the database

```
docker compose up -d --wait
```

PostgreSQL 18 now listens on `127.0.0.1:36432`, with database and user `kpi` and the password `kpi_local`. The
password is a local throwaway.

## Write the source files

```
python -m simulator --faults all
```

This writes the files of the ERP and the target workbooks below `simulation/landing`, as of 2026-12-21. All the data is
fictitious. `all` plants every fault except F4, see [faults](faults.md).

## Start the CRM

In a second terminal, with the environment activated, and leave it running:

```
python -m simulator.crm_api --faults all
```

It listens on `127.0.0.1:36433`.

## Run the pipeline

```
python -m pipeline
```

It loads the files and the CRM, builds the tables, checks them and publishes them in the schema `marts`. The exit code
is 0 when the tables were published and 1 for anything else; then what was published before stays. The last line names
the step and each blocking check that failed.

| Option | Default |
|---|---|
| `--landing` | `simulation/landing` |
| `--crm-url` | `http://127.0.0.1:36433` |
| `--as-of` | the latest ERP delivery date in the landing folder; nothing received later is used |
| `--summary-file` | none; with a path, how the run ended is written there as JSON |

Only one run works on a database at a time.

The findings of every check, also of a failed run, can be read in `marts.fct_quality_check`. Before the first
successful run there is no `marts`; the findings are then in `ops.quality_check`:

```
docker compose exec db psql -U kpi -d kpi -c "select check_code, subject, status from ops.quality_check where status = 'fail' order by run_id, check_code, subject"
```

## Build without the sources

```
python -m pipeline.build
```

This needs no files and no CRM: dbt loads the seed files, builds the tables from what is stored, tests them and
publishes them when every test passes. `--as-of` chooses the date; without it, that of the latest ERP delivery stored,
or today without any.

## Look at the tables

```
docker compose exec db psql -U kpi -d kpi -c "\dt marts.*"
docker compose exec db psql -U kpi -d kpi -c "select (select count(*) from marts.dim_product_line) as product_lines, (select count(*) from marts.dim_product) as products"
```

The second command shows 5 product lines and 20 products, with or without the source files.

## Stop

```
docker compose down
```

The data stays in a Docker volume for the next start. To delete the volume too:

```
docker compose down --volumes
```
