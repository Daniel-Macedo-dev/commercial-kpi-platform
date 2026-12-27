# The weekly run

The workflow [`weekly.yml`](../.github/workflows/weekly.yml) runs the whole pipeline on GitHub Actions and writes the
Excel report. All the data is fictitious.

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

A second job then looks after the GitHub Issue about the run.

## Where the report is

Open the run in the **Actions** tab of the repository and download the artifact `weekly-report`. It holds one Excel
file, `commercial-kpi-report_<as_of>.xlsx`, in Portuguese, with four sheets: the summary of the last closed month, the
sales reps, the differences between CRM and ERP, and the checks of the run.

The same file can be written on your machine after [a local run](running-locally.md):

```
python -m report --output report-files
```

## What an Issue means

An open Issue with the title "Weekly run failed" and the label `weekly-run` means that the last run did not succeed. It
gives the date of the run, a link to it, and what failed: the step of the pipeline and each blocking check, or the step
of the workflow. A run that was cancelled or ran out of time counts as failed.

There is at most one such Issue open. A second failure adds a comment to it, and the next good run adds a comment and
closes it.

## Start a run by hand

In the **Actions** tab choose **Weekly run**, then **Run workflow**.

The box **plant a broken file (F4)** adds the fault F4 to the others: one file arrives with a renamed or missing column.
The pipeline rejects the file, publishes nothing and the run fails, so no report is written. Use it to see that the
Issue is opened. Then start a run without the box: it succeeds and closes the Issue.
