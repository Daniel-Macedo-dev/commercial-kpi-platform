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

## Build

```
python -m pipeline.build
```

dbt loads the seed files, builds the tables and tests them. When every test passes, the tables are published in the
schema `marts`. When something fails, what was published before stays.

The build uses nothing received after its date. That is the date of the latest ERP delivery, or today without any; to
choose another one:

```
python -m pipeline.build --as-of 2026-04-27
```

## Look at the tables

```
docker compose exec db psql -U kpi -d kpi -c "\dt marts.*"
docker compose exec db psql -U kpi -d kpi -c "select (select count(*) from marts.dim_product_line) as product_lines, (select count(*) from marts.dim_product) as products"
```

The second command shows 5 product lines and 20 products.

## Stop

```
docker compose down
```

The data stays in a Docker volume for the next start. To delete the volume too:

```
docker compose down --volumes
```
