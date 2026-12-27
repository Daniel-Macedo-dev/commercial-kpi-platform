with crm_versions as (
    select
        customer.customer_id,
        customer.tax_id,
        customer.name,
        assignment.region_code as territory_code,
        -- The first version also covers what happened before its date in the CRM.
        case
            when row_number() over by_customer = 1 then date '2000-01-01'
            else assignment.valid_from
        end as valid_from,
        coalesce(lead(assignment.valid_from) over by_customer - 1, date '9999-12-31') as valid_to,
        false as is_inferred
    from {{ ref('int_customer') }} as customer
    left join {{ ref('int_crm_territory_assignment') }} as assignment
        on assignment.account_id = customer.lead_account_id
    window by_customer as (partition by customer.customer_id order by assignment.valid_from)
),

placeholders as (
    select distinct
        line.customer_tax_id as customer_id,
        line.customer_tax_id as tax_id,
        'Not in CRM' as name,
        cast(null as text) as territory_code,
        date '2000-01-01' as valid_from,
        date '9999-12-31' as valid_to,
        true as is_inferred
    from {{ ref('int_invoice_line') }} as line
    where not exists (
        select 1 from {{ ref('int_customer') }} as customer where customer.tax_id = line.customer_tax_id
    )
),

versions as (
    select * from crm_versions
    union all
    select * from placeholders
)

select
    md5(customer_id || '|' || to_char(valid_from, 'YYYY-MM-DD')) as customer_key,
    customer_id,
    tax_id,
    name,
    territory_code,
    valid_from,
    valid_to,
    {{ as_of() }} between valid_from and valid_to as is_current,
    is_inferred
from versions
