# The weekly run

The workflow [`weekly.yml`](../.github/workflows/weekly.yml) runs the whole pipeline on GitHub Actions and builds one
site: the public page, the Excel report and the data catalogue. All the data is fictitious.

## When it runs

Every Monday at 09:00 UTC (06:00 in São Paulo), and whenever someone starts it by hand. Only one run works at a time,
and a run that is working is never cancelled by a newer one.

## What it does

Each run starts with an empty database. Nothing is kept from the week before: the simulator writes all deliveries
again, the same bytes as before, and adds the new week.

1. It chooses the date of the run (`as_of`): the last Monday in São Paulo that is not after today.
2. The simulator writes the source files and starts the CRM, with every planted [fault](faults.md) except F4.
3. The pipeline loads, checks, builds and publishes the tables. It has 15 minutes.
4. The report is written from the published tables.
5. dbt writes the data catalogue (`dbt docs generate --static`) from a copy of the dbt project that points at the
   published schema `marts`. A catalogue without the columns of that schema stops the run.
6. The site is built from the published tables, with the report and the catalogue in it.

If the switch is on, a second job puts the site online. A last job looks after the GitHub Issue about the run.

## Where the site is

**Switch off** (the default): the site is only a file of the run. Open the run in the **Actions** tab of the repository
and download the artifact `weekly-site`. It holds:

- `index.html` (Portuguese) and `en/index.html` (English), with their styles;
- `downloads/commercial-kpi-report_<as_of>.xlsx`, the Excel report, in Portuguese, with four sheets: the summary of the
  last closed month, the sales reps, the differences between CRM and ERP, and the checks of the run;
- `docs/index.html`, the data catalogue: the tables and columns of the warehouse.

The same run also packs the site as the artifact `github-pages`, ready to publish.

**Switch on:** the same site is also online, at the address shown by the `publish` job (the `github-pages`
environment). A failed run publishes nothing, so the site of the last good run stays online.

To turn it on:

1. In the repository, open **Settings** > **Pages** and set **Source** to **GitHub Actions**.
2. In **Settings** > **Secrets and variables** > **Actions** > **Variables**, create the repository variable
   `PUBLISH_SITE` with the value `true`.

The report can also be written on your machine after [a local run](running-locally.md):

```
python -m report --output report-files
```

## What an Issue means

An open Issue with the title "Weekly run failed" and the label `weekly-run` means that the last run did not succeed. It
gives the date of the run, a link to it, and what failed: the step of the pipeline and each blocking check, or the step
of the workflow. A run that was cancelled or ran out of time counts as failed. So does a publication that failed: the
Issue then says that the site was not updated.

There is at most one such Issue open. A second failure adds a comment to it, and the next good run adds a comment and
closes it.

## Start a run by hand

In the **Actions** tab choose **Weekly run**, then **Run workflow**.

The box **plant a broken file (F4)** adds the fault F4 to the others: one file arrives with a renamed or missing column.
The pipeline rejects the file, publishes nothing and the run fails, so no site is built. Use it to see that the
Issue is opened. Then start a run without the box: it succeeds and closes the Issue.
