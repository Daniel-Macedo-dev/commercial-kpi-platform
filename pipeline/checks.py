"""The findings of a run, one row each in ``ops.quality_check``.

A subject is the keys of a finding joined by ``|``. A check with nothing to report has one row ``all`` that passes.
"""

from datetime import date, timedelta

BLOCKING = {
    "FILE_REJECTED",
    "KEY_CONFLICT",
    "ROW_BALANCE",
    "UNIQUE_KEY",
    "ORPHAN_KEY",
    "NET_SALES_BALANCE",
    "COMPARISON_RESIDUAL",
}
ERP_CONTRACTS = ("erp_invoice_lines", "erp_cancellations", "erp_returns")

# The file that counts for each contract and period. A CRM batch has a period of its own, so every one is listed.
CURRENT_FILES = """
    select distinct on (contract, period)
        contract, period, file_version, status, rows_quarantined, warnings,
        count(*) over (partition by contract, period) as received
    from ops.load_batch
    where received_on <= %s
    order by contract, period, file_version desc, received_on desc, batch_id desc
"""

NEW_TABLES = {
    "DUPLICATE_LINES": """
        select concat_ws('|', contract, period, coalesce(invoice_number, return_number, sales_rep_code),
            coalesce(line_number::text, product_line_code)), count(*)
        from staging.int_duplicate_line group by 1 order by 1
    """,
    "RETURN_WITHOUT_INVOICE": """
        select concat_ws('|', return_number, line_number), 1
        from marts_build.fct_return_line where not invoice_found order by 1
    """,
    "SHARED_TAX_ID": "select subject, 1 from staging.int_customer_review where check_code = 'SHARED_TAX_ID' order by 1",
    "NO_TAX_ID": "select subject, 1 from staging.int_customer_review where check_code = 'NO_TAX_ID' order by 1",
    "INFERRED_CUSTOMER": """
        select tax_id, count(*) from marts_build.dim_customer where is_inferred group by 1 order by 1
    """,
    # A line of a cancelled invoice is an invoice line too.
    "NO_TARGET": """
        with sold as (
            select cast(date_trunc('month', invoice_date) as date) as month_start, sales_rep_code, product_line_code
            from marts_build.fct_invoice_line
            union
            select cast(date_trunc('month', posted_on) as date), sales_rep_code, product_line_code
            from marts_build.fct_return_line
        )
        select concat_ws('|', to_char(month_start, 'YYYY-MM'), sales_rep_code, product_line_code), 1
        from sold
        left join marts_build.fct_target_month as target using (month_start, sales_rep_code, product_line_code)
        where target.target_amount is null
        order by 1
    """,
    "UNEXPLAINED_DIFFERENCE": """
        select to_char(month_start, 'YYYY-MM'), count(*)
        from marts_build.fct_crm_erp_match where reason_code = 'AMOUNT_DIFFERS' group by 1 order by 1
    """,
}


def write(connection, run_id, code, findings):
    """Write one check. ``findings`` are (subject, found, detail); without any, the check passes."""
    severity = "block" if code in BLOCKING else "warn"
    rows = [(run_id, code, subject, severity, 0, found, "fail", detail) for subject, found, detail in findings]
    with connection.cursor() as cursor:
        cursor.executemany(
            "insert into ops.quality_check (run_id, check_code, subject, severity, expected, found, status, detail) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s)",
            rows or [(run_id, code, "all", severity, 0, 0, "pass", None)],
        )


def rejected_files(connection, as_of, loaded):
    """The contracts and periods whose current file is rejected, which stops the run."""
    files = connection.execute(CURRENT_FILES, [as_of]).fetchall()
    rejected = [f"{contract}|{period}" for contract, period, _, status, *_ in files if status == "rejected"]
    if loaded.blocked and not rejected:
        rejected = sorted({f"{file.contract}|{file.period}" for file in loaded.files if file.status == "rejected"})
    return rejected


def after_load(connection, run_id, as_of, loaded):
    """The checks on the files and batches."""
    files = connection.execute(CURRENT_FILES, [as_of]).fetchall()
    rejected = rejected_files(connection, as_of, loaded)
    found = {
        "FILE_REJECTED": [(subject, 1, None) for subject in rejected],
        "MISSING_FILE": [(subject, 1, None) for subject in missing_files(files, as_of)],
        "FILE_REPLACED": [],
        "EXTRA_COLUMN": [],
        "OLD_ENCODING": [],
        "QUARANTINED_ROWS": [],
    }
    for contract, period, version, _, quarantined, warnings, received in files:
        subject = f"{contract}|{period}"
        if not contract.startswith("crm_") and (version > 1 or received > 1):
            found["FILE_REPLACED"].append((subject, version, None))
        for warning in warnings:
            if warning["code"] == "EXTRA_COLUMN":
                found["EXTRA_COLUMN"].append((f"{subject}|{warning['column']}", 1, None))
            elif warning["code"] == "OLD_ENCODING":
                found["OLD_ENCODING"].append((subject, 1, None))
        if quarantined:
            found["QUARANTINED_ROWS"].append((subject, quarantined, None))
    for code, findings in found.items():
        write(connection, run_id, code, findings)


def missing_files(files, as_of):
    """Each ERP contract and week without a file, from the first week delivered to the last one that is due."""
    delivered = {}
    for contract, period, *_ in files:
        if contract in ERP_CONTRACTS:
            year, _, week = period.partition("-W")
            try:
                delivered[contract, date.fromisocalendar(int(year), int(week), 1)] = period
            except ValueError:
                continue  # No such week in the calendar.
    if not delivered:
        return []
    missing = []
    monday = min(monday for _, monday in delivered)
    while monday + timedelta(days=7) <= as_of:
        year, week, _ = monday.isocalendar()
        absent = [contract for contract in ERP_CONTRACTS if (contract, monday) not in delivered]
        missing += [f"{contract}|{year}-W{week:02d}" for contract in absent]
        monday += timedelta(days=7)
    return missing


def from_dbt(connection, run_id, tests):
    """The checks that are dbt tests, from the ``DbtTest`` results of a build.

    A code passes only when all its tests ran and passed: a skipped or missing one says nothing.
    """
    by_code = {}
    for test in tests:
        if test.check_code:
            by_code.setdefault(test.check_code, []).append(test)
    for code, of_code in sorted(by_code.items()):
        failed = [(test.name, test.failures, test.message) for test in of_code if test.status in ("fail", "error")]
        if failed or all(test.status == "pass" for test in of_code):
            write(connection, run_id, code, failed)


def uncoded_failures(tests):
    """The failed tests of no check, which have no row: in the form of a failed check without a code."""
    return [
        {"check_code": "", "subject": test.name}
        for test in tests
        if not test.check_code and test.status in ("fail", "error")
    ]


def from_new_tables(connection, run_id):
    """The warnings that are read from the tables just built."""
    for code, query in NEW_TABLES.items():
        write(connection, run_id, code, [(subject, found, None) for subject, found in connection.execute(query)])


def failed_blocking(connection, run_id):
    rows = connection.execute(
        "select check_code, subject from ops.quality_check "
        "where run_id = %s and severity = 'block' and status = 'fail' order by 1, 2",
        [run_id],
    ).fetchall()
    return [{"check_code": code, "subject": subject} for code, subject in rows]
