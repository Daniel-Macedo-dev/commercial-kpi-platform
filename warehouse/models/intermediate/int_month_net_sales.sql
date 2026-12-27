-- Net sales of each month as they were known at the end of a day, the cutoff: the closing day of each closed month, and
-- the date of the run. One statement chooses files, copies and cancellations for all of them, so they cannot differ in
-- anything but the date.
with cutoffs as (
    select {{ as_of() }} as cutoff
    union all
    select closes_on from {{ ref('int_month') }} where is_closed
),

files as materialized (
    {{ current_files('cutoffs') }}
),

cancellations as (
    select cutoff, invoice_number
    from ({{ ranked_lines('erp_cancellations', 'files') }}) as ranked
    where copy_number = 1
),

amounts as (
    select
        cutoff,
        invoice_date as day,
        gross_amount - discount_amount - tax_amount as net_amount
    from ({{ ranked_lines('erp_invoice_lines', 'files') }}) as ranked
    where
        copy_number = 1
        and (cutoff, invoice_number) not in (select cutoff, invoice_number from cancellations)

    union all

    select
        cutoff,
        posted_on,
        -(gross_amount - discount_amount - tax_amount)
    from ({{ ranked_lines('erp_returns', 'files') }}) as ranked
    where copy_number = 1
)

select
    cutoff,
    cast(date_trunc('month', day) as date) as month_start,
    sum(net_amount) as net_sales
from amounts
group by 1, 2
