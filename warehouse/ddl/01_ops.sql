-- What each run did: files, refused rows and checks. Every statement can run again.

create schema if not exists ops;

create table if not exists ops.run (
    run_id bigint generated always as identity primary key,
    as_of date not null,
    started_at timestamptz not null default clock_timestamp(),
    finished_at timestamptz,
    status text not null default 'running' check (status in ('running', 'published', 'failed')),
    check ((status = 'running') = (finished_at is null))
);

-- One row per delivered file. A rejected file keeps its row, which each new check updates.
create table if not exists ops.load_batch (
    batch_id bigint generated always as identity primary key,
    run_id bigint not null references ops.run,
    contract text not null,
    period text not null,
    file_version integer not null,
    sha256 text not null,
    file_name text not null,
    received_on date not null,
    status text not null check (status in ('loaded', 'rejected')),
    rows_read integer not null check (rows_read >= 0),
    rows_loaded integer not null check (rows_loaded >= 0),
    rows_quarantined integer not null check (rows_quarantined >= 0),
    warnings jsonb not null default '[]',
    error_code text check (error_code in ('MISSING_COLUMN', 'UNREADABLE_FILE')),
    -- The period is in the key because two weeks with 0 returns have files with equal bytes.
    unique (contract, period, file_version, sha256),
    check ((status = 'rejected') = (error_code is not null))
);

create table if not exists ops.quarantine (
    batch_id bigint not null references ops.load_batch,
    source_row integer not null,
    reason_code text not null check (
        reason_code in (
            'MISSING_VALUE', 'BAD_NUMBER', 'AMBIGUOUS_NUMBER', 'BAD_DATE', 'BAD_CODE', 'OUT_OF_RANGE', 'NOT_ALLOWED',
            'ROW_RULE'
        )
    ),
    column_name text,
    errors jsonb not null,
    raw_row jsonb not null,
    primary key (batch_id, source_row)
);

create table if not exists ops.quality_check (
    run_id bigint not null references ops.run,
    check_code text not null,
    subject text not null,
    severity text not null check (severity in ('block', 'warn')),
    expected numeric,
    found numeric,
    status text not null check (status in ('pass', 'fail')),
    detail text,
    primary key (run_id, check_code, subject)
);
