"""Load the sources, build the tables, check them and publish them: ``python -m pipeline``.

Exit code 0 means published; anything else is 1, and what was published before stays.
"""

import argparse
import json
import logging
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg

from pipeline import build, checks, db, publish
from pipeline.contracts import load_contracts
from pipeline.crm import DEFAULT_URL, crm_client, load_crm
from pipeline.files import find_deliveries, finish_run, load_files, start_run
from pipeline.schema import apply_ddl

# Held by the session of the run, so it ends with the process.
RUN_LOCK = "pipeline run"


class Failed(Exception):
    """A step that cannot go on, with the message for the reader."""


def latest_erp_delivery(landing):
    """The latest ERP delivery date in the folder, or today in São Paulo when it cannot tell."""
    contracts = [contract for contract in load_contracts().values() if contract.file_pattern]
    try:
        deliveries = find_deliveries(landing, contracts, date.max)
    except OSError:
        deliveries = []  # The load of the files says what is wrong.
    dates = [delivery.received_on for delivery in deliveries if delivery.contract.name in checks.ERP_CONTRACTS]
    return max(dates, default=datetime.now(ZoneInfo("America/Sao_Paulo")).date())


class Run:
    def __init__(self, connection, arguments):
        self.connection = connection
        self.arguments = arguments
        self.as_of = arguments.as_of
        self.run_id = None
        self.step = "prepare"
        self.uncoded = []

    def prepare(self):
        apply_ddl(self.connection)
        locked = self.connection.execute("select pg_try_advisory_lock(hashtextextended(%s, 0))", [RUN_LOCK])
        if not locked.fetchone()[0]:
            raise Failed("Another run is working on this database.")
        # What a killed run left half checked must not be there to publish by hand.
        build.drop_build(self.connection)
        # With the lock, a row that is still running belongs to a process that died.
        self.connection.execute(
            "update ops.run set status = 'failed', finished_at = clock_timestamp() where status = 'running'"
        )
        self.as_of = self.as_of or latest_erp_delivery(self.arguments.landing)
        self.run_id = start_run(self.connection, self.as_of)

    def load_files(self):
        landing = self.arguments.landing
        try:
            loaded = load_files(self.connection, landing, self.as_of, self.run_id)
        except FileNotFoundError as error:
            raise Failed(f"The landing folder or a file in it does not exist: {error.filename or landing}") from None
        except OSError as error:
            raise Failed(f"Cannot read {error.filename or landing}: {error.strerror or error}") from None
        if not loaded.files:
            raise Failed(f"There is no file of any contract up to {self.as_of} in the landing folder {landing}")
        self.loaded = loaded
        # A rejected file ends the run here, before the CRM.
        if checks.rejected_files(self.connection, self.as_of, loaded):
            checks.after_load(self.connection, self.run_id, self.as_of, loaded)
            raise Failed("The highest version received of a file is rejected.")

    def load_crm(self):
        # The checks come after the CRM, to list what this run refused, also when its load stops half way.
        try:
            with crm_client(self.arguments.crm_url) as client:
                load_crm(self.connection, client, self.run_id, self.as_of)
        except BaseException:
            try:
                checks.after_load(self.connection, self.run_id, self.as_of, self.loaded)
            except Exception as error:  # The error of the load is the one to report.
                logging.warning("The checks of the CRM load could not be written: %s", error)
            raise
        checks.after_load(self.connection, self.run_id, self.as_of, self.loaded)

    def build(self):
        # The unit tests are about the code, not about the data of this run.
        result = build.run_build(build.WAREHOUSE, self.as_of, unit_tests=False)
        checks.from_dbt(self.connection, self.run_id, result.tests)
        self.uncoded = checks.uncoded_failures(result.tests)
        if not result.succeeded:
            raise Failed(result.problem)

    def check(self):
        checks.from_new_tables(self.connection, self.run_id)

    def publish(self):
        if publish.main(self.run_id) != 0:
            raise Failed("The tables could not be published.")

    def execute(self):
        """Run the steps in order; return whether the tables were published."""
        try:
            for step in (self.prepare, self.load_files, self.load_crm, self.build, self.check, self.publish):
                self.step = step.__name__
                sys.stdout.flush()
                step()
        except Exception as error:  # Whatever went wrong, the run is closed and the reader is told.
            message = str(error) if isinstance(error, Failed) else f"{type(error).__name__}: {error}"
            print(message, file=sys.stderr, flush=True)
            self.close_as_failed()
            return False
        return True

    def close_as_failed(self):
        try:
            if self.step in ("build", "check", "publish"):
                build.drop_build(self.connection)
            if self.run_id is not None:
                finish_run(self.connection, self.run_id, "failed")
            if publish.schema_exists(self.connection, "marts"):
                print("marts keeps what was published before.", file=sys.stderr, flush=True)
            else:
                print("Nothing has been published yet: there is no marts schema.", file=sys.stderr, flush=True)
        except (psycopg.Error, ValueError) as error:
            print(f"The failed run could not be closed: {error}", file=sys.stderr, flush=True)

    def failed_checks(self):
        if self.run_id is None:
            return []
        try:
            return checks.failed_blocking(self.connection, self.run_id) + self.uncoded
        except psycopg.Error:
            return self.uncoded


def report(arguments, as_of, published, step, failed_checks):
    """The summary file, when asked for, and the last line."""
    status = "published" if published else "failed"
    # A failed test of no check has an empty code.
    named = ", ".join(" ".join(filter(None, (c["check_code"], c["subject"]))) for c in failed_checks) or "none"
    if arguments.summary_file:
        summary = {
            "as_of": None if as_of is None else as_of.isoformat(),
            "status": status,
            "step": step,
            "failed_checks": failed_checks,
        }
        arguments.summary_file.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(f"Run {status} at step {step}. Failed blocking checks: {named}", flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m pipeline", description=__doc__.splitlines()[0])
    parser.add_argument("--landing", type=Path, default=Path("simulation/landing"), help="default: %(default)s")
    parser.add_argument("--crm-url", default=DEFAULT_URL, help="default: %(default)s")
    parser.add_argument(
        "--as-of",
        type=date.fromisoformat,
        metavar="YYYY-MM-DD",
        help="use nothing received after this date; default: the latest ERP delivery in the landing folder",
    )
    parser.add_argument("--summary-file", type=Path, help="write how the run ended as JSON")
    arguments = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    summary = arguments.summary_file
    # Said before the run: afterwards the tables would be published and the exit code would not tell.
    if summary and (summary.is_dir() or not summary.parent.is_dir()):
        print(f"The summary file cannot be written to {summary}: nothing was done.", file=sys.stderr, flush=True)
        return 1

    try:
        connection = db.connect(autocommit=True)
    except psycopg.Error as error:
        print(f"The database cannot be used: {error}", file=sys.stderr, flush=True)
        report(arguments, arguments.as_of, False, "prepare", [])
        return 1
    with connection:
        run = Run(connection, arguments)
        published = run.execute()
        report(arguments, run.as_of, published, run.step, [] if published else run.failed_checks())
    return 0 if published else 1


if __name__ == "__main__":
    sys.exit(main())
