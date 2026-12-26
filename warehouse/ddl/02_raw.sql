-- Typed rows as received. Rows are only added: nothing here is updated or deleted.

create schema if not exists raw;

create table if not exists raw.erp_invoice_line (
    batch_id bigint not null references ops.load_batch,
    source_row integer not null,
    invoice_number text not null,
    line_number integer not null,
    invoice_date date not null,
    sales_rep_code text not null,
    customer_tax_id text not null,
    product_code text not null,
    units integer not null,
    unit_price numeric(14, 2) not null,
    gross_amount numeric(14, 2) not null,
    discount_amount numeric(14, 2) not null,
    tax_amount numeric(14, 2) not null,
    deal_ref text,
    received_on date not null,
    file_week text not null,
    file_version integer not null,
    primary key (batch_id, source_row)
);

create table if not exists raw.erp_cancellation (
    batch_id bigint not null references ops.load_batch,
    source_row integer not null,
    invoice_number text not null,
    cancelled_on date not null,
    received_on date not null,
    file_week text not null,
    file_version integer not null,
    primary key (batch_id, source_row)
);

create table if not exists raw.erp_return_line (
    batch_id bigint not null references ops.load_batch,
    source_row integer not null,
    return_number text not null,
    line_number integer not null,
    posted_on date not null,
    invoice_number text not null,
    invoice_line_number integer not null,
    sales_rep_code text not null,
    product_code text not null,
    units integer not null,
    gross_amount numeric(14, 2) not null,
    discount_amount numeric(14, 2) not null,
    tax_amount numeric(14, 2) not null,
    received_on date not null,
    file_week text not null,
    file_version integer not null,
    primary key (batch_id, source_row)
);

-- One row per month of a workbook line. An empty amount means that there is no target.
create table if not exists raw.target_cell (
    batch_id bigint not null references ops.load_batch,
    source_row integer not null,
    month_start date not null,
    sales_rep_code text not null,
    product_line_code text not null,
    target_amount numeric(14, 2),
    target_year integer not null,
    received_on date not null,
    file_version integer not null,
    primary key (batch_id, source_row, month_start)
);

-- A CRM record is stored once for each time it was updated.
create table if not exists raw.crm_account (
    account_id text not null,
    name text not null,
    tax_id text,
    updated_at timestamptz not null,
    primary key (account_id, updated_at)
);

create table if not exists raw.crm_sales_rep (
    sales_rep_code text not null,
    name text not null,
    region_code text not null,
    channel_code text not null,
    updated_at timestamptz not null,
    primary key (sales_rep_code, updated_at)
);

create table if not exists raw.crm_opportunity (
    opportunity_id text not null,
    account_id text not null,
    sales_rep_code text not null,
    stage text not null,
    created_at timestamptz not null,
    closed_at timestamptz,
    updated_at timestamptz not null,
    items jsonb not null,
    primary key (opportunity_id, updated_at)
);

create table if not exists raw.crm_territory_assignment (
    account_id text not null,
    region_code text not null,
    valid_from date not null,
    updated_at timestamptz not null,
    primary key (account_id, valid_from, updated_at)
);
